"""Deterministic reference and conflict inspection for knowledge (ADR-0017).

This is evidence, not a verdict: nothing here changes an item, approves knowledge,
removes it from context, or infers a replacement from creation order. Keep the rules
closed and explainable so a human can dismiss a false positive without guessing.
"""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.knowledge.models import KnowledgeItem
from app.domains.knowledge.service import _active_filters, get_item

# "降低 20%" / "提高百分之十五" / "下降 3 个百分点" — only explicit direction + number.
_DIRECTION = r"(提高|提升|增加|增长|上升|降低|减少|下降|缩短|延长)"
_NUMBER = r"(?P<number>\d+(?:\.\d+)?)\s*(?P<unit>%|％|个百分点|倍)"
_ASSERTION_RE = re.compile(
    rf"(?:(?:{_DIRECTION})(?P<after>[\u4e00-\u9fffA-Za-z0-9_]{{2,16}}?)\s*|(?P<before>[\u4e00-\u9fffA-Za-z0-9_]{{2,16}}?)\s*(?:{_DIRECTION})\s*)"
    rf"(?:约|近|达)?\s*{_NUMBER}"
)
_UP = {"提高", "提升", "增加", "增长", "上升", "延长"}
_UNIT_NORMAL = {"％": "%", "百分点": "pp", "倍": "x"}
_SUBJECT_LEADING_STOP = ("建议把", "建议", "可以", "应该", "应当", "把", "让", "将", "对", "但", "而", "且", "会", "能", "可")
_SUPERSEDES_RE = re.compile(
    r"(?:取代|替代|更新|supersedes?)\s*[:：]?\s*([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})",
    re.IGNORECASE,
)
_KNOWN_SOURCES = ("insight", "review", "content")


@dataclass
class _Reference:
    status: str
    title: str | None = None
    detail: str | None = None


@dataclass
class Inspection:
    item: KnowledgeItem
    provenance: list[dict[str, Any]] = field(default_factory=list)
    replacement: dict[str, Any] | None = None
    conflicts: list[dict[str, Any]] = field(default_factory=list)


def _parse_uuid(raw_id: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(raw_id))
    except (ValueError, AttributeError, TypeError):
        return None


def _load(db: Session, model: type, workspace_id: uuid.UUID, raw_id: str) -> Any | None:
    id_ = _parse_uuid(raw_id)
    if id_ is None:
        return None
    return db.scalar(select(model).where(model.id == id_, model.workspace_id == workspace_id))


def _exists_elsewhere(db: Session, model: type, raw_id: str) -> bool:
    """Only used to distinguish cross-workspace from missing; never return its data."""
    id_ = _parse_uuid(raw_id)
    if id_ is None:
        return False
    return db.scalar(select(model.id).where(model.id == id_)) is not None


def _resolve_reference(db: Session, workspace_id: uuid.UUID, source_type: str, raw_id: str) -> _Reference:
    from app.domains.content.models import Content
    from app.domains.insights.models import Insight, Review

    models: dict[str, type] = {"insight": Insight, "review": Review, "content": Content}
    model = models.get(source_type)
    if model is None:
        return _Reference("wrong_type", detail=f"未知的出处类型：{source_type}")
    if _parse_uuid(raw_id) is None:
        return _Reference("wrong_type", detail="出处 ID 不是合法 UUID，无法解析")
    row = _load(db, model, workspace_id, raw_id)
    if row is None:
        if _exists_elsewhere(db, model, raw_id):
            # Deliberately no title/fields from the other workspace.
            return _Reference("cross_workspace", detail="该 ID 属于其它工作区，不作跨工作区解析")
        return _Reference("missing", detail="在当前工作区找不到对应记录")
    if source_type == "insight":
        status_value = getattr(row, "status", None)
        if status_value not in ("accepted", "applied"):
            return _Reference("stale", title=row.title, detail=f"洞察当前状态为 {status_value}，已不再支撑结论")
    if source_type == "content":
        archived_at = getattr(row, "archived_at", None)
        if archived_at is not None:
            return _Reference("archived", title=row.title, detail="来源内容已归档")
    return _Reference("resolved", title=getattr(row, "title", None))


def _provenance(db: Session, item: KnowledgeItem) -> list[dict[str, Any]]:
    if item.source_type == "manual":
        return [
            {
                "id": None,
                "status": "manual",
                "title": None,
                "detail": "人工录入，无外部出处",
            }
        ]
    if item.source_type not in _KNOWN_SOURCES:
        return [{"id": None, "status": "wrong_type", "title": None, "detail": f"未知的出处类型：{item.source_type}"}]
    rows = []
    for raw_id in item.source_ids or []:
        ref = _resolve_reference(db, item.workspace_id, item.source_type, str(raw_id))
        rows.append({"id": str(raw_id), "status": ref.status, "title": ref.title, "detail": ref.detail})
    return rows


