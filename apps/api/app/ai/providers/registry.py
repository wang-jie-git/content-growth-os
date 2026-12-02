"""Provider factory + model routing policy (blueprint §27.8)."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from app.ai.providers.base import AIProvider
from app.ai.providers.mock import MockProvider
from app.ai.providers.openai_compatible import OpenAICompatibleProvider
from app.core.config import Settings, get_settings


def _build_uncached(
    provider: Literal["openai_compatible", "mock", "demo_adapter"],
    base_url: str,
    api_key: str,
    model: str,
    timeout: float,
    max_tokens: int,
) -> AIProvider:
    if provider == "mock":
        return MockProvider(default_model=model)
    if provider == "demo_adapter":
        from app.ai.providers.demo import DemoProvider

        return DemoProvider(default_model="demo-replay")
    return OpenAICompatibleProvider(
        name="agnes" if "agnes" in base_url else "openai_compatible",
        base_url=base_url,
        api_key=api_key,
        default_model=model,
        timeout=timeout,
        max_tokens=max_tokens,
    )


def build_openai_compatible_provider(
    *,
    base_url: str,
    api_key: str,
    default_model: str,
    fast_model: str,
    timeout: float,
    max_tokens: int,
) -> AIProvider:
    """Build a workspace-owned OpenAI-compatible provider (ADR-0036).

    Unlike deployment config this path is intentionally not cached: workspace secrets
    are encrypted at rest and decrypted per run, and a cached instance would outlive
    credential rotation until ``clear_provider_cache()`` is called.
    """
    if not api_key:
        raise ValueError("workspace provider api_key is empty")
    return _build_uncached(
        "openai_compatible",
        base_url,
        api_key,
        default_model,
        timeout,
        max_tokens,
    )


def get_provider(settings: Settings | None = None, *, provider: str | None = None) -> AIProvider:
    s = settings or get_settings()
    selected = provider or s.llm_provider
    if selected not in ("openai_compatible", "mock", "demo_adapter"):
        raise ValueError(f"unknown provider: {selected}")
    if selected == "demo_adapter" and s.app_env == "prod":
        raise ValueError("LLM_PROVIDER=demo_adapter 不允许在生产环境启用（回放样例会冒充实时生成）")
    if selected == "mock" and s.app_env == "prod":
        raise ValueError("mock provider 不允许在生产环境启用（桩输出会冒充真实生成）")
    return _build(
        selected,
        s.llm_base_url,
        s.llm_api_key,
        s.llm_default_model,
        s.llm_request_timeout_seconds,
        s.llm_max_tokens,
    )


def _build(
    provider: Literal["openai_compatible", "mock", "demo_adapter"],
    base_url: str,
    api_key: str,
    model: str,
    timeout: float,
    max_tokens: int,
) -> AIProvider:
    """Cached factory; ``clear_provider_cache`` is the only invalidation hook."""
    return _build_uncached(provider, base_url, api_key, model, timeout, max_tokens)


_build = lru_cache(_build)


def get_fallback_provider(settings: Settings | None = None) -> AIProvider | None:
    """Deployment-owned secondary endpoint (ADR-0026); never workspace-selectable."""
    s = settings or get_settings()
    if not s.llm_fallback_provider:
        return None
    if s.llm_fallback_provider == "demo_adapter" and s.app_env == "prod":
        raise ValueError("LLM_FALLBACK_PROVIDER=demo_adapter 不允许在生产环境启用（回放样例会冒充实时生成）")
    if s.llm_fallback_provider == "mock" and s.app_env == "prod":
        raise ValueError("LLM_FALLBACK_PROVIDER=mock 不允许在生产环境启用（桩输出会冒充真实生成）")
    if s.llm_fallback_provider == "openai_compatible" and (not s.llm_fallback_base_url or not s.llm_fallback_default_model):
        raise ValueError("备用 Provider 需要 LLM_FALLBACK_BASE_URL 与 LLM_FALLBACK_DEFAULT_MODEL")
    model = s.llm_fallback_default_model or s.llm_default_model
    return _build(
        s.llm_fallback_provider,
        s.llm_fallback_base_url,
        s.llm_fallback_api_key,
        model,
        s.llm_request_timeout_seconds,
        s.llm_max_tokens,
    )


def clear_provider_cache() -> None:
    """Test/ops hook: forget cached provider instances after a config change."""
    if hasattr(_build, "cache_clear"):
        _build.cache_clear()


def resolve_model(tier: str, settings: Settings | None = None) -> str:
    """Tier-based routing. Only documented tiers are accepted."""
    s = settings or get_settings()
    match tier:
        case "fast":
            return s.llm_fast_model
        case "default" | "":
            return s.llm_default_model
        case other:
            raise ValueError(f"unknown model tier: {other}")
