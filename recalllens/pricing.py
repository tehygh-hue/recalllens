"""Published pay-as-you-go prices for the models RecallLens calls.

Source: Nebius Token Factory model page for NVIDIA Nemotron 3.5 Super VL
(checked 2026-12-21): $0.30 / 1M input tokens, $0.90 / 1M output tokens,
$0.06 / 1M cached input tokens. We only estimate; the invoice is the truth.
"""

from __future__ import annotations

PRICES_PER_1M: dict[str, dict[str, float]] = {
    "nvidia/Nemotron-3.5-Super-VL": {
        "input": 0.30,
        "output": 0.90,
        "cached_input": 0.06,
    },
}


def estimate_cost_usd(model: str, prompt_tokens: int, completion_tokens: int) -> float | None:
    """Return estimated USD cost for one call, or None when price is unknown."""
    price = PRICES_PER_1M.get(model)
    if not price:
        return None
    cost = (max(prompt_tokens, 0) / 1_000_000) * price["input"] + (
        max(completion_tokens, 0) / 1_000_000
    ) * price["output"]
    return round(cost, 6)
