"""SQLite scan history and optional image storage."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    verdict TEXT NOT NULL,
    title TEXT NOT NULL,
    record_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scans_created ON scans(created_at DESC);
"""


def _db_path(data_dir: str | os.PathLike) -> Path:
    directory = Path(data_dir)
    directory.mkdir(parents=True, exist_ok=True)
    return directory / "recalllens.sqlite3"


def _connect(data_dir: str | os.PathLike) -> sqlite3.Connection:
    conn = sqlite3.connect(str(_db_path(data_dir)))
    conn.row_factory = sqlite3.Row
    conn.executescript(_SCHEMA)
    return conn


def _title_for(record: dict) -> str:
    ext = record.get("extraction") or {}
    parts = [ext.get("brand"), ext.get("product_name"), ext.get("model_number")]
    title = " ".join(p for p in parts if p).strip()
    return title or record.get("input", {}).get("filename") or "Untitled scan"


def save_scan(record: dict, data_dir: str | os.PathLike) -> None:
    with _connect(data_dir) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO scans (id, created_at, verdict, title, record_json) VALUES (?, ?, ?, ?, ?)",
            (
                record["id"],
                record["created_at"],
                record["verdict"]["verdict"],
                _title_for(record),
                json.dumps(record, ensure_ascii=False),
            ),
        )


def get_scan(scan_id: str, data_dir: str | os.PathLike) -> dict | None:
    with _connect(data_dir) as conn:
        row = conn.execute("SELECT record_json FROM scans WHERE id = ?", (scan_id,)).fetchone()
    if row is None:
        return None
    return json.loads(row["record_json"])


def list_scans(data_dir: str | os.PathLike, limit: int = 20) -> list[dict]:
    with _connect(data_dir) as conn:
        rows = conn.execute(
            "SELECT id, created_at, verdict, title FROM scans ORDER BY created_at DESC, rowid DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(row) for row in rows]


def save_image_bytes(data_dir: str | os.PathLike, scan_id: str, jpeg_bytes: bytes) -> str:
    uploads = Path(data_dir) / "uploads"
    uploads.mkdir(parents=True, exist_ok=True)
    path = uploads / f"{scan_id}.jpg"
    path.write_bytes(jpeg_bytes)
    return str(path)


def image_path(data_dir: str | os.PathLike, scan_id: str) -> Path | None:
    path = Path(data_dir) / "uploads" / f"{scan_id}.jpg"
    return path if path.exists() else None
