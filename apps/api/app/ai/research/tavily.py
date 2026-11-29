"""Tavily search adapter.

Tavily returns a per-result relevance score (0–1) from its own reranker, so we use it
instead of estimating overlap: the threshold here is a *provider* score, which is far
more meaningful for Chinese queries than character bigrams (see ADR-0003).
"""

from __future__ import annotations

import logging
import time

import httpx

log = logging.getLogger("cgos.research.tavily")

API_URL = "https://api.tavily.com/search"
# Provider scores run lower than cosine similarity; 0.3 kept real 知乎/Vogue/界面 hits
# while dropping generic lookalikes (measured 2026-11-29).
MIN_PROVIDER_SCORE = 0.35


class TavilyUnavailable(Exception):
    """Missing key, rate limit, network error — callers degrade, never invent."""


def search(query: str, *, api_key: str, limit: int = 6, timeout: float = 25.0, depth: str = "basic"):
    """Return a guarded ResearchResult. Imported lazily to avoid a circular import."""
    from app.ai.research.wigolo import ResearchResult, SourceRef

    if not api_key:
        raise TavilyUnavailable("未配置 TAVILY_API_KEY")
    started = time.perf_counter()
    try:
        resp = httpx.post(
            API_URL,
            json={
                "api_key": api_key,
                "query": query,
                "max_results": max(limit * 2, 8),
                "search_depth": depth,
                "include_answer": False,
                "include_raw_content": False,
            },
            timeout=timeout,
        )
    except httpx.TimeoutException as exc:
        raise TavilyUnavailable(f"Tavily 请求超时（{timeout:.0f}s）") from exc
    except httpx.HTTPError as exc:
        raise TavilyUnavailable(f"Tavily 网络错误：{exc}") from exc

    latency_ms = int((time.perf_counter() - started) * 1000)
    if resp.status_code == 401:
        raise TavilyUnavailable("Tavily API Key 无效或已停用")
    if resp.status_code == 429:
        raise TavilyUnavailable("Tavily 限流（账户额度可能已用完）")
    if resp.status_code >= 400:
        raise TavilyUnavailable(f"Tavily 返回 {resp.status_code}：{resp.text[:200]}")

    data = resp.json()
    accepted: list[SourceRef] = []
    rejected = 0
    for item in data.get("results") or []:
        title = str(item.get("title") or "").strip()
        url = str(item.get("url") or "").strip()
        if not title or not url:
            rejected += 1
            continue
        provider_score = float(item.get("score") or 0.0)
        if provider_score < MIN_PROVIDER_SCORE:
            rejected += 1
            continue
        accepted.append(
            SourceRef(
                title=title,
                url=url,
                published_at=item.get("published_date") or None,
                snippet=(str(item.get("content") or "")[:400] or None),
                relevance=provider_score,
            )
        )
    accepted.sort(key=lambda s: s.relevance or 0, reverse=True)
    accepted = accepted[:limit]

    notes: list[str] = []
    if rejected:
        notes.append(f"过滤掉 {rejected} 条低相关结果（Tavily 分数阈值 {MIN_PROVIDER_SCORE}）")
    if not accepted:
        mode = "none"
        notes.append("未找到与该查询相关的可靠来源；不得把本次检索当作证据")
    elif len(accepted) < 2 or (accepted[0].relevance or 0) < 0.5:
        mode = "weak"
        notes.append("仅找到少量勉强相关的来源，结论需标注为“初步观察”")
    else:
        mode = "grounded"

    return ResearchResult(
        query=query,
        mode=mode,
        sources=accepted,
        notes=notes,
        latency_ms=latency_ms,
        provider="tavily",
    )
