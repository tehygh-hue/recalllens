"""CLI test: `python -m recalllens.cli scan` against local fake servers."""

from __future__ import annotations

import json

from conftest import TINYRIDE_RESULT, extraction_payload, make_png, verdict_payload
from recalllens import cli


def test_cli_scan_writes_html_and_json(tmp_path, fake_nebius, fake_tavily, monkeypatch):
    fake_nebius.script.extend(
        [
            {"content": json.dumps(extraction_payload())},
            {"content": json.dumps(verdict_payload())},
        ]
    )
    fake_tavily.script.append({"status": 200, "json": {"results": [TINYRIDE_RESULT]}})

    monkeypatch.setenv("NEBIUS_API_KEY", "cli-test-key")
    monkeypatch.setenv("NEBIUS_BASE_URL", fake_nebius.base_url)
    monkeypatch.setenv("TAVILY_API_KEY", "cli-test-key")
    monkeypatch.setenv("TAVILY_BASE_URL", fake_tavily.base_url)
    monkeypatch.setenv("RECALLLENS_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RECALLLENS_MAX_RETRIES", "2")

    image_path = tmp_path / "seat.png"
    image_path.write_bytes(make_png())
    html_out = tmp_path / "report.html"
    json_out = tmp_path / "record.json"

    code = cli.main(
        [
            "scan",
            str(image_path),
            "--note",
            "CLI test",
            "--region",
            "auto",
            "--html-out",
            str(html_out),
            "--json-out",
            str(json_out),
        ]
    )
    assert code == 0
    assert html_out.exists() and "LIKELY RECALL MATCH" in html_out.read_text(encoding="utf-8")
    record = json.loads(json_out.read_text(encoding="utf-8"))
    assert record["verdict"]["verdict"] == "LIKELY_RECALL"
    assert (tmp_path / "data" / "recalllens.sqlite3").exists()
    assert record["input"]["image"]["stored_path"]
