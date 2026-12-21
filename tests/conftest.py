"""Shared fixtures: fake Token Factory + Tavily servers and sample payloads."""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from recalllens.config import Settings  # noqa: E402
from recalllens.devtools import (  # noqa: E402
    FakeNebiusServer,
    FakeTavilyServer,
    tavily_result,
)
from recalllens.nebius import NebiusClient  # noqa: E402
from recalllens.tavily import TavilyClient  # noqa: E402

PRODUCT_URL = "https://recalls.example.org/cpsc/tinyride-tr220"

EXTRACTION = {
    "label_text": (
        "TinyRide Infant Car Seat\nModel: TR-220\nManufactured: 2019-03\n"
        "Batch B-0417\nRear-facing 4-35 lb"
    ),
    "brand": "TinyRide",
    "product_name": "Infant Car Seat",
    "model_number": "TR-220",
    "serial_or_lot": "B-0417",
    "manufacture_date": "2019-03",
    "category": "baby_children",
    "market_marks": ["US"],
    "visible_risks": [],
    "search_identifiers": ["TinyRide TR-220 infant car seat"],
    "confidence": 0.92,
    "missing_critical_info": [],
    "injection_detected": False,
    "injection_note": "",
}

TINYRIDE_RESULT = tavily_result(
    "TinyRide Recalls Infant Car Seats (Model TR-220) Due to Fall Hazard | CPSC.gov",
    PRODUCT_URL,
    (
        "TinyRide has recalled its Infant Car Seat, model TR-220, manufactured March 2019 "
        "(batch B-0417). The seat can detach from its base, posing a fall hazard. Consumers "
        "should stop using the product and contact TinyRide for a free replacement base."
    ),
    score=0.95,
    published_date="2026-11-02",
)

VERDICT = {
    "verdict": "LIKELY_RECALL",
    "confidence": 0.91,
    "summary": "TinyRide TR-220 infant car seats from batch B-0417 were recalled for a fall hazard.",
    "matched_result_ids": [1],
    "matched_notice": {
        "title": "TinyRide Recalls Infant Car Seats (Model TR-220) Due to Fall Hazard",
        "url": PRODUCT_URL,
        "source": "CPSC.gov",
        "recall_id": "26-0417",
        "published": "2026-11-02",
        "hazard": "Seat can detach from base; fall hazard",
        "remedy": "Free replacement base",
        "affected_products": "TinyRide Infant Car Seat, model TR-220, batch B-0417",
    },
    "evidence": [
        {
            "result_id": 1,
            "quote": "TinyRide has recalled its Infant Car Seat, model TR-220",
            "supports": "model",
        },
        {
            "result_id": 1,
            "quote": "The seat can detach from its base, posing a fall hazard.",
            "supports": "hazard",
        },
    ],
    "mismatches": [],
    "missing_info": [],
    "next_steps": [
        "Stop using the car seat now and keep it away from children until you confirm the notice.",
        "Contact TinyRide for the free replacement base described in the notice.",
    ],
    "safety_first": True,
}


def extraction_payload(**overrides):
    payload = dict(EXTRACTION)
    payload.update(overrides)
    return payload


def verdict_payload(**overrides):
    payload = json.loads(json.dumps(VERDICT))
    payload.update(overrides)
    return payload


def make_png(width: int = 640, height: int = 480, text: str = "TinyRide TR-220") -> bytes:
    img = Image.new("RGB", (width, height), (244, 242, 236))
    draw = ImageDraw.Draw(img)
    if width > 60 and height > 60:
        draw.rectangle([20, 20, width - 20, height - 20], outline=(30, 30, 30), width=3)
        draw.text((40, 60), text, fill=(20, 20, 20))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def fake_nebius():
    with FakeNebiusServer() as server:
        yield server


@pytest.fixture
def fake_tavily():
    with FakeTavilyServer() as server:
        yield server


@pytest.fixture
def settings(tmp_path, fake_nebius, fake_tavily):
    return Settings(
        nebius_api_key="test-nebius-key",
        nebius_base_url=fake_nebius.base_url,
        tavily_api_key="test-tavily-key",
        tavily_base_url=fake_tavily.base_url,
        data_dir=str(tmp_path / "data"),
        max_retries=3,
        retry_backoff_s=0.0,
        timeout_s=5.0,
        max_results_total=6,
        results_per_query=3,
        max_queries=3,
        store_images=True,
    )


@pytest.fixture
def nebius_client(settings):
    client = NebiusClient(
        settings.nebius_api_key,
        settings.nebius_base_url,
        timeout_s=5.0,
        max_retries=3,
        retry_backoff_s=0.0,
        sleep=lambda _s: None,
    )
    yield client
    client.close()


@pytest.fixture
def tavily_client(settings):
    client = TavilyClient(
        settings.tavily_api_key,
        settings.tavily_base_url,
        timeout_s=5.0,
        max_retries=3,
        retry_backoff_s=0.0,
        sleep=lambda _s: None,
    )
    yield client
    client.close()
