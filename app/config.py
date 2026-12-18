"""Settings loaded from SERVELM_* environment variables (or a local .env file)."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SERVELM_", env_file=".env", extra="ignore")

    # Where llama-server listens.
    upstream_url: str = "http://127.0.0.1:8080"

    # Comma-separated API keys. Empty means every request is rejected with 401.
    api_keys: str = ""

    # Per-key token bucket.
    rate_limit_rps: float = 20.0
    rate_limit_burst: int = 40

    # Admission control. Keep max_inflight <= llama-server --parallel.
    max_inflight: int = 4
    max_queue: int = 32
    request_timeout_s: float = 120.0

    # Exact-match cache (temperature 0, non-streaming only).
    cache_enabled: bool = True
    cache_max_entries: int = 1024
    cache_ttl_s: float = 600.0

    @property
    def key_set(self) -> set[str]:
        return {k.strip() for k in self.api_keys.split(",") if k.strip()}
