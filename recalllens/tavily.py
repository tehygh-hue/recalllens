"""Tavily Search client used to retrieve live recall notices.

Tavily is a Builder Program partner; the hackathon's Best Use of Tavily prize
requires a functional runtime call to the Tavily API. This posts directly to
`{TAVILY_BASE_URL}/search`.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

import httpx

from .nebius import RETRYABLE_STATUS, ProviderError


@dataclass
class TavilyResult:
    title: str
    url: str
    content: str
    score: float = 0.0
    published_date: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "url": self.url,
            "content": self.content,
            "score": self.score,
            "published_date": self.published_date,
        }


class TavilyClient:
    def __init__(
        self,
        api_key: str,
        base_url: str = "https://api.tavily.com",
        *,
        timeout_s: float = 30.0,
        max_retries: int = 3,
        retry_backoff_s: float = 0.5,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
    ):
        if not api_key:
            raise ValueError("TavilyClient requires an API key")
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

    def __enter__(self) -> "TavilyClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def search(
        self,
        query: str,
        *,
        max_results: int = 4,
        include_domains: list[str] | None = None,
        search_depth: str = "basic",
    ) -> list[TavilyResult]:
        url = f"{self.base_url}/search"
        payload: dict[str, Any] = {
            "query": query,
            "search_depth": search_depth,
            "topic": "general",
            "max_results": max_results,
            "include_answer": False,
            "include_raw_content": False,
        }
        if include_domains:
            payload["include_domains"] = include_domains

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "RecallLens/0.1 (+Nebius AI Builder Hackathon)",
        }

        last_error: ProviderError | None = None
        for attempt in range(1, self.max_retries + 1):
            try:
                resp = self._client.post(url, json=payload, headers=headers)
            except httpx.HTTPError as exc:
                last_error = ProviderError(f"Network error calling Tavily: {exc}", retryable=True)
                if attempt < self.max_retries:
                    self._backoff(attempt, None)
                    continue
                raise last_error from exc

            if resp.status_code == 200:
                try:
                    data = resp.json()
                except ValueError as exc:
                    raise ProviderError(f"Malformed Tavily response: {exc}") from exc
                results = []
                for raw in data.get("results") or []:
                    if not isinstance(raw, dict):
                        continue
                    results.append(
                        TavilyResult(
                            title=str(raw.get("title") or "").strip(),
                            url=str(raw.get("url") or "").strip(),
                            content=str(raw.get("content") or "").strip(),
                            score=float(raw.get("score") or 0.0),
                            published_date=str(raw.get("published_date") or "").strip(),
                        )
                    )
                return results

            body_excerpt = resp.text[:300].replace("\n", " ")
            last_error = ProviderError(
                f"Tavily HTTP {resp.status_code}: {body_excerpt}",
                status=resp.status_code,
                retryable=resp.status_code in RETRYABLE_STATUS,
            )
            if resp.status_code in RETRYABLE_STATUS and attempt < self.max_retries:
                retry_after = resp.headers.get("Retry-After")
                self._backoff(attempt, retry_after)
                continue
            raise last_error

        raise last_error or ProviderError("Tavily call failed")

    def _backoff(self, attempt: int, retry_after: str | None) -> None:
        delay = self.retry_backoff_s * (2 ** (attempt - 1))
        if retry_after:
            try:
                delay = min(float(retry_after), 30.0)
            except ValueError:
                pass
        if delay > 0:
            self._sleep(delay)
