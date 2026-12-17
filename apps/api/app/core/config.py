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
    app_version: str = "1.0.0-rc14"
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
    password_reset_ttl_minutes: int = 30
    password_reset_base_url: str = "http://127.0.0.1:3081/reset-password"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = "远山如 <no-reply@example.com>"
    smtp_use_tls: bool = True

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
    # ADR-0026: optional second OpenAI-compatible endpoint. Empty = an outage is final.
    # It is deployment-owned, never workspace-editable, and tests only use mock.
    llm_fallback_provider: Literal["", "openai_compatible", "mock", "demo_adapter"] = ""
    llm_fallback_base_url: str = ""
    llm_fallback_api_key: str = ""
    llm_fallback_default_model: str = ""
    # Optional price table for usage *reporting*, never billing. JSON shape:
    # {"model-name": {"input_per_million": 1.2, "output_per_million": 3.4}}
    # Missing models are reported as "price unavailable", not cost 0.
    llm_pricing_json: str = ""

    # --- workspace-owned provider connection (ADR-0036) ---
    # Secret used only to encrypt API keys stored for workspace provider connections.
    # It is deployment-owned and must be set before a workspace can save or use one.
    workspace_provider_secret_key: str = ""
    # Comma-separated allowlist of hostnames a workspace-owned provider may call.
    # Production fails closed when this is empty to prevent arbitrary SSRF endpoints.
    workspace_provider_allowed_hosts: str = ""

    # --- semantic knowledge retrieval (ADR-0032) ---
    # disabled = lexical only (default). hash is deterministic and must never be sold
    # as semantic quality in production. openai_compatible uses a deployment-owned endpoint.
    embedding_backend: Literal["disabled", "hash", "openai_compatible"] = "disabled"
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    embedding_model: str = ""
    embedding_dimensions: int = 128
    embedding_timeout_seconds: float = 30.0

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
    # Redline 7: one deployment-level switch stops every outward action at once. It is
    # env-only on purpose so it still works when the data layer is the broken part.
    connectors_kill_switch: bool = False
    connector_breaker_cooldown_seconds: int = 300

    # --- storage: local disk or an S3-compatible bucket (AWS S3 / MinIO / R2) ---
    # S3 startup validation is fail-closed: a bad bucket or credential must not fall back
    # to local disk. No default credentials are read from the process environment.
    storage_backend: Literal["local", "s3"] = "local"
    storage_root: str = "./var/storage"
    max_upload_mb: int = 50
    s3_bucket: str = ""
    s3_region: str = "us-east-1"
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_addressing_style: Literal["auto", "virtual", "path"] = "auto"

    # --- limits ---
    max_retries_per_task: int = 2
    # Enforced by the API through a shared Redis fixed window (ADR-0023).
    # 0 disables a limit explicitly; Redis errors fail closed with 503.
    rate_limit_auth_per_minute: int = 20
    rate_limit_ai_per_minute: int = 30


@lru_cache
def get_settings() -> Settings:
    return Settings()
