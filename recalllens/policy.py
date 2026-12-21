"""Deterministic citation & verdict guard.

The language model proposes a verdict; this module decides what survives.
Nothing is reported as evidence unless its quote actually appears in the cited
search result, and no notice is cited unless its URL came from our retrieval.
This is the part that makes hallucinated recalls impossible to show as fact.
"""

from __future__ import annotations

import re
import unicodedata

from .schemas import EvidenceItem, Extraction, MatchedNotice, VerdictDraft

DISCLAIMER = (
    "RecallLens is an informational assistant, not a safety certification or legal advice. "
    "Always confirm details on the official recall notice before acting."
)

CONFIDENCE_CAPS = {
    "LIKELY_RECALL": 0.95,
    "POSSIBLE_RECALL": 0.8,
    "NO_MATCH_FOUND": 0.85,
    "NEEDS_MORE_INFO": 0.4,
}


def normalize_for_match(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").casefold()
    text = text.replace("’", "'").replace("“", '"').replace("”", '"')
    text = re.sub(r"[\u200b-\u200d\ufeff]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _strip_ellipsis(text: str) -> str:
    return re.sub(r"(\.\.\.|…)+\s*$", "", text).strip()


def quote_in_result(quote: str, result: dict) -> bool:
    """True when the quote is a substring of the result's title or content."""
    norm_quote = normalize_for_match(_strip_ellipsis(quote or ""))
    if len(norm_quote) < 12:
        return False
    haystack = normalize_for_match(
        f"{result.get('title', '')}\n{result.get('content', '')}"
    )
    if norm_quote in haystack:
        return True
    # Allow a quote that only differs by internal whitespace/punctuation.
    compact_quote = re.sub(r"[^\w\uac00-\ud7a3]+", "", norm_quote)
    compact_hay = re.sub(r"[^\w\uac00-\ud7a3]+", "", haystack)
    return len(compact_quote) >= 10 and compact_quote in compact_hay


def _normalize_url(url: str) -> str:
    return (url or "").strip().rstrip("/").lower().replace("https://", "").replace("http://", "")


def _notice_to_dict(notice: MatchedNotice) -> dict:
    return {
        "title": notice.title,
        "url": notice.url,
        "source": notice.source,
        "recall_id": notice.recall_id,
        "published": notice.published,
        "hazard": notice.hazard,
        "remedy": notice.remedy,
        "affected_products": notice.affected_products,
    }


def _empty_notice() -> dict:
    return MatchedNotice().model_dump()


def _default_next_steps(verdict: str, region: str) -> list[str]:
    if verdict == "LIKELY_RECALL":
        return [
            "Stop using the product now and keep it away from children/pets until you confirm the notice.",
            "Open the cited notice and follow its recall remedy (refund, replacement or repair).",
            "Check the notice's serial/lot range against the label on your product.",
        ]
    if verdict == "POSSIBLE_RECALL":
        return [
            "Check the model/serial line on your label against the linked notice before using it again.",
            "Scan again with a close-up photo of the model/label area.",
        ]
    if verdict == "NO_MATCH_FOUND":
        return [
            "No matching notice was found in the sources searched - this is not proof of safety.",
            "Search the official regulator database for your region with the brand and model number.",
        ]
    return [
        "Photograph the label or back of the product showing brand, model/serial number, then scan again.",
        "Check the official regulator recall database for your region with the brand and model.",
    ]


def finalize_verdict(
    draft: VerdictDraft,
    extraction: Extraction,
    results: list[dict],
    *,
    search_status: str,
    queries: list[str],
    region: str = "auto",
) -> dict:
    """Apply citation/verdict guards and return the final verdict dict."""
    adjustments: list[str] = []
    result_map = {int(r["id"]): r for r in results}

    # 1. Citation verification -------------------------------------------------
    kept: list[dict] = []
    dropped: list[dict] = []
    for ev in draft.evidence:
        result = result_map.get(ev.result_id)
        if result is None:
            dropped.append({**ev.model_dump(), "reason": "unknown_result_id"})
            adjustments.append(f"dropped evidence with unknown result_id={ev.result_id}")
            continue
        if not quote_in_result(ev.quote, result):
            dropped.append({**ev.model_dump(), "reason": "quote_not_in_source"})
            adjustments.append(
                f"dropped evidence for result {ev.result_id}: quote not found in source"
            )
            continue
        kept.append(
            {
                "result_id": ev.result_id,
                "quote": ev.quote,
                "supports": ev.supports,
                "title": result.get("title", ""),
                "url": result.get("url", ""),
                "domain": result.get("domain", ""),
            }
        )

    # 2. Matched notice must be one of the retrieved results -------------------
    notice = draft.matched_notice
    notice_dict = _notice_to_dict(notice)
    valid_urls = {_normalize_url(r.get("url", "")) for r in results if r.get("url")}
    matched_url_ids = {
        int(r["id"]) for r in results if _normalize_url(r.get("url", "")) == _normalize_url(notice.url)
    }

    if notice.is_empty() and notice.url == "":
        notice_dict = _empty_notice()
    elif _normalize_url(notice.url) not in valid_urls:
        adjustments.append("dropped matched_notice: url was not among retrieved results")
        notice_dict = _empty_notice()
    elif not any(ev["result_id"] in matched_url_ids for ev in kept):
        adjustments.append("dropped matched_notice: no verified evidence quotes that result")
        notice_dict = _empty_notice()

    has_notice = bool(notice_dict.get("url") or notice_dict.get("title"))

    # 3. Verdict logic ----------------------------------------------------------
    verdict = draft.verdict
    summary = draft.summary
    missing_info = list(draft.missing_info)
    next_steps = list(draft.next_steps)
    mismatches = list(draft.mismatches)
    safety_first = bool(draft.safety_first)

    has_identity = extraction.has_identity()

    if not has_identity:
        if verdict != "NEEDS_MORE_INFO":
            adjustments.append("insufficient product identity - verdict set to NEEDS_MORE_INFO")
        verdict = "NEEDS_MORE_INFO"
        if not missing_info:
            missing_info.append("brand or model number not visible")
    elif search_status != "ok":
        adjustments.append(f"search was not available ({search_status}) - cannot rule on a recall")
        verdict = "NEEDS_MORE_INFO"
    else:
        if verdict == "LIKELY_RECALL":
            if not kept:
                verdict = "POSSIBLE_RECALL"
                adjustments.append(
                    "LIKELY_RECALL had no verified quote - downgraded to POSSIBLE_RECALL"
                )
            elif not any(ev["supports"] in ("brand", "model", "product") for ev in kept):
                verdict = "POSSIBLE_RECALL"
                adjustments.append(
                    "no verified quote confirmed the product identity - downgraded to POSSIBLE_RECALL"
                )
        if verdict == "POSSIBLE_RECALL":
            if not kept:
                verdict = "NEEDS_MORE_INFO"
                adjustments.append(
                    "POSSIBLE_RECALL had no verified quote - downgraded to NEEDS_MORE_INFO"
                )
        if verdict == "LIKELY_RECALL" and not has_notice:
            verdict = "POSSIBLE_RECALL"
            adjustments.append("LIKELY_RECALL had no valid matched notice - downgraded to POSSIBLE_RECALL")
        if verdict == "NO_MATCH_FOUND" and not results:
            verdict = "NEEDS_MORE_INFO"
            adjustments.append("NO_MATCH_FOUND without any retrieved result - set to NEEDS_MORE_INFO")

    # 4. Confidence cap ----------------------------------------------------------
    confidence = max(0.0, min(1.0, float(draft.confidence)))
    cap = CONFIDENCE_CAPS[verdict]
    if confidence > cap:
        confidence = cap

    # 5. Defaults & disclaimers ---------------------------------------------------
    if verdict != draft.verdict and draft.verdict != "NEEDS_MORE_INFO":
        if verdict == "NEEDS_MORE_INFO":
            summary = (
                f"A draft verdict of {draft.verdict} could not be backed by a verified quote from the "
                "retrieved sources, so no recall conclusion is reported. Photograph the label again or "
                "check the official regulator database manually."
            )
        else:
            summary = f"Downgraded from {draft.verdict} to {verdict}. {summary}".strip()

    if not summary:
        summary = {
            "LIKELY_RECALL": "A cited recall notice appears to match this product.",
            "POSSIBLE_RECALL": "A cited notice partly matches this product; confirm the model/serial.",
            "NO_MATCH_FOUND": "No matching recall notice was found in the retrieved results.",
            "NEEDS_MORE_INFO": "More information is needed before a recall check can be made.",
        }[verdict]

    if not next_steps:
        next_steps = _default_next_steps(verdict, region)

    if verdict in ("LIKELY_RECALL", "POSSIBLE_RECALL"):
        safety_first = True

    disclaimer = DISCLAIMER
    if verdict == "NO_MATCH_FOUND":
        disclaimer += (
            f" No matching notice was found across {len(results)} retrieved result(s); "
            "absence of a match is not proof that the product is safe."
        )

    return {
        "verdict": verdict,
        "confidence": round(confidence, 2),
        "summary": summary,
        "matched_notice": notice_dict,
        "evidence": kept,
        "dropped_evidence": dropped,
        "mismatches": mismatches,
        "missing_info": missing_info,
        "next_steps": next_steps,
        "safety_first": safety_first,
        "adjustments": adjustments,
        "disclaimer": disclaimer,
        "sources_considered": len(results),
        "queries": queries,
        "search_status": search_status,
        "draft_verdict": draft.verdict,
    }
