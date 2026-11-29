"""Recover tasks whose worker died.

Found during the Phase 9 audit: plans had a stale reconciler, but tasks did not.
A task stuck in ``running`` after a process restart made ``_has_inflight_nodes``
report work in progress forever, so the plan could never be re-driven — it hung
silently and nothing in the UI explained why.

This module marks such tasks failed with an explicit reason and lets the existing
plan reconciler pick the plan up again.
"""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domains.ai_runtime.models import AgentTask

log = logging.getLogger("cgos.recovery")

# A task cannot legitimately run longer than this. Set well above the provider timeout
# (120s) plus repair attempt, so a slow-but-alive task is never killed.
ORPHAN_AFTER = timedelta(minutes=15)


def recover_orphaned_tasks(db: Session, *, workspace_id: uuid.UUID | None = None, now: datetime | None = None) -> int:
    """Fail tasks that claim to be running long past any possible finish time."""
    moment = now or datetime.now(UTC)
    cutoff = moment - ORPHAN_AFTER
    stmt = select(AgentTask).where(AgentTask.status == "running")
    if workspace_id is not None:
        stmt = stmt.where(AgentTask.workspace_id == workspace_id)
    recovered = 0
    for task in db.scalars(stmt):
        started = task.started_at or task.created_at
        if started is not None and started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        if started is not None and started > cutoff:
            continue
        task.status = "failed"
        task.finished_at = moment
        task.error_code = "WORKER_LOST"
        task.error_message = (
            f"任务超过 {int(ORPHAN_AFTER.total_seconds() // 60)} 分钟未完成，判定为执行进程已丢失。已标记失败，可重试。"
        )
        recovered += 1
        log.warning("recovered orphaned task %s", task.id)
        try:
            from app.domains.orchestration.engine import on_task_finished

            db.commit()
            on_task_finished(db, task_id=task.id)
        except Exception:  # never let recovery itself break the request
            db.rollback()
            log.exception("failed to notify plan about recovered task %s", task.id)
    if recovered:
        db.commit()
    return recovered
