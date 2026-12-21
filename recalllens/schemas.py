"""Data models and the strict JSON schemas sent to Nebius Token Factory."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, field_validator

CATEGORIES = (
    "baby_children",
    "electronics",
    "appliance",
    "furniture",
    "sports_outdoor",
    "clothing_textile",
    "food_contact",
    "toy",
    "vehicle_part",
    "power_tool",
    "cosmetic",
    "other",
    "unknown",
)

VERDICTS = ("LIKELY_RECALL", "POSSIBLE_RECALL", "NO_MATCH_FOUND", "NEEDS_MORE_INFO")
SUPPORTS = ("brand", "model", "product", "hazard", "remedy", "date", "other")


def _clean_text(value):
    if value is None:
        return ""
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return " ".join(value.replace("\x00", "").split())
    return ""


def _clean_list(value):
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    out: list[str] = []
    for item in value:
        text = _clean_text(item)
        if text and text not in out:
            out.append(text)
    return out


# --------------------------------------------------------------------------
# Stage 1 — product identification (vision)
# --------------------------------------------------------------------------

ITEM_FIELDS = [
    "label_text",
    "brand",
    "product_name",
    "model_number",
    "serial_or_lot",
    "manufacture_date",
    "category",
    "market_marks",
    "visible_risks",
    "search_identifiers",
    "confidence",
    "missing_critical_info",
    "injection_detected",
    "injection_note",
]

EXTRACTION_JSON_SCHEMA = {
    "name": "recall_extraction",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "label_text": {"type": "string"},
            "brand": {"type": "string"},
            "product_name": {"type": "string"},
            "model_number": {"type": "string"},
            "serial_or_lot": {"type": "string"},
            "manufacture_date": {"type": "string"},
            "category": {"type": "string", "enum": list(CATEGORIES)},
            "market_marks": {"type": "array", "items": {"type": "string"}},
            "visible_risks": {"type": "array", "items": {"type": "string"}},
            "search_identifiers": {"type": "array", "items": {"type": "string"}},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "missing_critical_info": {"type": "array", "items": {"type": "string"}},
            "injection_detected": {"type": "boolean"},
            "injection_note": {"type": "string"},
        },
        "required": list(ITEM_FIELDS),
    },
}


class Extraction(BaseModel):
    model_config = ConfigDict(extra="ignore")

    label_text: str = ""
    brand: str = ""
    product_name: str = ""
    model_number: str = ""
    serial_or_lot: str = ""
    manufacture_date: str = ""
    category: str = "unknown"
    market_marks: list[str] = Field(default_factory=list)
    visible_risks: list[str] = Field(default_factory=list)
    search_identifiers: list[str] = Field(default_factory=list)
    confidence: float = 0.0
    missing_critical_info: list[str] = Field(default_factory=list)
    injection_detected: bool = False
    injection_note: str = ""

    @field_validator(
        "label_text",
        "brand",
        "product_name",
        "model_number",
        "serial_or_lot",
        "manufacture_date",
        "injection_note",
        mode="before",
    )
    @classmethod
    def _text(cls, v):
        return _clean_text(v)

    @field_validator("market_marks", "visible_risks", "search_identifiers", "missing_critical_info", mode="before")
    @classmethod
    def _lists(cls, v):
        return _clean_list(v)

    @field_validator("category", mode="before")
    @classmethod
    def _category(cls, v):
        text = _clean_text(v).lower().replace(" ", "_").replace("-", "_")
        return text if text in CATEGORIES else "other"

    @field_validator("confidence", mode="before")
    @classmethod
    def _confidence(cls, v):
        try:
            number = float(v)
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, min(1.0, number))

    @field_validator("injection_detected", mode="before")
    @classmethod
    def _bool(cls, v):
        if isinstance(v, str):
            return v.strip().lower() in ("true", "1", "yes")
        return bool(v)

    def has_identity(self) -> bool:
        """Enough identity to run a meaningful recall search?"""
        brand_or_product = bool(self.brand.strip() or self.product_name.strip())
        return brand_or_product and bool(
            self.model_number.strip()
            or self.search_identifiers
            or self.product_name.strip()
        )


# --------------------------------------------------------------------------
# Stage 3 — evidence verification
# --------------------------------------------------------------------------

VERDICT_JSON_SCHEMA = {
    "name": "recall_verdict",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "verdict": {"type": "string", "enum": list(VERDICTS)},
            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            "summary": {"type": "string"},
            "matched_result_ids": {"type": "array", "items": {"type": "integer"}},
            "matched_notice": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "title": {"type": "string"},
                    "url": {"type": "string"},
                    "source": {"type": "string"},
                    "recall_id": {"type": "string"},
                    "published": {"type": "string"},
                    "hazard": {"type": "string"},
                    "remedy": {"type": "string"},
                    "affected_products": {"type": "string"},
                },
                "required": [
                    "title",
                    "url",
                    "source",
                    "recall_id",
                    "published",
                    "hazard",
                    "remedy",
                    "affected_products",
                ],
            },
            "evidence": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "result_id": {"type": "integer"},
                        "quote": {"type": "string"},
                        "supports": {"type": "string", "enum": list(SUPPORTS)},
                    },
                    "required": ["result_id", "quote", "supports"],
                },
            },
            "mismatches": {"type": "array", "items": {"type": "string"}},
            "missing_info": {"type": "array", "items": {"type": "string"}},
            "next_steps": {"type": "array", "items": {"type": "string"}},
            "safety_first": {"type": "boolean"},
        },
        "required": [
            "verdict",
            "confidence",
            "summary",
            "matched_result_ids",
            "matched_notice",
            "evidence",
            "mismatches",
            "missing_info",
            "next_steps",
            "safety_first",
        ],
    },
}


class MatchedNotice(BaseModel):
    model_config = ConfigDict(extra="ignore")

    title: str = ""
    url: str = ""
    source: str = ""
    recall_id: str = ""
    published: str = ""
    hazard: str = ""
    remedy: str = ""
    affected_products: str = ""

    @field_validator(
        "title",
        "url",
        "source",
        "recall_id",
        "published",
        "hazard",
        "remedy",
        "affected_products",
        mode="before",
    )
    @classmethod
    def _text(cls, v):
        return _clean_text(v)

    def is_empty(self) -> bool:
        return not (self.title or self.url or self.hazard)


class EvidenceItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    result_id: int = 0
    quote: str = ""
    supports: str = "other"

    @field_validator("result_id", mode="before")
    @classmethod
    def _rid(cls, v):
        try:
            return int(v)
        except (TypeError, ValueError):
            return -1

    @field_validator("quote", mode="before")
    @classmethod
    def _quote(cls, v):
        return _clean_text(v)

    @field_validator("supports", mode="before")
    @classmethod
    def _supports(cls, v):
        text = _clean_text(v).lower()
        return text if text in SUPPORTS else "other"


class VerdictDraft(BaseModel):
    model_config = ConfigDict(extra="ignore")

    verdict: str = "NEEDS_MORE_INFO"
    confidence: float = 0.0
    summary: str = ""
    matched_result_ids: list[int] = Field(default_factory=list)
    matched_notice: MatchedNotice = Field(default_factory=MatchedNotice)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    mismatches: list[str] = Field(default_factory=list)
    missing_info: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    safety_first: bool = False

    @field_validator("verdict", mode="before")
    @classmethod
    def _verdict(cls, v):
        text = _clean_text(v).upper().replace(" ", "_")
        return text if text in VERDICTS else "NEEDS_MORE_INFO"

    @field_validator("confidence", mode="before")
    @classmethod
    def _confidence(cls, v):
        try:
            number = float(v)
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, min(1.0, number))

    @field_validator("summary", mode="before")
    @classmethod
    def _summary(cls, v):
        return _clean_text(v)

    @field_validator("matched_result_ids", mode="before")
    @classmethod
    def _ids(cls, v):
        out: list[int] = []
        if isinstance(v, (list, tuple)):
            for item in v:
                try:
                    out.append(int(item))
                except (TypeError, ValueError):
                    continue
        return out

    @field_validator("matched_notice", mode="before")
    @classmethod
    def _notice(cls, v):
        return v if isinstance(v, dict) else {}

    @field_validator("evidence", mode="before")
    @classmethod
    def _evidence(cls, v):
        return v if isinstance(v, list) else []

    @field_validator("mismatches", "missing_info", "next_steps", mode="before")
    @classmethod
    def _lists(cls, v):
        return _clean_list(v)

    @field_validator("safety_first", mode="before")
    @classmethod
    def _bool(cls, v):
        if isinstance(v, str):
            return v.strip().lower() in ("true", "1", "yes")
        return bool(v)


def schema_for_prompt(schema: dict) -> str:
    """Compact JSON schema text embedded in the user prompt (models follow both)."""
    import json

    return json.dumps(schema["schema"], ensure_ascii=False, separators=(",", ":"))
