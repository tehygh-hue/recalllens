"""Local fake providers for offline tests and demos (development only).

These servers speak the real wire protocol: an OpenAI-compatible
`/v1/chat/completions` endpoint for Nebius Token Factory and a `/search`
endpoint for Tavily. Pointing the real clients at them lets the test suite
exercise the full HTTP path without an API key or network access.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable


def completion_payload(
    content: str,
    *,
    model: str = "nvidia/Nemotron-3.5-Super-VL",
    prompt_tokens: int = 300,
    completion_tokens: int = 120,
    refusal: str | None = None,
    finish_reason: str = "stop",
) -> dict[str, Any]:
    return {
        "id": "chatcmpl-local",
        "object": "chat.completion",
        "created": 1766280000,
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                    "refusal": refusal,
                },
                "finish_reason": finish_reason,
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


class _FakeServer:
    """Base threaded HTTP server with a scripted response queue."""

    def __init__(self) -> None:
        self.requests: list[dict] = []
        self.script: list[Any] = []
        self.default: Any = None  # used once the script queue is empty
        self._lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):  # silence test output
                return

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    body = json.loads(raw.decode("utf-8")) if raw else {}
                except ValueError:
                    body = {"_raw": raw.decode("utf-8", "replace")}
                entry = {
                    "path": self.path,
                    "authorization": self.headers.get("Authorization", ""),
                    "headers": {k.lower(): v for k, v in self.headers.items()},
                    "body": body,
                }
                with outer._lock:
                    outer.requests.append(entry)
                    scripted = outer.script.pop(0) if outer.script else outer.default

                status, headers, payload = outer._resolve(scripted, entry)
                data = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                for key, value in (headers or {}).items():
                    self.send_header(key, str(value))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._httpd.server_address[1]
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    def _resolve(self, scripted: Any, entry: dict) -> tuple[int, dict | None, Any]:
        raise NotImplementedError

    def start(self):
        self._thread.start()
        return self

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()


class FakeNebiusServer(_FakeServer):
    """OpenAI-compatible /v1/chat/completions fake."""

    def _resolve(self, scripted: Any, entry: dict):
        if scripted is None:
            return 500, None, {"error": "FakeNebiusServer: script exhausted"}
        if callable(scripted):
            scripted = scripted(entry["body"])
        if isinstance(scripted, tuple):
            scripted = {"status": scripted[0], "json": scripted[1]}
        status = int(scripted.get("status", 200))
        if status != 200:
            return status, scripted.get("headers"), scripted.get("json") or {
                "error": scripted.get("text", "error")
            }
        body = entry["body"]
        if "json" in scripted:
            # Allow {content: "..."} shorthand to be wrapped as a chat completion.
            payload = scripted["json"]
            if isinstance(payload, dict) and "choices" not in payload and "content" in payload:
                payload = completion_payload(
                    payload["content"],
                    model=body.get("model", "nvidia/Nemotron-3.5-Super-VL"),
                    prompt_tokens=payload.get("prompt_tokens", 300),
                    completion_tokens=payload.get("completion_tokens", 120),
                    refusal=payload.get("refusal"),
                )
            elif isinstance(payload, dict) and "choices" in payload:
                payload.setdefault("model", body.get("model", "nvidia/Nemotron-3.5-Super-VL"))
            return 200, None, payload
        if "content" in scripted:
            payload = completion_payload(
                scripted["content"],
                model=body.get("model", "nvidia/Nemotron-3.5-Super-VL"),
                prompt_tokens=scripted.get("prompt_tokens", 300),
                completion_tokens=scripted.get("completion_tokens", 120),
                refusal=scripted.get("refusal"),
            )
            return 200, None, payload
        return 200, None, completion_payload("", model=body.get("model", "nvidia/Nemotron-3.5-Super-VL"))

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"


class FakeTavilyServer(_FakeServer):
    """POST /search fake."""

    def _resolve(self, scripted: Any, entry: dict):
        if scripted is None:
            return 200, None, {"results": []}
        if callable(scripted):
            scripted = scripted(entry["body"])
        if isinstance(scripted, tuple):
            scripted = {"status": scripted[0], "json": scripted[1]}
        status = int(scripted.get("status", 200))
        payload = scripted.get("json", {"results": []})
        if status != 200:
            payload = scripted.get("json") or {"detail": scripted.get("text", "error")}
        return status, scripted.get("headers"), payload

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


def push_tavily(server: FakeTavilyServer, results: list[dict], *, status: int = 200) -> None:
    server.script.append({"status": status, "json": {"results": results}})


def tavily_result(title: str, url: str, content: str, score: float = 0.9, published_date: str = "") -> dict:
    return {
        "title": title,
        "url": url,
        "content": content,
        "score": score,
        "published_date": published_date,
    }
