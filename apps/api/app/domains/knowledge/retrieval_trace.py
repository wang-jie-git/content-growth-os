"""Bounded citation summary for knowledge injected into an Agent prompt (ADR-0029).

The model receives only this bounded view, never the complete context array. The task
detail UI uses the same function to show which knowledge influenced a run. This is
lineage, not causal attribution: it proves the item was available to the model, but it
does not prove the model followed it.
"""

from __future__ import annotations

from typing import Any

MAX_CITED_ITEMS = 8
MAX_QUERY_CHARS = 40
# ``active_knowledge`` itself caps its row query. This wider bound is used only to
# count omissions; the citation view and prompt still carry at most MAX_CITED_ITEMS.
ACTIVE_SCAN_LIMIT = 100


def _query(ranking_query: str | None) -> str | None:
    value = (ranking_query or "").strip()
    if not value:
        return None
    return value[:MAX_QUERY_CHARS]


def cite(
    items: list[dict[str, Any]],
    ranking_query: str | None = None,
    limit: int = MAX_CITED_ITEMS,
    *,
    truncated: bool = False,
) -> dict[str, Any]:
    """Describe the bounded retrieval result and the citations actually sent.

    ``items`` is the documented evaluation window (``ACTIVE_SCAN_LIMIT``). Only the
    first ``limit`` are cited. When the caller knows its query cap was reached but could
    not observe the remainder, it sets ``truncated``; the summary then reports
    ``not_included=None`` rather than falsely claiming everything was accounted for.
    """
    bounded_limit = max(1, min(int(limit), MAX_CITED_ITEMS))
    if isinstance(items, dict):
        # A retried task may carry the old ``knowledge`` array from its input. It is
        # operator-supplied data, not retrieval evidence; never cite it as DB memory.
        items = []
    cited = [
        {
            "id": str(item["id"]),
            "title": str(item.get("title") or ""),
            "scope_type": str(item.get("scope_type") or ""),
            "category": str(item.get("category") or ""),
            "confidence": str(item.get("confidence") or ""),
            "source_type": str(item.get("source_type") or ""),
            "approved_at": item.get("approved_at"),
            "expires_at": item.get("expires_at"),
        }
        for item in items[:bounded_limit]
    ]
    retrieval = "lexical"
    if items:
        mode = str(items[0].get("_retrieval_mode", ""))
        if mode.startswith("hybrid"):
            retrieval = "hybrid"
        elif mode.endswith("semantic_unavailable"):
            retrieval = "lexical_semantic_unavailable"
    return {
        "items": cited,
        "total_available": len(items),
        "not_included": None if truncated else max(0, len(items) - len(cited)),
        "truncated": truncated,
        "ranking_query": _query(ranking_query),
        "mode": (
            "literal_title_hits"
            if retrieval == "lexical"
            else "semantic_unavailable"
            if retrieval.endswith("unavailable")
            else "keyword_plus_semantic"
        ),
        "retrieval": retrieval,
    }


def note(summary: dict[str, Any]) -> str:
    shown = len(summary.get("items") or [])
    omitted = summary.get("not_included")
    tail = "检索窗口已达到上限，未带入数量未知" if summary.get("truncated") else f"未带入 {omitted or 0} 条"
    prefix = "字面检索·标题命中排序；" if summary.get("retrieval") == "lexical" else ""
    return f"{prefix}带入 {shown} 条，{tail}"
