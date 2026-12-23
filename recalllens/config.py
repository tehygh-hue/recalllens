"""Runtime settings. Everything is optional; tests inject values directly."""

from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_NEBIUS_BASE_URL = "https://api.tokenfactory.nebius.com/v1"
DEFAULT_TAVILY_BASE_URL = "https://api.tavily.com"
DEFAULT_VISION_MODEL = "nvidia/Nemotron-3.5-Super-VL"
DEFAULT_VERIFY_MODEL = "nvidia/Nemotron-3.5-Super-VL"

VALID_REGIONS = ("auto", "US", "KR", "EU", "GLOBAL")


@dataclass
class Settings:
    nebius_api_key: str | None = None
    nebius_base_url: str = DEFAULT_NEBIUS_BASE_URL
    tavily_api_key: str | None = None
    tavily_base_url: str = DEFAULT_TAVILY_BASE_URL
    vision_model: str = DEFAULT_VISION_MODEL
    verify_model: str = DEFAULT_VERIFY_MODEL

    max_image_bytes: int = 8 * 1024 * 1024
    max_image_side: int = 1280
    max_results_total: int = 10
    results_per_query: int = 4
    max_queries: int = 3

    # nvidia/Nemotron-3.5-Super-VL is a reasoning model: it emits reasoning_content
    # before the JSON answer, so 1500 tokens was exhausted before the answer and
    # forced a repair call (verified on live Token Factory, 2026-12-23). Two live
    # scans needed up to ~3000 reasoning tokens on the verify stage.
    max_extract_tokens: int = 4000
    max_verify_tokens: int = 5000

    timeout_s: float = 60.0
    max_retries: int = 3
    retry_backoff_s: float = 0.5  # base; sleeps 0.5s, 1s, 2s

    data_dir: str = "data"
    store_images: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        def env_int(name: str, default: int) -> int:
            raw = os.environ.get(name, "")
            try:
                return int(raw) if raw.strip() else default
            except ValueError:
                return default

        return cls(
            nebius_api_key=os.environ.get("NEBIUS_API_KEY") or None,
            nebius_base_url=os.environ.get("NEBIUS_BASE_URL", DEFAULT_NEBIUS_BASE_URL).rstrip("/"),
            tavily_api_key=os.environ.get("TAVILY_API_KEY") or None,
            tavily_base_url=os.environ.get("TAVILY_BASE_URL", DEFAULT_TAVILY_BASE_URL).rstrip("/"),
            vision_model=os.environ.get("RECALLLENS_VISION_MODEL", DEFAULT_VISION_MODEL),
            verify_model=os.environ.get("RECALLLENS_VERIFY_MODEL", DEFAULT_VERIFY_MODEL),
            max_image_bytes=env_int("RECALLLENS_MAX_IMAGE_BYTES", 8 * 1024 * 1024),
            max_image_side=env_int("RECALLLENS_MAX_IMAGE_SIDE", 1280),
            max_results_total=env_int("RECALLLENS_MAX_RESULTS", 10),
            data_dir=os.environ.get("RECALLLENS_DATA_DIR", "data"),
            store_images=os.environ.get("RECALLLENS_STORE_IMAGES", "1") not in ("0", "false", "False"),
            timeout_s=float(os.environ.get("RECALLLENS_TIMEOUT_S", "60") or 60),
            max_retries=env_int("RECALLLENS_MAX_RETRIES", 3),
        )
