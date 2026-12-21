"""HTML/Markdown report rendering for a scan record."""

from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATE_DIR = Path(__file__).parent / "templates"
_env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)

VERDICT_META = {
    "LIKELY_RECALL": {"label": "LIKELY RECALL MATCH", "cls": "danger"},
    "POSSIBLE_RECALL": {"label": "POSSIBLE MATCH · VERIFY", "cls": "warn"},
    "NO_MATCH_FOUND": {"label": "NO MATCH FOUND", "cls": "ok"},
    "NEEDS_MORE_INFO": {"label": "NEEDS MORE INFO", "cls": "neutral"},
}


def verdict_meta(verdict: str) -> dict:
    return VERDICT_META.get(verdict, VERDICT_META["NEEDS_MORE_INFO"])


def render_report_html(record: dict) -> str:
    template = _env.get_template("report.html")
    return template.render(
        record=record,
        meta=verdict_meta(record["verdict"]["verdict"]),
        record_json=json.dumps(record, ensure_ascii=False, indent=2),
    )


def render_markdown(record: dict) -> str:
    ext = record["extraction"]
    verdict = record["verdict"]
    parts = [
        f"# RecallLens report · {record['id']}",
        f"_{record['created_at']} · region {record['input']['region']} · {record['telemetry']['vision_model']}_",
        "",
        f"**Verdict: {verdict['verdict']}** (confidence {verdict['confidence']:.2f})",
        "",
        verdict["summary"],
        "",
    ]
    notice = verdict.get("matched_notice") or {}
    if notice.get("url") or notice.get("title"):
        parts += [
            "## Matched notice",
            f"- **{notice.get('title') or 'Notice'}**",
            f"- source: {notice.get('source', '')} {notice.get('recall_id', '')} {notice.get('published', '')}".strip(),
            f"- hazard: {notice.get('hazard', '')}",
            f"- remedy: {notice.get('remedy', '')}",
            f"- affected: {notice.get('affected_products', '')}",
            f"- url: {notice.get('url', '')}",
            "",
        ]
    parts += ["## Next steps"] + [f"{i+1}. {s}" for i, s in enumerate(verdict["next_steps"])] + [""]
    if verdict["evidence"]:
        parts += ["## Verified evidence quotes"]
        for ev in verdict["evidence"]:
            parts += [f"- [{ev['supports']}] “{ev['quote']}” — {ev['url']}"]
        parts += [""]
    parts += [
        "## Product identification",
        f"- brand: {ext['brand'] or '—'}",
        f"- product: {ext['product_name'] or '—'}",
        f"- model: {ext['model_number'] or '—'}",
        f"- serial/lot: {ext['serial_or_lot'] or '—'}",
        f"- category: {ext['category']}",
        f"- label text: {ext['label_text'] or '—'}",
        "",
        "## Telemetry",
        f"- search status: {record['search']['status']} · queries: {len(record['search']['queries'])} · results: {len(record['search']['results'])}",
        f"- tokens: {record['telemetry']['total_prompt_tokens']} in / {record['telemetry']['total_completion_tokens']} out",
        f"- estimated cost: {record['telemetry']['total_estimated_cost_usd']}",
        f"- latency: {record['telemetry']['total_latency_ms']} ms",
        "",
        f"> {verdict['disclaimer']}",
        "",
    ]
    return "\n".join(parts)
