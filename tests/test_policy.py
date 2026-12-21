"""Deterministic citation & verdict guard tests."""

from __future__ import annotations

from conftest import PRODUCT_URL, TINYRIDE_RESULT, extraction_payload, verdict_payload
from recalllens.policy import finalize_verdict, quote_in_result
from recalllens.schemas import Extraction, VerdictDraft

RESULT_1 = {
    "id": 1,
    "title": TINYRIDE_RESULT["title"],
    "url": TINYRIDE_RESULT["url"],
    "domain": "recalls.example.org",
    "content": TINYRIDE_RESULT["content"],
    "published_date": "2026-11-02",
    "score": 0.95,
}

OTHER_RESULT = {
    "id": 1,
    "title": "Acme recalls electric kettles (AK-300) over burn hazard",
    "url": "https://recalls.example.org/acme-ak300",
    "domain": "recalls.example.org",
    "content": "Acme recalled its electric kettle model AK-300 because the handle can detach.",
    "published_date": "2026-10-01",
    "score": 0.7,
}


def _extraction(**overrides) -> Extraction:
    return Extraction.model_validate(extraction_payload(**overrides))


def _draft(**overrides) -> VerdictDraft:
    return VerdictDraft.model_validate(verdict_payload(**overrides))


def test_quote_in_result_handles_whitespace_case_and_ellipsis():
    assert quote_in_result("TinyRide has recalled its Infant Car Seat, model TR-220", RESULT_1)
    assert quote_in_result("tinyride HAS recalled its infant car seat", RESULT_1)
    assert quote_in_result("The seat can detach from its base, posing a fall hazard…", RESULT_1)
    assert not quote_in_result("CPSC recalled every TinyRide seat forever", RESULT_1)
    assert not quote_in_result("TR-220", RESULT_1)  # too short to count as a quote


def test_verified_evidence_and_notice_are_kept_for_likely_recall():
    final = finalize_verdict(
        _draft(),
        _extraction(),
        [RESULT_1],
        search_status="ok",
        queries=["TinyRide TR-220 infant car seat recall"],
    )
    assert final["verdict"] == "LIKELY_RECALL"
    assert final["confidence"] == 0.91
    assert len(final["evidence"]) == 2
    assert final["dropped_evidence"] == []
    assert final["adjustments"] == []
    assert final["matched_notice"]["url"] == PRODUCT_URL
    assert final["safety_first"] is True


def test_fabricated_quote_is_dropped_and_verdict_downgraded():
    draft = _draft(
        evidence=[
            {
                "result_id": 1,
                "quote": "CPSC has ordered a total ban of TinyRide seats",
                "supports": "model",
            }
        ]
    )
    final = finalize_verdict(_draft_with(draft), _extraction(), [RESULT_1], search_status="ok", queries=["q"])

    assert final["verdict"] == "NEEDS_MORE_INFO"
    assert final["draft_verdict"] == "LIKELY_RECALL"
    assert final["evidence"] == []
    assert len(final["dropped_evidence"]) == 1
    assert final["dropped_evidence"][0]["reason"] == "quote_not_in_source"
    assert final["matched_notice"]["url"] == ""
    assert any("downgraded" in a for a in final["adjustments"])
    assert final["confidence"] <= 0.4


def _draft_with(draft: VerdictDraft) -> VerdictDraft:
    return draft


def test_unknown_result_id_is_dropped():
    draft = _draft(
        evidence=[{"result_id": 99, "quote": "TinyRide has recalled its Infant Car Seat", "supports": "model"}]
    )
    final = finalize_verdict(draft, _extraction(), [RESULT_1], search_status="ok", queries=["q"])
    assert final["evidence"] == []
    assert final["dropped_evidence"][0]["reason"] == "unknown_result_id"
    assert final["verdict"] == "NEEDS_MORE_INFO"


def test_notice_url_not_in_results_is_dropped():
    draft = _draft(
        matched_notice={
            **verdict_payload()["matched_notice"],
            "url": "https://fake-recalls.example.com/not-real",
        }
    )
    final = finalize_verdict(draft, _extraction(), [RESULT_1], search_status="ok", queries=["q"])
    assert final["matched_notice"]["url"] == ""
    assert final["verdict"] == "POSSIBLE_RECALL"
    assert any("matched_notice" in a for a in final["adjustments"])


def test_likely_with_only_hazard_evidence_downgrades_to_possible():
    draft = _draft(
        evidence=[
            {
                "result_id": 1,
                "quote": "The seat can detach from its base, posing a fall hazard.",
                "supports": "hazard",
            }
        ]
    )
    final = finalize_verdict(draft, _extraction(), [RESULT_1], search_status="ok", queries=["q"])
    assert final["verdict"] == "POSSIBLE_RECALL"
    assert final["confidence"] <= 0.8
    assert final["matched_notice"]["url"] == PRODUCT_URL
    assert any("product identity" in a for a in final["adjustments"])


def test_no_match_found_requires_actual_results():
    draft = _draft(
        verdict="NO_MATCH_FOUND",
        confidence=0.7,
        summary="No matching notice.",
        matched_notice={},
        evidence=[],
        safety_first=False,
    )
    without_results = finalize_verdict(draft, _extraction(), [], search_status="ok", queries=["q"])
    assert without_results["verdict"] == "NEEDS_MORE_INFO"

    with_results = finalize_verdict(draft, _extraction(), [OTHER_RESULT], search_status="ok", queries=["q"])
    assert with_results["verdict"] == "NO_MATCH_FOUND"
    assert "not proof" in with_results["disclaimer"]
    assert with_results["confidence"] <= 0.85


def test_search_unavailable_never_reports_recall_or_clear():
    final = finalize_verdict(_draft(), _extraction(), [], search_status="skipped_no_key", queries=[])
    assert final["verdict"] == "NEEDS_MORE_INFO"
    assert final["confidence"] <= 0.4
    assert final["evidence"] == []
    assert final["adjustments"]


def test_insufficient_identity_forces_needs_more_info():
    extraction = _extraction(brand="", product_name="", model_number="", search_identifiers=[])
    final = finalize_verdict(_draft(), extraction, [RESULT_1], search_status="ok", queries=["q"])
    assert final["verdict"] == "NEEDS_MORE_INFO"
    assert final["missing_info"]


def test_default_next_steps_when_model_returns_none():
    draft = _draft(verdict="NO_MATCH_FOUND", evidence=[], matched_notice={}, next_steps=[], summary="")
    final = finalize_verdict(draft, _extraction(), [OTHER_RESULT], search_status="ok", queries=["q"])
    assert final["verdict"] == "NO_MATCH_FOUND"
    assert len(final["next_steps"]) >= 1
    assert final["summary"]
