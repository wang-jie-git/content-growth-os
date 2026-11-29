"""Web research providers.

V1 implementation: **wigolo** — a local-first MCP/CLI web-intelligence tool invoked as
a subprocess. Quality guardrails are part of this module, not an afterthought: the
provider is measurably weak on Chinese queries (similar-looking terms pull in unrelated
pages), so the adapter

1. filters results by relevance before anything reaches an agent,
2. records a source ledger (url, title, date, score) for every accepted item,
3. reports ``mode=unreliable`` instead of pretending a weak hit is evidence.

Agents must use ``mode`` to decide what they may claim. Nothing here ever invents text.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass, field
from typing import Any

from app.core.config import get_settings

log = logging.getLogger("cgos.research")

# Below this, a hit is noise for our purposes (observed: unrelated consumer pages).
MIN_RELEVANCE = 0.55
MAX_RESULTS = 6


class ResearchUnavailable(Exception):
    """Provider missing, misconfigured or failing — callers must degrade honestly."""


@dataclass
class SourceRef:
    title: str
    url: str
    published_at: str | None = None
    snippet: str | None = None
    relevance: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ResearchResult:
    query: str
    mode: str  # grounded | weak | none
    sources: list[SourceRef] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    latency_ms: int = 0
    provider: str = "wigolo"

    @property
    def usable(self) -> bool:
        return self.mode == "grounded" and bool(self.sources)

    def to_dict(self) -> dict[str, Any]:
        return {
            "query": self.query,
            "mode": self.mode,
            "provider": self.provider,
            "sources": [s.to_dict() for s in self.sources],
            "notes": self.notes,
            "latency_ms": self.latency_ms,
        }


def relevance_of(title: str, snippet: str, query: str) -> float:
    """Cheap, deterministic term-overlap score in [0, 1].

    Chinese segmentation is not available here, so we compare character bigrams plus
    latin words. This is deliberately conservative: unrelated pages score near 0.
    """
    q = (query or "").strip().lower()
    if not q:
        return 0.0
    text = f"{title or ''} {snippet or ''}".lower()

    terms: set[str] = set()
    for token in q.split():
        token = token.strip()
        if not token:
            continue
        if token.isascii():
            if len(token) >= 2:
                terms.add(token)
        else:
            if len(token) >= 2:
                terms.update(token[i : i + 2] for i in range(len(token) - 1))
            else:
                terms.add(token)
    if not terms:
        return 0.0
    hit = sum(1 for t in terms if t in text)
    return round(hit / len(terms), 4)


def _find_wigolo() -> str:
    s = get_settings()
    if s.search_command:
        return s.search_command
    found = shutil.which("wigolo")
    if found:
        return found
    fallback = os.path.expanduser("~/.npm-global/bin/wigolo")
    if os.path.exists(fallback):
        return fallback
    raise ResearchUnavailable("未找到 wigolo 可执行文件")


def _decode_stream(raw: str) -> dict[str, Any] | None:
    """wigolo mixes log lines with one result object; take the last envelope."""
    decoder = json.JSONDecoder()
    found: dict[str, Any] | None = None
    i = 0
    while i < len(raw):
        j = raw.find("{", i)
        if j < 0:
            break
        try:
            obj, end = decoder.raw_decode(raw, j)
            i = end
        except json.JSONDecodeError:
            i = j + 1
            continue
        if isinstance(obj, dict) and ("results" in obj or "items" in obj):
            found = obj
    return found


def search(query: str, *, limit: int = MAX_RESULTS, timeout: float | None = None) -> ResearchResult:
    """Run one web search and return a *guarded* result. Never raises for quality reasons."""
    s = get_settings()
    if s.search_provider != "wigolo":
        raise ResearchUnavailable(f"检索 provider 未启用（SEARCH_PROVIDER={s.search_provider}）")
    cooldown = s.search_breaker_cooldown_seconds
    blocked = _circuit.blocked(cooldown)
    if blocked:
        raise ResearchUnavailable(blocked)
    cache_key = f"{query}|{limit}|{s.wigolo_search_backend}"
    cached = _cache_get(cache_key, s.search_cache_ttl_seconds)
    if cached is not None:
        return cached
    timeout = timeout or s.search_timeout_seconds
    binary = _find_wigolo()
    started = time.perf_counter()
    cmd = [binary, "search", query, "--json"]
    env = {**os.environ, "WIGOLO_LOG_LEVEL": "error"}
    if s.wigolo_search_backend:
        env["WIGOLO_SEARCH"] = s.wigolo_search_backend
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        _circuit.record(False, cooldown)
        raise ResearchUnavailable(f"wigolo 检索超时（{timeout:.0f}s）") from exc
    except OSError as exc:
        _circuit.record(False, cooldown)
        raise ResearchUnavailable(f"无法启动 wigolo：{exc}") from exc

    latency_ms = int((time.perf_counter() - started) * 1000)
    payload = _decode_stream(proc.stdout or "")
    if payload is None:
        _circuit.record(False, cooldown)
        raise ResearchUnavailable(
            f"wigolo 未返回可解析结果（exit={proc.returncode}）：{(proc.stderr or proc.stdout or '')[-200:]}"
        )

    raw_items = payload.get("results") or payload.get("items") or []
    log.info("research query=%r raw=%d", query, len(raw_items))
    accepted: list[SourceRef] = []
    rejected = 0
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or item.get("link") or "").strip()
        snippet = str(item.get("snippet") or item.get("excerpt") or "").strip() or None
        if not url or not title:
            rejected += 1
            continue
        score = relevance_of(title, snippet or "", query)
        log.info("  candidate score=%.2f title=%r", score, title[:40])
        if score < MIN_RELEVANCE:
            rejected += 1
            continue
        accepted.append(
            SourceRef(
                title=title,
                url=url,
                published_at=item.get("published_date") or None,
                snippet=snippet[:400] if snippet else None,
                relevance=score,
            )
        )
    accepted.sort(key=lambda s: s.relevance or 0, reverse=True)
    accepted = accepted[:limit]

    notes: list[str] = []
    if rejected:
        notes.append(f"过滤掉 {rejected} 条低相关结果（阈值 {MIN_RELEVANCE}）")
    if not accepted:
        mode = "none"
        notes.append("未找到与该查询相关的可靠来源；不得把本次检索当作证据")
    elif len(accepted) < 2 or (accepted[0].relevance or 0) < 0.75:
        mode = "weak"
        notes.append("仅找到少量勉强相关的来源，结论需标注为“初步观察”")
    else:
        mode = "grounded"

    warn = payload.get("engine_warnings")
    if warn:
        notes.append(f"引擎告警：{str(warn)[:200]}")

    result = ResearchResult(
        query=query,
        mode=mode,
        sources=accepted,
        notes=notes,
        latency_ms=latency_ms,
        provider="wigolo",
    )
    # A "none" result is a real answer (we looked and found nothing usable) -> not a failure
    # for the breaker, but we do cache it so a plan does not pay for it twice.
    _circuit.record(True, cooldown)
    _cache_put(cache_key, result)
    return result


def availability() -> tuple[bool, str | None]:
    """(usable, reason). Used by the tool registry so steps skip with a real reason."""
    s = get_settings()
    if s.search_provider != "wigolo":
        return False, f"检索 provider 未启用（SEARCH_PROVIDER={s.search_provider}）"
    blocked = _circuit.blocked(s.search_breaker_cooldown_seconds)
    if blocked:
        return False, blocked
    try:
        _find_wigolo()
    except ResearchUnavailable as exc:
        return False, str(exc)
    return True, None


# --------------------------------------------------------------------- budget
class _Circuit:
    """Simple breaker: after N consecutive failures the provider is 'open' for a while.

    Research is a nice-to-have; a flaky engine must never hold a plan hostage.
    """

    def __init__(self) -> None:
        self.failures = 0
        self.opened_at: float | None = None

    def record(self, ok: bool, cooldown: int) -> None:
        if ok:
            self.failures = 0
            self.opened_at = None
            return
        self.failures += 1
        if self.failures >= 2 and self.opened_at is None:
            self.opened_at = time.time()
        _ = cooldown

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


def _cache_get(key: str, ttl: int) -> ResearchResult | None:
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    return None


def _cache_put(key: str, value: ResearchResult) -> None:
    if len(_cache) > 200:
        _cache.clear()
    _cache[key] = (time.time(), value)
