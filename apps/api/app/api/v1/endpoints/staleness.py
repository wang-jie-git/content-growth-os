"""Stale marks (ADR-0042 redline 12): what changed, what it invalidated, and re-checking.

Clearing takes a mandatory basis. There is deliberately no bulk-clear endpoint: redline 12
forbids one-click reset, and an old mark is never deleted, only resolved.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.core.dependencies import DbSession, WsCtx
from app.core.errors import Conflict, ValidationFailed
from app.domains.staleness import service
from app.domains.staleness.schemas import ClearMarkIn, StaleMarkOut

router = APIRouter(prefix="/workspaces/{workspace_id}/stale-marks", tags=["staleness"])

def _decorate(db: DbSession, marks: list) -> list[StaleMarkOut]:
    summaries = service.summaries_for(db, event_ids=[m.event_id for m in marks])
    out: list[StaleMarkOut] = []
    for mark in marks:
        item = StaleMarkOut.model_validate(mark)
        item.event_summary = summaries.get(mark.event_id)
        out.append(item)
    return out

@router.get("", response_model=list[StaleMarkOut])
def list_marks(
    db: DbSession,
    ctx: WsCtx,
    status: str | None = "needs_recheck",
    object_type: str | None = None,
    object_id: uuid.UUID | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[StaleMarkOut]:
    marks = service.list_marks(
        db,
        workspace_id=ctx.workspace.id,
        status=status,
        object_type=object_type,
        object_id=object_id,
        limit=min(limit, 200),
        offset=offset,
    )
    return _decorate(db, marks)

@router.post("/{mark_id}/clear", response_model=StaleMarkOut)
def clear_mark(db: DbSession, ctx: WsCtx, mark_id: uuid.UUID, payload: ClearMarkIn) -> StaleMarkOut:
    """Human confirmed the object is still correct after the change. Basis is kept."""
    try:
        mark = service.clear_mark(
            db,
            workspace_id=ctx.workspace.id,
            mark_id=mark_id,
            user_id=ctx.user.id,
            basis=payload.basis,
        )
    except LookupError as exc:
        raise ValidationFailed(str(exc)) from exc
    except ValueError as exc:
        raise Conflict(str(exc)) from exc
    db.commit()
    return _decorate(db, [mark])[0]
