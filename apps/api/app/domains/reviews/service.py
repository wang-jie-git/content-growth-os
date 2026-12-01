"""Content reviews: persistence, AI-audit ingestion and the approval gate.

Invariants:
- every review is workspace-scoped and points at one content version;
- AI output can create a review ``approved`` record only for the exact version it read;
- AI never changes content status; only a human status endpoint does that;
- approval checks the latest decision for the *current* version, so editing reopens review.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, ValidationFailed
from app.domains import audit
from app.domains.content import service as content_service
from app.domains.insights.models import Review

EVIDENCE_KEYS = ("summary", "strengths", "revision_priorities", "blocking_issues", "scores")
VERDICT_TO_DECISION = {"pass": "approved", "revise": "needs_revision", "block": "rejected"}


def _review_filters(
    workspace_id: uuid.UUID,
    content_id: uuid.UUID,
    *,
    decision: str | None,
    version_id: uuid.UUID | None,
) -> list[Any]:
    clauses: list[Any] = [Review.workspace_id == workspace_id, Review.content_id == content_id]
    if decision:
        clauses.append(Review.decision == decision)
    if version_id:
        clauses.append(Review.version_id == version_id)
    return clauses


def list_reviews(
    db: Session,
    workspace_id: uuid.UUID,
    content_id: uuid.UUID,
    *,
    decision: str | None = None,
    version_id: uuid.UUID | None = None,
    limit: int = 20,
    offset: int = 0,
) -> list[Review]:
    stmt = (
        select(Review)
        .where(*_review_filters(workspace_id, content_id, decision=decision, version_id=version_id))
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(db.scalars(stmt))


def count_reviews(
    db: Session,
    workspace_id: uuid.UUID,
    content_id: uuid.UUID,
    *,
    decision: str | None = None,
    version_id: uuid.UUID | None = None,
) -> int:
    filters = _review_filters(workspace_id, content_id, decision=decision, version_id=version_id)
    return int(db.scalar(select(func.count()).select_from(Review).where(*filters)) or 0)


def _latest_for_version(db: Session, workspace_id: uuid.UUID, content_id: uuid.UUID, version_id: uuid.UUID) -> Review | None:
    return db.scalar(
        select(Review)
        .where(
            Review.workspace_id == workspace_id,
            Review.content_id == content_id,
            Review.version_id == version_id,
        )
        .order_by(Review.created_at.desc(), Review.id.desc())
        .limit(1)
    )


def approval_check(db: Session, workspace_id: uuid.UUID, content: Any) -> dict[str, Any]:
    version_id = content.current_version_id
    if version_id is None:
        return {"approval_ready": False, "approval_blockers": ["内容还没有脚本版本，无法批准"], "latest": None}
    latest = _latest_for_version(db, workspace_id, content.id, version_id)
    if latest is None:
        blockers = ["当前版本还没有审核记录；先提交给内容审核 Agent 或人工记录审核结论"]
    elif latest.decision == "needs_revision":
        blockers = ["当前版本最新审核结论是「需修改」，不能批准；请修改脚本或重新审核"]
    elif latest.decision == "rejected":
        blockers = ["当前版本最新审核结论是「拒绝」，不能批准"]
    else:
        blockers = []
    return {"approval_ready": not blockers, "approval_blockers": blockers, "latest": latest}


def create_human_review(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    content_id: uuid.UUID,
    user_id: uuid.UUID,
    decision: str,
    review_type: str,
    version_id: uuid.UUID | None = None,
    score: float | None = None,
    findings: list[str] | None = None,
    notes: str | None = None,
) -> Review:
    content = content_service.get_content(db, workspace_id, content_id)
    if content.current_version_id is None:
        raise Conflict("内容还没有脚本版本，无法审核", details={"content_id": str(content.id)})
    if version_id is not None:
        content_service.get_version(db, workspace_id, content_id, version_id)
    review = Review(
        workspace_id=workspace_id,
        content_id=content_id,
        version_id=version_id or content.current_version_id,
        reviewer_user_id=user_id,
        review_type=review_type,
        score=score,
        findings=[{"text": str(f)} for f in (findings or [])],
        decision=decision,
        notes=notes,
    )
    db.add(review)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="review.recorded",
        entity_type="review",
        entity_id=review.id,
        actor_user_id=user_id,
        metadata={
            "content_id": str(content_id),
            "version_id": str(review.version_id),
            "decision": decision,
            "review_type": review_type,
        },
    )
    db.commit()
    return review


def create_ai_review(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    content_id: uuid.UUID,
    version_id: uuid.UUID,
    task_id: uuid.UUID,
    output: dict[str, Any],
    evidence: dict[str, Any] | None = None,
) -> Review:
    """Persist a schema-validated ``ScriptReviewDraft`` against its audited version."""
    content = content_service.get_content(db, workspace_id, content_id)
    content_service.get_version(db, workspace_id, content_id, version_id)
    if content.current_version_id != version_id:
        raise Conflict("审核版本已不是当前版本，不能记录为当前审核", details={"version_id": str(version_id)})
    known = evidence or {}
    version = content_service.get_version(db, workspace_id, content_id, version_id)
    expected = {
        "content_id": str(content.id),
        "version_id": str(version_id),
        "script_sha256": pinned_script_evidence(content, version)["script_sha256"],
    }
    for key, actual in expected.items():
        if key in known and str(known[key]) != actual:
            raise Conflict("审核证据与当前脚本版本不一致", details={"field": key})
    verdict = output.get("verdict")
    decision = VERDICT_TO_DECISION.get(str(verdict))
    if decision is None:
        raise ValidationFailed("审核结论无效", details={"verdict": verdict})
    scores = output.get("scores") if isinstance(output.get("scores"), dict) else {}
    values = [v for v in scores.values() if isinstance(v, int | float)]
    score = round(sum(values) / len(values), 2) if values else None
    evidence = {key: output.get(key) for key in EVIDENCE_KEYS if key in output}
    review = Review(
        workspace_id=workspace_id,
        content_id=content.id,
        version_id=version_id,
        reviewer_user_id=None,
        review_type="quality",
        score=score,
        findings=[
            *({"kind": "finding", "text": str(x)} for x in (output.get("findings") or [])),
            *({"kind": "revision_priority", "text": str(x)} for x in (output.get("revision_priorities") or [])),
            *({"kind": "blocking_issue", "text": str(x)} for x in (output.get("blocking_issues") or [])),
            {"kind": "scores", "scores": scores},
            {"kind": "strengths", "items": output.get("strengths") or []},
        ],
        decision=decision,
        notes=str(output.get("summary") or "")[:2000] or None,
    )
    db.add(review)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="review.agent_recorded",
        entity_type="review",
        entity_id=review.id,
        actor_kind="agent",
        metadata={
            "content_id": str(content.id),
            "version_id": str(version_id),
            "task_id": str(task_id),
            "evidence": evidence or {},
            "decision": decision,
            "verdict": verdict,
        },
    )
    db.flush()
    return review


def pinned_script_evidence(content: Any, version: Any) -> dict[str, Any]:
    """Exact-version evidence written onto the AI task before the model reads anything.

    The evidence is immutable in the task record, so if the script changes while the
    model is running, the API can still refuse to attach the audit to another version.
    """
    return {
        "content_id": str(content.id),
        "version_id": str(version.id),
        "script_sha256": hashlib.sha256(
            json.dumps(version.content_json, ensure_ascii=False, sort_keys=True).encode("utf-8")
        ).hexdigest(),
    }
