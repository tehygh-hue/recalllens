"""FastAPI surface tests (upload, reports, history, errors)."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from conftest import TINYRIDE_RESULT, extraction_payload, make_png, verdict_payload
from recalllens.app import create_app

PNG = make_png()


def queue_happy(fake_nebius, fake_tavily):
    fake_nebius.script.extend(
        [
            {"content": json.dumps(extraction_payload())},
            {"content": json.dumps(verdict_payload())},
        ]
    )
    fake_tavily.script.append({"status": 200, "json": {"results": [TINYRIDE_RESULT]}})


def make_client(settings, nebius_client, tavily_client):
    app = create_app(settings, nebius=nebius_client, tavily=tavily_client)
    return TestClient(app)


def test_healthz_and_index(settings, nebius_client, tavily_client):
    client = make_client(settings, nebius_client, tavily_client)
    health = client.get("/healthz").json()
    assert health["ok"] is True
    assert health["nebius_configured"] is True
    assert health["tavily_configured"] is True
    assert health["vision_model"] == "nvidia/Nemotron-3.5-Super-VL"

    page = client.get("/")
    assert page.status_code == 200
    assert "RecallLens" in page.text
    assert "Nemotron 3.5 Super VL" in page.text

    css = client.get("/static/styles.css")
    assert css.status_code == 200
    assert ".badge" in css.text


def test_upload_scan_returns_verdict_and_report(settings, nebius_client, tavily_client, fake_nebius, fake_tavily):
    queue_happy(fake_nebius, fake_tavily)
    client = make_client(settings, nebius_client, tavily_client)

    resp = client.post(
        "/api/scan",
        files={"image": ("seat.png", PNG, "image/png")},
        data={"note": "thrift store find", "region": "auto"},
    )
    assert resp.status_code == 200, resp.text
    record = resp.json()
    assert record["verdict"]["verdict"] == "LIKELY_RECALL"
    assert record["report_url"] == f"/scan/{record['id']}"
    scan_id = record["id"]

    report = client.get(f"/scan/{scan_id}")
    assert report.status_code == 200
    assert "LIKELY RECALL MATCH" in report.text
    assert "TinyRide has recalled its Infant Car Seat" in report.text
    assert "recalls.example.org" in report.text

    md = client.get(f"/scan/{scan_id}/report.md")
    assert md.status_code == 200
    assert "# RecallLens report" in md.text
    assert "LIKELY_RECALL" in md.text

    as_json = client.get(f"/scan/{scan_id}/report.json")
    assert as_json.status_code == 200
    assert as_json.json()["id"] == scan_id

    image = client.get(f"/api/scans/{scan_id}/image")
    assert image.status_code == 200
    assert image.headers["content-type"] == "image/jpeg"

    history = client.get("/api/scans").json()["scans"]
    assert len(history) == 1
    assert history[0]["id"] == scan_id
    assert history[0]["verdict"] == "LIKELY_RECALL"
    assert "TinyRide" in history[0]["title"]

    single = client.get(f"/api/scans/{scan_id}")
    assert single.status_code == 200
    assert single.json()["id"] == scan_id


def test_uploading_non_image_is_a_400(settings, nebius_client, tavily_client):
    client = make_client(settings, nebius_client, tavily_client)
    resp = client.post(
        "/api/scan",
        files={"image": ("notes.txt", b"just text", "text/plain")},
        data={"note": "", "region": "auto"},
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]["code"] == "unsupported_type"


def test_scan_without_nebius_key_is_a_503(tmp_path, settings, tavily_client):
    from dataclasses import replace

    no_key = replace(settings, nebius_api_key=None, data_dir=str(tmp_path / "nokey"))
    app = create_app(no_key, nebius=None, tavily=tavily_client)
    client = TestClient(app)

    health = client.get("/healthz").json()
    assert health["nebius_configured"] is False

    resp = client.post(
        "/api/scan",
        files={"image": ("seat.png", PNG, "image/png")},
        data={"note": "", "region": "auto"},
    )
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "nebius_api_key_missing"


def test_unknown_scan_is_404(settings, nebius_client, tavily_client):
    client = make_client(settings, nebius_client, tavily_client)
    assert client.get("/api/scans/doesnotexist").status_code == 404
    assert client.get("/scan/doesnotexist").status_code == 404
    assert client.get("/api/scans/doesnotexist/image").status_code == 404
