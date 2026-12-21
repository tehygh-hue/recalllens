"""Minimal direct client for Nebius Token Factory (OpenAI-compatible API).

The hackathon rules require runtime calls to the Token Factory inference API
directly, not through a third-party router. This module posts straight to
`{NEBIUS_BASE_URL}/chat/completions` with a Bearer API key.

Base URL is configurable so tests can point it at a local fake server.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import httpx


class ProviderError(RuntimeError):
    """A failed call to a model/search provider (after retries)."""

    def __init__(self, message: str, *, status: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.message = message
        self.status = status
        self.retryable = retryable


RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}


@dataclass
class ChatResult:
    content: str
    model: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0
    attempts: int = 1
    finish_reason: str = ""
    refusal: str | None = None
    raw_usage: dict[str, Any] = field(default_factory=dict)


def _content_to_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
            elif isinstance(part, str):
                parts.append(part)
        return "".join(parts)
    return ""


class NebiusClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.tokenfactory.nebius.com/v1",
        *,
        timeout_s: float = 60.0,
        max_retries: int = 3,
        retry_backoff_s: float = 0.5,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
    ):
        if not api_key:
            raise ValueError("NebiusClient requires an API key")
        self.api_key = api_key
        self.base_url = base_url.rstrip("/")
        self.max_retries = max(1, int(max_retries))
        self.retry_backoff_s = retry_backoff_s
        self._sleep = sleep
        kwargs: dict[str, Any] = {"timeout": timeout_s}
        if transport is not None:
            kwargs["transport"] = transport
        self._client = httpx.Client(**kwargs)

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "NebiusClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        response_format: dict[str, Any] | None = None,
        max_tokens: int = 1200,
        temperature: float = 0.0,
    ) -> ChatResult:
        url = f"{self.base_url}/chat/completions"
        payload: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
        }
        if response_format is not None:
            payload["response_format"] = response_format

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "RecallLens/0.1 (+Nebius AI Builder Hackathon)",
        }

        last_error: ProviderError | None = None
        for attempt in range(1, self.max_retries + 1):
            started = time.perf_counter()
            try:
                resp = self._client.post(url, json=payload, headers=headers)
            except httpx.HTTPError as exc:
                last_error = ProviderError(
                    f"Network error calling Nebius Token Factory: {exc}", retryable=True
                )
                if attempt < self.max_retries:
                    self._backoff(attempt, None)
                    continue
                raise last_error from exc

            latency_ms = round((time.perf_counter() - started) * 1000, 1)

            if resp.status_code == 200:
                try:
                    data = resp.json()
                    choice = data["choices"][0]
                    message = choice.get("message") or {}
                    content = _content_to_text(message.get("content"))
                    usage = data.get("usage") or {}
                    return ChatResult(
                        content=content,
                        model=data.get("model") or model,
                        prompt_tokens=int(usage.get("prompt_tokens") or 0),
                        completion_tokens=int(usage.get("completion_tokens") or 0),
                        total_tokens=int(usage.get("total_tokens") or 0),
                        latency_ms=latency_ms,
                        attempts=attempt,
                        finish_reason=str(choice.get("finish_reason") or ""),
                        refusal=message.get("refusal"),
                        raw_usage=usage,
                    )
                except (ValueError, KeyError, IndexError, TypeError) as exc:
                    last_error = ProviderError(
                        f"Malformed response from Nebius Token Factory: {exc}", retryable=False
                    )
                    raise last_error from exc

            body_excerpt = resp.text[:300].replace("\n", " ")
            last_error = ProviderError(
                f"Nebius Token Factory HTTP {resp.status_code}: {body_excerpt}",
                status=resp.status_code,
                retryable=resp.status_code in RETRYABLE_STATUS,
            )
            if resp.status_code in RETRYABLE_STATUS and attempt < self.max_retries:
                retry_after = resp.headers.get("Retry-After")
                self._backoff(attempt, retry_after)
                continue
            raise last_error

        raise last_error or ProviderError("Nebius Token Factory call failed")

    def _backoff(self, attempt: int, retry_after: str | None) -> None:
        delay = self.retry_backoff_s * (2 ** (attempt - 1))
        if retry_after:
            try:
                delay = min(float(retry_after), 30.0)
            except ValueError:
                pass
        if delay > 0:
            self._sleep(delay)
