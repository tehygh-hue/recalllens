"""Provider-level tests: real HTTP against local fake Token Factory/Tavily servers."""

from __future__ import annotations

import json

import pytest

from recalllens.nebius import NebiusClient, ProviderError
from recalllens.pricing import estimate_cost_usd
from recalllens.tavily import TavilyClient


def test_nebius_chat_success_sends_direct_token_factory_request(fake_nebius, nebius_client):
    fake_nebius.script.append(
        {
            "content": '{"hello": "world"}',
            "prompt_tokens": 1200,
            "completion_tokens": 300,
        }
    )
    result = nebius_client.chat(
        model="nvidia/Nemotron-3.5-Super-VL",
        messages=[{"role": "user", "content": "hi"}],
        response_format={"type": "json_object"},
        max_tokens=100,
    )

    assert result.content == '{"hello": "world"}'
    assert result.prompt_tokens == 1200
    assert result.completion_tokens == 300
    assert result.total_tokens == 1500
    assert result.attempts == 1
    assert result.model == "nvidia/Nemotron-3.5-Super-VL"

    req = fake_nebius.requests[0]
    assert req["path"] == "/v1/chat/completions"
    assert req["authorization"] == "Bearer test-nebius-key"
    assert req["body"]["model"] == "nvidia/Nemotron-3.5-Super-VL"
    assert req["body"]["response_format"] == {"type": "json_object"}
    assert req["body"]["stream"] is False


def test_nebius_retries_on_503_then_succeeds(fake_nebius, nebius_client):
    fake_nebius.script.extend(
        [
            {"status": 503, "text": "upstream busy"},
            {"content": "recovered"},
        ]
    )
    result = nebius_client.chat(
        model="nvidia/Nemotron-3.5-Super-VL",
        messages=[{"role": "user", "content": "hi"}],
    )
    assert result.content == "recovered"
    assert result.attempts == 2
    assert len(fake_nebius.requests) == 2


def test_nebius_429_exhausts_retries_and_raises(fake_nebius):
    client = NebiusClient(
        "k",
        fake_nebius.base_url,
        max_retries=3,
        retry_backoff_s=0.0,
        sleep=lambda _s: None,
    )
    fake_nebius.default = {"status": 429, "text": "rate limited"}
    with pytest.raises(ProviderError) as info:
        client.chat(model="m", messages=[{"role": "user", "content": "hi"}])
    assert info.value.status == 429
    assert info.value.retryable is True
    assert len(fake_nebius.requests) == 3
    client.close()


def test_nebius_does_not_retry_client_errors(fake_nebius):
    client = NebiusClient(
        "k",
        fake_nebius.base_url,
        max_retries=3,
        retry_backoff_s=0.0,
        sleep=lambda _s: None,
    )
    fake_nebius.script.append({"status": 400, "text": "bad model"})
    with pytest.raises(ProviderError) as info:
        client.chat(model="m", messages=[{"role": "user", "content": "hi"}])
    assert info.value.status == 400
    assert len(fake_nebius.requests) == 1
    client.close()


def test_nebius_joins_list_content_and_records_refusal(fake_nebius, nebius_client):
    fake_nebius.script.append(
        {
            "status": 200,
            "json": {
                "model": "nvidia/Nemotron-3.5-Super-VL",
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": [{"type": "text", "text": "part1 "}, {"type": "text", "text": "part2"}],
                            "refusal": None,
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        }
    )
    result = nebius_client.chat(model="m", messages=[{"role": "user", "content": "x"}])
    assert result.content == "part1 part2"

    fake_nebius.script.append({"content": "", "refusal": "I cannot help with that."})
    refused = nebius_client.chat(model="m", messages=[{"role": "user", "content": "x"}])
    assert refused.refusal == "I cannot help with that."


def test_tavily_search_parses_results_and_retries(fake_tavily, tavily_client):
    fake_tavily.script.extend(
        [
            {"status": 502, "text": "bad gateway"},
            {
                "status": 200,
                "json": {
                    "results": [
                        {
                            "title": "Recall notice",
                            "url": "https://recalls.example.org/x",
                            "content": "Model TR-220 recalled",
                            "score": 0.9,
                            "published_date": "2026-11-02",
                        }
                    ]
                },
            },
        ]
    )
    results = tavily_client.search(
        "TinyRide TR-220 recall", max_results=3, include_domains=["cpsc.gov"]
    )
    assert len(results) == 1
    assert results[0].title == "Recall notice"
    assert results[0].url == "https://recalls.example.org/x"
    assert results[0].published_date == "2026-11-02"

    assert len(fake_tavily.requests) == 2
    req = fake_tavily.requests[1]
    assert req["path"] == "/search"
    assert req["authorization"] == "Bearer test-tavily-key"
    body = req["body"]
    assert body["query"] == "TinyRide TR-220 recall"
    assert body["include_domains"] == ["cpsc.gov"]
    assert body["max_results"] == 3
    assert body["search_depth"] == "basic"


def test_tavily_failure_raises_provider_error(fake_tavily):
    client = TavilyClient(
        "k", fake_tavily.base_url, max_retries=2, retry_backoff_s=0.0, sleep=lambda _s: None
    )
    fake_tavily.default = {"status": 500, "text": "down"}
    with pytest.raises(ProviderError):
        client.search("anything")
    assert len(fake_tavily.requests) == 2
    client.close()


def test_estimate_cost_uses_published_prices():
    cost = estimate_cost_usd("nvidia/Nemotron-3.5-Super-VL", 1_000_000, 1_000_000)
    assert cost == pytest.approx(1.20, abs=1e-6)
    small = estimate_cost_usd("nvidia/Nemotron-3.5-Super-VL", 2000, 500)
    assert small == pytest.approx(0.0006 + 0.00045, abs=1e-6)
    assert estimate_cost_usd("unknown/model", 10, 10) is None
