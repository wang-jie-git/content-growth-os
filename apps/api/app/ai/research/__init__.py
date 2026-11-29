"""Research facade: one entry point, provider-neutral guardrails.

Providers differ in how they score relevance (Tavily supplies its own reranker score;
wigolo gives none, so we estimate overlap). Everything else — availability, the
circuit breaker, caching, the honest ``mode`` — is shared so callers and agents never
branch on provider.
"""

from __future__ import annotations

import time

from app.ai.research.wigolo import (
    MIN_RELEVANCE,
    ResearchResult,
    ResearchUnavailable,
    SourceRef,
)
from app.core.config import get_settings

__all__ = [
    "MIN_RELEVANCE",
    "ResearchResult",
    "ResearchUnavailable",
    "SourceRef",
    "availability",
    "search",
]


class _Circuit:
    def __init__(self) -> None:
        self.failures = 0
        self.opened_at: float | None = None

    def record(self, ok: bool) -> None:
        if ok:
            self.failures = 0
            self.opened_at = None
            return
        self.failures += 1
        if self.failures >= 2 and self.opened_at is None:
            self.opened_at = time.time()

    def blocked(self, cooldown: int) -> str | None:
        if self.opened_at is None:
            return None
        if time.time() - self.opened_at < cooldown:
            return f"检索服务近期多次失败，已暂停 {cooldown}s（断路器打开）"
        self.opened_at = None
        self.failures = 0
        return None


_circuit = _Circuit()
_cache: dict[str, tuple[float, ResearchResult]] = {}


def _active_provider() -> str:
    return get_settings().search_provider


def search(query: str, *, limit: int = 6) -> ResearchResult:
    s = get_settings()
    provider = s.search_provider
    if provider == "none":
        raise ResearchUnavailable("检索 provider 未启用（SEARCH_PROVIDER=none）")

    blocked = _circuit.blocked(s.search_breaker_cooldown_seconds)
    if blocked:
        raise ResearchUnavailable(blocked)

    key = f"{provider}|{query}|{limit}"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < s.search_cache_ttl_seconds:
        return hit[1]

    try:
        if provider == "tavily":
            from app.ai.research import tavily

            result = tavily.search(query, api_key=s.tavily_api_key, limit=limit)
        elif provider == "wigolo":
            from app.ai.research import wigolo

            result = wigolo.search(query, limit=limit)
        else:  # pragma: no cover - Literal guards this
            raise ResearchUnavailable(f"未知检索 provider：{provider}")
    except Exception:
        _circuit.record(False)
        raise

    _circuit.record(True)
    if len(_cache) > 200:
        _cache.clear()
    _cache[key] = (time.time(), result)
    return result


def availability() -> tuple[bool, str | None]:
    s = get_settings()
    provider = s.search_provider
    if provider == "none":
        return False, "检索 provider 未启用（SEARCH_PROVIDER=none）"
    if provider == "tavily":
        if not s.tavily_api_key:
            return False, "未配置 TAVILY_API_KEY"
        blocked = _circuit.blocked(s.search_breaker_cooldown_seconds)
        return (False, blocked) if blocked else (True, None)
    if provider == "wigolo":
        from app.ai.research import wigolo

        return wigolo.availability()
    return False, f"未知检索 provider：{provider}"


def reset_state() -> None:
    """Test hook: clear cache and breaker."""
    _cache.clear()
    _circuit.failures = 0
    _circuit.opened_at = None
