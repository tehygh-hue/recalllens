"""Smoke-test the real Nebius Token Factory + Tavily path (needs API keys).

Run once credits/API key are available:

    export NEBIUS_API_KEY=...        # from tokenfactory.nebius.com -> API keys
    export TAVILY_API_KEY=...        # optional, from app.tavily.com
    python scripts/live_smoke.py
    python scripts/live_smoke.py --full-scan fixtures/labels/tinyride_tr220_label.png

Steps:
1. GET /v1/models - confirm the key works and nvidia/Nemotron-3.5-Super-VL is listed.
2. One tiny chat completion on nvidia/Nemotron-3.5-Super-VL (text only, ~30 tokens).
3. Optional Tavily search.
4. Optional full scan on a photo (real vision + search + verification).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from recalllens.config import Settings  # noqa: E402
from recalllens.nebius import NebiusClient  # noqa: E402
from recalllens.pipeline import run_scan  # noqa: E402
from recalllens.tavily import TavilyClient  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--full-scan", default="", help="photo path for a full scan")
    parser.add_argument("--region", default="US")
    args = parser.parse_args()

    settings = Settings.from_env()
    if not settings.nebius_api_key:
        print("NEBIUS_API_KEY is not set - complete Token Factory billing, create an API key, then rerun.")
        return 2

    base = settings.nebius_base_url.rstrip("/")
    with httpx.Client(timeout=30) as http:
        resp = http.get(f"{base}/models", headers={"Authorization": f"Bearer {settings.nebius_api_key}"})
    print(f"[1] GET {base}/models -> HTTP {resp.status_code}")
    if resp.status_code != 200:
        print(resp.text[:500])
        return 1
    data = resp.json()
    ids = [m.get("id") for m in data.get("data", [])]
    print(f"    {len(ids)} model(s) visible; vision model listed: {settings.vision_model in ids}")
    if settings.vision_model not in ids:
        print("    sample:", ", ".join(str(i) for i in ids[:12]))

    with NebiusClient(
        settings.nebius_api_key, settings.nebius_base_url, timeout_s=settings.timeout_s, max_retries=2
    ) as client:
        res = client.chat(
            model=settings.vision_model,
            messages=[{"role": "user", "content": "Reply with the single word: pong"}],
            max_tokens=128,  # the model emits reasoning_content before the visible answer
            temperature=0.0,
        )
        print(f"[2] chat {res.model}: '{res.content.strip()[:80]}' "
              f"tokens={res.prompt_tokens}/{res.completion_tokens} latency={res.latency_ms}ms")

    if settings.tavily_api_key:
        with TavilyClient(settings.tavily_api_key, settings.tavily_base_url, timeout_s=30) as tv:
            results = tv.search("CPSC recall infant car seat", max_results=2)
        print(f"[3] Tavily search -> {len(results)} result(s)")
        for item in results:
            print(f"    - {item.title[:80]} | {item.url}")
    else:
        print("[3] TAVILY_API_KEY not set - skipping Tavily check")

    if args.full_scan:
        path = Path(args.full_scan)
        record = run_scan(
            path.read_bytes(),
            content_type="image/png",
            filename=path.name,
            note="live smoke test",
            region=args.region,
            settings=settings,
        )
        v = record["verdict"]
        print(f"[4] FULL SCAN -> {v['verdict']} (confidence {v['confidence']})")
        print("    summary:", v["summary"])
        print("    evidence:", len(v["evidence"]), "| notice:", v["matched_notice"].get("url") or "-")
        print("    telemetry:", json.dumps({
            "llm_calls": record["telemetry"]["llm_calls"],
            "tavily_searches": record["telemetry"]["tavily_searches"],
            "tokens": [record["telemetry"]["total_prompt_tokens"], record["telemetry"]["total_completion_tokens"]],
            "est_cost_usd": record["telemetry"]["total_estimated_cost_usd"],
        }))
        out = ROOT / "docs" / "live_scan_result.json"
        out.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
        print("    record written to", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
