"""Redline 12: an external change invalidates what was built on the old fact.

Two responsibilities, deliberately separate:

1. record the change (``record_change`` / ``cascade_brand_profile_change``);
2. answer "is this object currently blocked?" (``open_marks_for`` / ``assert_not_stale``)
   and let a human clear a mark by stating their basis (``clear_mark``).

Nothing here guesses. When an object's provenance version is unknown it is still
surfaced, but the reason says so plainly instead of pretending to know the version.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.domains import audit
from app.domains.content.models import Content
from app.domains.projects.models import ContentProject, ProjectStrategy
from app.domains.staleness.models import ExternalChangeEvent, StaleMark


class StaleObjectError(Exception):
    """Raised when a guarded action is attempted on an object needing re-check."""

    def __init__(self, marks: list[StaleMark]) -> None:
        self.marks = marks
        super().__init__(f"对象需重新核对（{len(marks)} 个未清除的失效标记）")

def record_change(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    change_type: str,
    entity_type: str,
    entity_id: uuid.UUID | None,
    summary: str,
    payload: dict[str, Any] | None = None,
    actor_user_id: uuid.UUID | None = None,
) -> ExternalChangeEvent:
    """Record that an external fact changed. Caller owns the transaction."""
    event = ExternalChangeEvent(
        workspace_id=workspace_id,
        change_type=change_type,
        entity_type=entity_type,
        entity_id=entity_id,
        summary=summary,
        payload=payload or {},
        actor_user_id=actor_user_id,
        occurred_at=datetime.now(UTC),
    )
    db.add(event)
    db.flush()
    return event

def _mark(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    event_id: uuid.UUID,
    object_type: str,
    object_ids: list[uuid.UUID],
    reason: str,
) -> list[StaleMark]:
    """Attach marks, skipping anything already under an open mark.

    An object that is already blocked does not become more blocked. Skipping it keeps
    one mark (and one origin event) per object instead of piling up a new mark every
    time the same fact changes again before anyone re-checks.
    """
    if not object_ids:
        return []
    already_open = set(
        db.execute(
            select(StaleMark.object_id).where(
                StaleMark.workspace_id == workspace_id,
                StaleMark.object_type == object_type,
                StaleMark.object_id.in_(object_ids),
                StaleMark.status == "needs_recheck",
            )
        ).scalars()
    )
    existing_for_event = set(
        db.execute(
            select(StaleMark.object_id).where(
                StaleMark.event_id == event_id,
                StaleMark.object_type == object_type,
                StaleMark.object_id.in_(object_ids),
            )
        ).scalars()
    )
    created: list[StaleMark] = []
    for object_id in object_ids:
        if object_id in already_open or object_id in existing_for_event:
            continue
        mark = StaleMark(
            workspace_id=workspace_id,
            event_id=event_id,
            object_type=object_type,
            object_id=object_id,
            reason=reason,
            status="needs_recheck",
            detected_at=datetime.now(UTC),
        )
        db.add(mark)
        created.append(mark)
    if created:
        db.flush()
    return created

def cascade_brand_profile_change(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    brand_id: uuid.UUID,
    new_version: int,
    previous_version: int | None,
    user_id: uuid.UUID,
) -> tuple[ExternalChangeEvent, list[StaleMark]]:
    """Brand DNA changed: flag every strategy and content built on an older version.

    Objects whose provenance version was never recorded are flagged too, with a reason
    that says the version is unknown. Silently skipping them would let stale work
    through, which is the exact failure redline 12 exists to prevent.
    """
    summary = (
        f"品牌 DNA 升级 v{previous_version} → v{new_version}"
        if previous_version is not None
        else f"品牌 DNA 首次批准为 v{new_version}"
    )
    event = record_change(
        db,
        workspace_id=workspace_id,
        change_type="brand_profile_approved",
        entity_type="brand",
        entity_id=brand_id,
        summary=summary,
        payload={"brand_id": str(brand_id), "from_version": previous_version, "to_version": new_version},
        actor_user_id=user_id,
    )

    out_of_date = ProjectStrategy.source_dna_version.is_(None) | (
        ProjectStrategy.source_dna_version < new_version
    )
    strategy_rows = db.execute(
        select(ProjectStrategy.id, ProjectStrategy.source_dna_version)
        .join(ContentProject, ContentProject.id == ProjectStrategy.project_id)
        .where(ContentProject.brand_id == brand_id, ProjectStrategy.workspace_id == workspace_id)
        .where(out_of_date)
    ).all()

    content_rows = db.execute(
        select(Content.id, Content.source_dna_version)
        .join(ContentProject, ContentProject.id == Content.project_id)
        .where(ContentProject.brand_id == brand_id, Content.workspace_id == workspace_id)
        .where(Content.source_dna_version.is_(None) | (Content.source_dna_version < new_version))
    ).all()

    def reason_for(version: int | None) -> str:
        if version is None:
            return f"生成来源的品牌 DNA 版本未记录，品牌当前为 v{new_version}，需人工确认是否仍适用"
        return f"基于品牌 DNA v{version} 生成，品牌已升级到 v{new_version}，需重新核对"

    def mark_rows(object_type: str, rows: list[Any]) -> list[StaleMark]:
        """Group by provenance so each reason names the version actually used."""
        marks: list[StaleMark] = []
        for version in {r[1] for r in rows}:
            ids = [r[0] for r in rows if r[1] == version]
            marks += _mark(
                db,
                workspace_id=workspace_id,
                event_id=event.id,
                object_type=object_type,
                object_ids=ids,
                reason=reason_for(version),
            )
        return marks

    marks = mark_rows("project_strategy", strategy_rows) + mark_rows("content", content_rows)

    audit.record(
        db,
        workspace_id=workspace_id,
        action="staleness.cascade",
        entity_type="brand",
        entity_id=brand_id,
        actor_user_id=user_id,
        metadata={
            "event_id": str(event.id),
            "to_version": new_version,
            "candidates": {"project_strategy": len(strategy_rows), "content": len(content_rows)},
            "marked": {
                "project_strategy": sum(1 for m in marks if m.object_type == "project_strategy"),
                "content": sum(1 for m in marks if m.object_type == "content"),
            },
        },
    )
    return event, marks

def _base_query(workspace_id: uuid.UUID, status: str | None) -> Select[tuple[StaleMark]]:
    stmt = select(StaleMark).where(StaleMark.workspace_id == workspace_id)
    if status:
        stmt = stmt.where(StaleMark.status == status)
    return stmt.order_by(StaleMark.detected_at.desc())

def list_marks(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    status: str | None = "needs_recheck",
    object_type: str | None = None,
    object_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[StaleMark]:
    stmt = _base_query(workspace_id, status)
    if object_type:
        stmt = stmt.where(StaleMark.object_type == object_type)
    if object_id:
        stmt = stmt.where(StaleMark.object_id == object_id)
    return list(db.execute(stmt.limit(limit).offset(offset)).scalars())

def count_marks(db: Session, *, workspace_id: uuid.UUID, status: str = "needs_recheck") -> int:
    from sqlalchemy import func

    return int(
        db.execute(
            select(func.count()).select_from(StaleMark).where(
                StaleMark.workspace_id == workspace_id, StaleMark.status == status
            )
        ).scalar_one()
    )

def open_marks_for(
    db: Session, *, workspace_id: uuid.UUID, object_type: str, object_id: uuid.UUID
) -> list[StaleMark]:
    """Open (uncleared) marks on one object. Empty list means it may proceed."""
    return list(
        db.execute(
            select(StaleMark).where(
                StaleMark.workspace_id == workspace_id,
                StaleMark.object_type == object_type,
                StaleMark.object_id == object_id,
                StaleMark.status == "needs_recheck",
            )
        ).scalars()
    )

def assert_not_stale(
    db: Session, *, workspace_id: uuid.UUID, object_type: str, object_id: uuid.UUID
) -> None:
    """Hard gate for approval and publish paths."""
    marks = open_marks_for(db, workspace_id=workspace_id, object_type=object_type, object_id=object_id)
    if marks:
        raise StaleObjectError(marks)

def summaries_for(db: Session, *, event_ids: list[uuid.UUID]) -> dict[uuid.UUID, str | None]:
    """Event summaries by id, so a blocked user sees what changed, not just a UUID."""
    if not event_ids:
        return {}
    rows = db.execute(
        select(ExternalChangeEvent.id, ExternalChangeEvent.summary).where(
            ExternalChangeEvent.id.in_(event_ids)
        )
    ).all()
    return {row[0]: row[1] for row in rows}

def block_details(db: Session, *, workspace_id: uuid.UUID, marks: list[StaleMark]) -> dict[str, Any]:
    """Shape open marks for a 409 body so the caller can say what changed."""
    summaries = summaries_for(db, event_ids=[m.event_id for m in marks])
    return {
        "stale_marks": [
            {
                "mark_id": str(mark.id),
                "object_type": mark.object_type,
                "reason": mark.reason,
                "event_id": str(mark.event_id),
                "event_summary": summaries.get(mark.event_id),
            }
            for mark in marks
        ]
    }

def get_mark(db: Session, *, workspace_id: uuid.UUID, mark_id: uuid.UUID) -> StaleMark:
    mark = db.get(StaleMark, mark_id)
    if mark is None or mark.workspace_id != workspace_id:
        raise LookupError("失效标记不存在")
    return mark

def clear_mark(
    db: Session, *, workspace_id: uuid.UUID, mark_id: uuid.UUID, user_id: uuid.UUID, basis: str
) -> StaleMark:
    """A human re-checked the object. The basis is mandatory and stays on record."""
    if not basis or not basis.strip():
        raise ValueError("核对依据不能为空")
    mark = get_mark(db, workspace_id=workspace_id, mark_id=mark_id)
    if mark.status == "cleared":
        raise ValueError("该标记已清除")
    mark.status = "cleared"
    mark.cleared_at = datetime.now(UTC)
    mark.cleared_by = user_id
    mark.cleared_basis = basis.strip()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="staleness.cleared",
        entity_type=mark.object_type,
        entity_id=mark.object_id,
        actor_user_id=user_id,
        metadata={"mark_id": str(mark.id), "event_id": str(mark.event_id), "basis": mark.cleared_basis},
    )
    db.flush()
    return mark