def _is_active(item: KnowledgeItem, now: datetime) -> bool:
    return item.status == "approved" and (item.expires_at is None or item.expires_at > now)


def _replacement(db: Session, item: KnowledgeItem, now: datetime) -> dict[str, Any] | None:
    if item.status == "approved" and (item.expires_at is None or item.expires_at > now):
        return None
    candidates = list(
        db.scalars(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == item.workspace_id,
                KnowledgeItem.scope_type == item.scope_type,
                KnowledgeItem.scope_id == item.scope_id,
                KnowledgeItem.category == item.category,
                *_active_filters(),
            )
        )
    )
    for candidate in candidates:
        if candidate.id == item.id:
            continue
        for match in _SUPERSEDES_RE.finditer(candidate.body or ""):
            if match.group(1).lower() == str(item.id).lower():
                return {
                    "id": str(candidate.id),
                    "title": candidate.title,
                    "detail": "该知识在正文中显式声明取代本条；仅作证据，未自动批准或归档",
                }
    return None


def _assertions(text: str) -> list[tuple[str, str, float, str]]:
    found: list[tuple[str, str, float, str]] = []
    for match in _ASSERTION_RE.finditer(text or ""):
        span = text[match.start() : match.end()]
        direction = next((d for d in re.findall(_DIRECTION, span)), None)
        if direction is None:
            continue
        subject = (match.group("after") or match.group("before") or "").strip()
        for stop in _SUBJECT_LEADING_STOP:
            if subject.startswith(stop):
                subject = subject.removeprefix(stop)
                break
        raw_number, raw_unit = match.group("number"), match.group("unit")
        unit = _UNIT_NORMAL.get(raw_unit, raw_unit)
        found.append((subject, direction, float(raw_number), unit))
    return found


def _conflicts(db: Session, item: KnowledgeItem, now: datetime) -> list[dict[str, Any]]:
    if not _is_active(item, now):
        return []
    siblings = list(
        db.scalars(
            select(KnowledgeItem).where(
                KnowledgeItem.workspace_id == item.workspace_id,
                KnowledgeItem.id != item.id,
                KnowledgeItem.scope_type == item.scope_type,
                KnowledgeItem.scope_id == item.scope_id,
                KnowledgeItem.category == item.category,
                *_active_filters(),
            )
        )
    )
    mine = _assertions(item.body)
    conflicts: list[dict[str, Any]] = []
    for other in siblings:
        for subject, direction, number, unit in mine:
            for their_subject, their_direction, their_number, their_unit in _assertions(other.body or ""):
                same_metric = subject == their_subject or subject in their_subject or their_subject in subject
                same_direction = (direction in _UP) == (their_direction in _UP)
                if same_metric and unit == their_unit and not same_direction and number != their_number:
                    conflicts.append(
                        {
                            "rule": "opposing_direction",
                            "severity": "warning",
                            "other_id": str(other.id),
                            "other_title": other.title,
                            "mine": f"{subject} {direction} {number:g}{unit}",
                            "other": f"{their_subject} {their_direction} {their_number:g}{their_unit}",
                            "detail": (
                                "同作用域同分类的生效知识对同一指标给出相反方向；"
                                "可能因适用条件不同而并非真矛盾，请人工判断。"
                            ),
                        }
                    )
    return conflicts


def inspect_item(db: Session, workspace_id: uuid.UUID, item_id: uuid.UUID) -> Inspection:
    item = get_item(db, workspace_id, item_id)
    now = datetime.now(UTC)
    return Inspection(
        item=item,
        provenance=_provenance(db, item),
        replacement=_replacement(db, item, now),
        conflicts=_conflicts(db, item, now),
    )


def to_dict(result: Inspection) -> dict[str, Any]:
    item = result.item
    resolvable = [r for r in result.provenance if r["status"] in ("resolved", "manual")]
    return {
        "knowledge_id": str(item.id),
        "context_eligible": _is_active(item, datetime.now(UTC)),
        "provenance": result.provenance,
        "provenance_summary": {
            "total": len(result.provenance),
            "resolved": len(resolvable),
            "broken": sum(1 for r in result.provenance if r["status"] in ("missing", "wrong_type", "cross_workspace")),
            "stale": sum(1 for r in result.provenance if r["status"] == "stale"),
            "missing_source": item.source_type != "manual" and not (item.source_ids or []),
        },
        "replacement": result.replacement,
        "conflicts": result.conflicts,
        "checked_at": datetime.now(UTC),
    }
