"""The RecallLens pipeline: image -> identification -> live search -> verdict."""

from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from urllib.parse import urlparse

from pydantic import BaseModel, ValidationError

from .config import Settings, VALID_REGIONS
from .image_utils import PreparedImage, validate_and_prepare_image
from .nebius import NebiusClient
from .policy import finalize_verdict
from .pricing import estimate_cost_usd
from .prompts import (
    PROMPT_VERSIONS,
    build_extraction_messages,
    build_search_queries,
    build_verification_messages,
    sanitize_untrusted,
)
from .schemas import (
    EXTRACTION_JSON_SCHEMA,
    VERDICT_JSON_SCHEMA,
    Extraction,
    VerdictDraft,
)
from .tavily import TavilyClient


class PipelineError(RuntimeError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class ConfigurationError(PipelineError):
    pass


class SchemaError(PipelineError):
    pass


def _parse_json(content: str | None):
    if not content:
        return None
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except ValueError:
        pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start : end + 1])
        except ValueError:
            return None
    return None


def json_completion(
    *,
    client: NebiusClient,
    model: str,
    messages: list[dict],
    response_format: dict,
    model_cls: type[BaseModel],
    stage: str,
    max_tokens: int,
    temperature: float,
    calls: list[dict],
    max_repairs: int = 1,
):
    """Call Token Factory expecting JSON; validate and repair once if needed."""
    convo = list(messages)
    last_error = "unknown error"
    for attempt in range(max_repairs + 1):
        result = client.chat(
            model=model,
            messages=convo,
            response_format=response_format,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        calls.append(
            {
                "stage": stage,
                "model": result.model,
                "prompt_tokens": result.prompt_tokens,
                "completion_tokens": result.completion_tokens,
                "total_tokens": result.total_tokens,
                "latency_ms": result.latency_ms,
                "attempts": result.attempts,
                "repair": attempt > 0,
                "finish_reason": result.finish_reason,
                "estimated_cost_usd": estimate_cost_usd(
                    result.model, result.prompt_tokens, result.completion_tokens
                ),
            }
        )
        if result.refusal:
            raise SchemaError(f"{stage}_refused", f"{stage}: model refused: {result.refusal[:200]}")
        data = _parse_json(result.content)
        if isinstance(data, dict):
            try:
                return model_cls.model_validate(data), result
            except ValidationError as exc:
                last_error = f"schema mismatch: {str(exc.errors()[:2])[:500]}"
        else:
            last_error = "response was not valid JSON"
        convo = convo + [
            {"role": "assistant", "content": (result.content or "")[:4000]},
            {
                "role": "user",
                "content": (
                    f"Your previous reply was invalid ({last_error}). "
                    "Reply with ONLY the corrected JSON object matching the schema. "
                    "No markdown, no prose."
                ),
            },
        ]
    raise SchemaError(f"{stage}_invalid", f"{stage}: {last_error}")


def _dedupe_key(url: str) -> str:
    return url.strip().rstrip("/").lower().replace("https://", "").replace("http://", "")


def run_search(
    extraction: Extraction,
    region: str,
    settings: Settings,
    tavily: TavilyClient | None,
    search_log: list[dict],
) -> tuple[str, list[dict], list[dict], list[str]]:
    """Return (search_status, queries_used, results, errors)."""
    if not extraction.has_identity():
        return "skipped_no_identity", [], [], []

    if tavily is None:
        return "skipped_no_key", [], [], []

    query_specs = build_search_queries(extraction, region, max_queries=settings.max_queries)
    queries_used: list[dict] = []
    errors: list[str] = []
    merged: list[dict] = []
    seen: set[str] = set()
    any_success = False

    for spec in query_specs:
        query = spec["query"]
        domains = spec.get("include_domains") or None
        try:
            found = tavily.search(
                query,
                max_results=settings.results_per_query,
                include_domains=domains,
                search_depth="basic",
            )
            any_success = True
        except Exception as exc:  # keep going: one failed query should not kill the scan
            errors.append(f"{query}: {exc}")
            queries_used.append(
                {"query": query, "include_domains": domains or [], "result_count": 0, "error": str(exc)}
            )
            search_log.append({"provider": "tavily", "query": query, "ok": False, "error": str(exc)})
            continue

        added = 0
        for item in found:
            key = _dedupe_key(item.url)
            if not key or key in seen:
                continue
            if len(merged) >= settings.max_results_total:
                break
            seen.add(key)
            domain = urlparse(item.url).netloc.lower()
            merged.append(
                {
                    "id": len(merged) + 1,
                    "title": sanitize_untrusted(item.title, 300),
                    "url": item.url,
                    "domain": domain,
                    "content": sanitize_untrusted(item.content, 1500),
                    "published_date": sanitize_untrusted(item.published_date, 60),
                    "score": item.score,
                }
            )
            added += 1
        queries_used.append(
            {"query": query, "include_domains": domains or [], "result_count": added}
        )
        search_log.append({"provider": "tavily", "query": query, "ok": True, "results": added})

    status = "ok" if any_success else "error"
    return status, queries_used, merged, errors


def run_scan(
    image_bytes: bytes,
    *,
    content_type: str | None = None,
    filename: str = "upload",
    note: str = "",
    region: str = "auto",
    settings: Settings | None = None,
    nebius: NebiusClient | None = None,
    tavily: TavilyClient | None = None,
) -> dict:
    """Run the full pipeline and return a JSON-serialisable scan record."""
    started = time.perf_counter()
    settings = settings or Settings.from_env()
    region = region if region in VALID_REGIONS else "auto"

    # 1. Validate & normalise the photo ----------------------------------------
    prepared: PreparedImage = validate_and_prepare_image(
        image_bytes,
        content_type=content_type,
        max_bytes=settings.max_image_bytes,
        max_side=settings.max_image_side,
    )

    # 2. Resolve clients ---------------------------------------------------------
    if nebius is None:
        if not settings.nebius_api_key:
            raise ConfigurationError(
                "nebius_api_key_missing",
                "NEBIUS_API_KEY is not configured. Complete the Nebius Token Factory billing "
                "step (Builder Program credits or card), create an API key and set NEBIUS_API_KEY.",
            )
        nebius = NebiusClient(
            settings.nebius_api_key,
            settings.nebius_base_url,
            timeout_s=settings.timeout_s,
            max_retries=settings.max_retries,
            retry_backoff_s=settings.retry_backoff_s,
        )
    if tavily is None and settings.tavily_api_key:
        tavily = TavilyClient(
            settings.tavily_api_key,
            settings.tavily_base_url,
            timeout_s=min(settings.timeout_s, 30.0),
            max_retries=settings.max_retries,
            retry_backoff_s=settings.retry_backoff_s,
        )

    calls: list[dict] = []
    search_log: list[dict] = []
    scan_id = uuid.uuid4().hex[:12]
    created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()

    # 3. Stage 1 — vision identification ----------------------------------------
    extract_messages = build_extraction_messages(prepared.data_url, note, region)
    extraction, _ = json_completion(
        client=nebius,
        model=settings.vision_model,
        messages=extract_messages,
        response_format={"type": "json_schema", "json_schema": EXTRACTION_JSON_SCHEMA},
        model_cls=Extraction,
        stage="extract",
        max_tokens=settings.max_extract_tokens,
        temperature=0.1,
        calls=calls,
    )

    # 4. Stage 2 — live recall search -------------------------------------------
    search_status, queries_used, results, search_errors = run_search(
        extraction, region, settings, tavily, search_log
    )

    # 5. Stage 3 — evidence verification ----------------------------------------
    verdict_draft = VerdictDraft()
    if search_status == "ok" and results:
        verify_messages = build_verification_messages(
            extraction, results, [q["query"] for q in queries_used], region
        )
        verdict_draft, _ = json_completion(
            client=nebius,
            model=settings.verify_model,
            messages=verify_messages,
            response_format={"type": "json_schema", "json_schema": VERDICT_JSON_SCHEMA},
            model_cls=VerdictDraft,
            stage="verify",
            max_tokens=settings.max_verify_tokens,
            temperature=0.0,
            calls=calls,
        )

    # 6. Deterministic guard ------------------------------------------------------
    queries = [q["query"] for q in queries_used]
    final = finalize_verdict(
        verdict_draft,
        extraction,
        results,
        search_status=search_status,
        queries=queries,
        region=region,
    )

    # 7. Telemetry & record ---------------------------------------------------------
    llm_calls = list(calls)
    costs = [c["estimated_cost_usd"] for c in llm_calls if c.get("estimated_cost_usd") is not None]
    total_latency_ms = round((time.perf_counter() - started) * 1000, 1)

    stored_image = None
    if settings.store_images:
        try:
            from .store import save_image_bytes

            stored_image = save_image_bytes(settings.data_dir, scan_id, prepared.jpeg_bytes)
        except OSError:
            stored_image = None  # storage failure must not lose the verdict

    record = {
        "id": scan_id,
        "created_at": created_at,
        "input": {
            "filename": sanitize_untrusted(filename, 120),
            "note": sanitize_untrusted(note, 500),
            "region": region,
            "image": {**prepared.to_meta(), "stored_path": stored_image},
        },
        "extraction": extraction.model_dump(),
        "search": {
            "status": search_status,
            "queries": queries_used,
            "results": results,
            "errors": search_errors,
        },
        "verdict_draft": verdict_draft.model_dump(),
        "verdict": final,
        "telemetry": {
            "provider": "Nebius Token Factory",
            "base_url": settings.nebius_base_url,
            "vision_model": settings.vision_model,
            "verify_model": settings.verify_model,
            "calls": llm_calls,
            "search_calls": search_log,
            "llm_calls": len(llm_calls),
            "tavily_searches": len(queries_used),
            "total_prompt_tokens": sum(int(c.get("prompt_tokens") or 0) for c in llm_calls),
            "total_completion_tokens": sum(int(c.get("completion_tokens") or 0) for c in llm_calls),
            "total_estimated_cost_usd": round(sum(costs), 6) if costs else None,
            "total_latency_ms": total_latency_ms,
            "prompt_versions": PROMPT_VERSIONS,
        },
    }
    return record
