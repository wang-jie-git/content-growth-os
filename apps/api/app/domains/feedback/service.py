"""Feedback upsert, version attribution and explanatory aggregation.

Feedback never edits prompts, Skills, model routing, content state or evaluation rows.
"""

from __future__ import annotations

import uuid
from collections import Counter

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, ValidationFailed
from app.domains import audit
from app.domains.ai_runtime.models import AgentTask
from app.domains.evals.models import AgentVersion
from app.domains.feedback.models import AgentFeedback
from app.domains.feedback.schemas import FeedbackCreateIn

_TERMINAL_TASK_STATUSES = ("succeeded", "failed", "cancelled")


def _execution_version(db: Session, workspace_id: uuid.UUID, task: AgentTask) -> uuid.UUID | None:
    """Resolve the immutable version that actually produced this task, if recorded.

    Runtime tasks currently store ``agent_versions.fingerprint`` in the public task
    payload; offline evaluation tasks have no such payload. A missing or ambiguous
    reference is represented as ``None`` rather than guessed from the registry.
    """
    raw_id = (task.input_json or {}).get("_agent_version_id")
    if isinstance(raw_id, str):
        try:
            requested = uuid.UUID(raw_id)
        except ValueError:
            requested = None
        if requested is not None:
            found = db.scalar(
                select(AgentVersion.id).where(
                    AgentVersion.workspace_id == workspace_id,
                    AgentVersion.id == requested,
                )
            )
            if found is not None:
                return found
    # Backward compatibility for tasks written during the Phase 1/2 rollout.
    raw = (task.input_json or {}).get("_agent_version_fingerprint")
    if isinstance(raw, str) and len(raw) == 64:
        ids = list(
            db.scalars(
                select(AgentVersion.id).where(
                    AgentVersion.workspace_id == workspace_id,
                    AgentVersion.fingerprint == raw,
                )
            )
        )
        if len(ids) == 1:
            return ids[0]
        if len(ids) > 1:
            raise Conflict("任务版本指纹对应多个版本，拒绝归因")
    # Old tasks have no snapshot. Resolve a version only when the workspace has exactly
    # one compatible Agent version; otherwise attribution would be a guess and is left
    # empty. This is explicitly reported in the API as an unversioned observation.
    candidates = list(
        db.scalars(
            select(AgentVersion).where(
                AgentVersion.workspace_id == workspace_id,
                AgentVersion.task_type == task.task_type,
                AgentVersion.agent_key == task.agent_key,
            )
        )
    )
    return candidates[0].id if len(candidates) == 1 else None


def upsert_feedback(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    task_id: uuid.UUID,
    data: FeedbackCreateIn,
) -> AgentFeedback:
    task = db.scalar(select(AgentTask).where(AgentTask.workspace_id == workspace_id, AgentTask.id == task_id))
    if task is None:
        raise NotFound("任务不存在")
    if task.status not in _TERMINAL_TASK_STATUSES:
        raise ValidationFailed("只能对已结束的任务提交反馈", details={"status": task.status})
    version_id = _execution_version(db, workspace_id, task)
    row = db.scalar(
        select(AgentFeedback).where(
            AgentFeedback.workspace_id == workspace_id,
            AgentFeedback.task_id == task_id,
            AgentFeedback.created_by == user_id,
        )
    )
    created = row is None
    if row is None:
        row = AgentFeedback(
            workspace_id=workspace_id,
            task_id=task_id,
            agent_key=task.agent_key,
            agent_version_id=version_id,
            created_by=user_id,
            rating=data.rating,
            outcome=data.outcome,
            tags=data.tags,
            comment=data.comment,
        )
        db.add(row)
    else:
        # Task/version attribution is immutable once recorded; only the human judgement
        # changes. This prevents moving a prior rating onto a later Agent version.
        row.rating = data.rating
        row.outcome = data.outcome
        row.tags = data.tags
        row.comment = data.comment
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("同一用户对该任务的反馈已存在，请重试") from exc
    audit.record(
        db,
        workspace_id=workspace_id,
        action="agent.feedback.created" if created else "agent.feedback.updated",
        entity_type="agent_feedback",
        entity_id=row.id,
        actor_user_id=user_id,
        metadata={
            "task_id": str(task_id),
            "agent_key": task.agent_key,
            "agent_version_id": str(row.agent_version_id) if row.agent_version_id else None,
            "rating": data.rating,
            "outcome": data.outcome,
            "tag_count": len(data.tags),
        },
    )
    db.commit()
    return row


