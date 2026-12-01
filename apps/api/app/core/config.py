"""Application settings. All secrets come from environment; nothing is baked in."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # --- app ---
    app_name: str = "远山如 · 内容运营中心"
    app_env: Literal["dev", "test", "prod"] = "dev"
    debug: bool = False
    api_prefix: str = "/api/v1"
    # Comma-separated in env: CORS_ORIGINS=http://a,http://b
    cors_origins: str = "http://localhost:3081,http://127.0.0.1:3081"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    # --- database ---
    database_url: str = "postgresql+psycopg://cgos:cgos_dev_pw@127.0.0.1:15532/cgos"

    # --- auth ---
    jwt_secret: str = "change-me-in-env"
    jwt_algorithm: str = "HS256"
    access_token_ttl_minutes: int = 60
    refresh_token_ttl_days: int = 14

    # --- task execution ---
    task_execution: Literal["inline", "celery"] = "inline"
    redis_url: str = "redis://127.0.0.1:16379/0"

    # --- AI provider (OpenAI-compatible adapter) ---
    # openai_compatible = real model; demo_adapter = replay stored outputs; mock = tests only
    llm_provider: Literal["openai_compatible", "mock", "demo_adapter"] = "openai_compatible"
    llm_base_url: str = "https://api.agnes-ai.cn/v1"
    llm_api_key: str = ""
    llm_default_model: str = "agnes-3.0-flash"
    llm_fast_model: str = "agnes-3.0-flash"
    llm_request_timeout_seconds: float = 120.0
    llm_max_retries: int = 2
    llm_max_tokens: int = 4096
    # Optional price table for usage *reporting*, never billing. JSON shape:
    # {"model-name": {"input_per_million": 1.2, "output_per_million": 3.4}}
    # Missing models are reported as "price unavailable", not cost 0.
    llm_pricing_json: str = ""

    # --- external research. wigolo is a local CLI/MCP; quality is limited (see research/wigolo.py). ---
    search_provider: Literal["none", "wigolo", "tavily"] = "none"
    tavily_api_key: str = ""
    search_command: str = ""
    wigolo_search_backend: str = "searxng"
    # Measured: a single query can take 60–100s when the engine degrades. A timeout alone
    # would stall a whole plan step, so results are cached and a budget breaker trips.
    search_timeout_seconds: float = 70.0
    search_cache_ttl_seconds: int = 3600
    search_breaker_cooldown_seconds: int = 300

    # --- storage (local disk only in V1; S3 is not implemented yet) ---
    # Keep declaring future backends here, but refuse to start with one that would be
    # silently served by the local-disk implementation.
    storage_backend: Literal["local", "s3"] = "local"
    storage_root: str = "./var/storage"
    max_upload_mb: int = 50

    # --- limits ---
    max_retries_per_task: int = 2
    # Declared for the planned gateway/deployment layer; the API does not enforce request
    # rate limits itself yet. Do not present these as active protection in the UI.
    rate_limit_auth_per_minute: int = 20
    rate_limit_ai_per_minute: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