def list_task_feedback(db: Session, workspace_id: uuid.UUID, task_id: uuid.UUID) -> list[AgentFeedback]:
    exists = db.scalar(select(AgentTask.id).where(AgentTask.workspace_id == workspace_id, AgentTask.id == task_id))
    if exists is None:
        raise NotFound("任务不存在")
    return list(
        db.scalars(
            select(AgentFeedback)
            .where(AgentFeedback.workspace_id == workspace_id, AgentFeedback.task_id == task_id)
            .order_by(AgentFeedback.created_at.asc(), AgentFeedback.id.asc())
        )
    )


def _bucket_rows(db: Session, workspace_id: uuid.UUID, agent_version_id: uuid.UUID | None) -> list[tuple]:
    version_filter = (
        AgentFeedback.agent_version_id.is_(None)
        if agent_version_id is None
        else AgentFeedback.agent_version_id == agent_version_id
    )
    rows = db.execute(
        select(
            AgentFeedback.agent_key,
            AgentFeedback.agent_version_id,
            AgentVersion.version_label,
            AgentFeedback.rating,
            AgentFeedback.outcome,
            AgentFeedback.tags,
        )
        .outerjoin(
            AgentVersion,
            (AgentVersion.id == AgentFeedback.agent_version_id) & (AgentVersion.workspace_id == workspace_id),
        )
        .where(AgentFeedback.workspace_id == workspace_id, version_filter)
        .order_by(AgentFeedback.agent_key.asc(), AgentFeedback.agent_version_id.asc(), AgentFeedback.id.asc())
    ).all()
    return list(rows)


def summarize_feedback(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    agent_key: str | None,
    agent_version_id: uuid.UUID | None,
    has_version_filter: bool,
    limit: int,
    offset: int,
) -> tuple[list[dict], int]:
    if has_version_filter and agent_version_id is not None:
        version = db.scalar(
            select(AgentVersion).where(
                AgentVersion.workspace_id == workspace_id,
                AgentVersion.id == agent_version_id,
            )
        )
        if version is None:
            raise NotFound("Agent 版本不存在")
    rows = _bucket_rows(db, workspace_id, agent_version_id if has_version_filter else None)
    if agent_key is not None:
        rows = [row for row in rows if row[0] == agent_key]
    groups: dict[tuple[str, uuid.UUID | None], list[tuple]] = {}
    for row in rows:
        groups.setdefault((row[0], row[1]), []).append(row)
    keys = sorted(groups, key=lambda k: (k[0], str(k[1] or "")))
    total = len(keys)
    items: list[dict] = []
    for key in keys[offset : offset + limit]:
        bucket = groups[key]
        ratings = Counter(row[3] for row in bucket)
        outcomes = Counter(row[4] for row in bucket)
        tags = Counter(tag for row in bucket for tag in (row[5] or []))
        useful = ratings["useful"]
        not_useful = ratings["not_useful"]
        total_ratings = useful + not_useful
        items.append(
            {
                "agent_key": key[0],
                "agent_version_id": key[1],
                "version_label": bucket[0][2],
                "total": len(bucket),
                "useful_count": useful,
                "not_useful_count": not_useful,
                "useful_rate": round(useful / total_ratings, 4) if total_ratings else None,
                "outcomes": [{"outcome": k, "count": v} for k, v in sorted(outcomes.items())],
                "tags": [{"tag": k, "count": v} for k, v in sorted(tags.items(), key=lambda kv: (-kv[1], kv[0]))],
            }
        )
    return items, total


def count_feedback(db: Session, workspace_id: uuid.UUID) -> int:
    return int(db.scalar(select(func.count()).select_from(AgentFeedback).where(AgentFeedback.workspace_id == workspace_id)) or 0)
