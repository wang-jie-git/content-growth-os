"""Publish requests: propose, approve, then — only then — try to send.

The shape is deliberate and copied from a system that has run it in production
(``智能外贸工作台``: ``roles.ts`` GATED_COMMANDS → ``state-engine.ts`` approve →
``/api/outbound/execute``), reduced to what CGOS actually needs today:

1. A request is born **proposed**. ``status`` is never taken from the caller.
2. Only an approver moves it to **approved**, and approval re-checks readiness so a
   content item that was ready last week cannot ride on that.
3. ``execute`` is the single door out. With no connector for the platform it records
   **blocked / no_connector** and tells the caller it did not send. Never "sent".
4. ``dry_run`` is the default and is allowed without a connector: it returns exactly what
   would go out, so the flow is exercisable before any platform API exists.
5. Requests expire, so an old approval is not a standing licence to publish.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import Conflict, NotFound, NotImplementedYet, ValidationFailed
from app.domains import audit
from app.domains.content import service as content_service
from app.domains.content.platform_copy import latest_platform_copy
from app.domains.publishing import service as publishing_service
from app.domains.publishing.models import PublishRequest

# An approval older than this is worthless: the content, the brand facts or the account
# may all have moved on. Same reasoning as the reference implementation's 24h expiry.
REQUEST_TTL = timedelta(hours=24)

# Platform -> connector id. Every entry is filled only when a real integration exists.
# Empty today, and that is the honest state: nothing can publish.
CONNECTORS: dict[str, str | None] = {
    "shipinhao": None,
    "xiaohongshu": None,
    "douyin": None,
    "wechat_official": None,
    # Foreign-trade platforms share the same honest gate: allowed to prepare, blocked
    # until a real connector exists.
    "tiktok": None,
    "facebook": None,
    "youtube": None,
    "instagram": None,
    "reddit": None,
    "linkedin": None,
    "website": None,
}

OPEN_STATUSES = ("proposed", "approved")


def connector_status(platform: str) -> dict[str, Any]:
    """Readiness-facing status. A registered-but-unimplemented connector stays explicit."""
    connector_id = CONNECTORS.get(platform)
    return {"platform": platform, "configured": connector_id is not None, "id": connector_id}


class NotSent(Exception):
    """Raised when execution could not happen. Carries the machine-readable reason.

    ``executed`` is always False here: this type exists so the caller cannot mistake a
    blocked attempt for a successful one.
    """

    def __init__(self, code: str, message: str, *, request: PublishRequest) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.request = request


def _now() -> datetime:
    return datetime.now(UTC)


def _expire_if_due(db: Session, req: PublishRequest) -> bool:
    """Reading a request also settles whether it has gone stale. No cron needed."""
    if req.status in OPEN_STATUSES and req.expires_at and req.expires_at <= _now():
        req.status = "expired"
        db.commit()
        return True
    return False


def get_request(db: Session, workspace_id: uuid.UUID, request_id: uuid.UUID) -> PublishRequest:
    req = db.scalar(
        select(PublishRequest).where(
            PublishRequest.id == request_id, PublishRequest.workspace_id == workspace_id
        )
    )
    if req is None:
        raise NotFound("发布请求不存在")
    _expire_if_due(db, req)
    return req


def _snapshot(db: Session, workspace_id: uuid.UUID, content_id: uuid.UUID) -> dict[str, Any]:
    """Freeze what is being published right now, so approval means something specific."""
    content = content_service.get_content(db, workspace_id, content_id)
    version = content_service.current_version(db, content)
    script = version.content_json if version else {}
    platform_copy = latest_platform_copy(db, workspace_id, content_id, content.platform)
    return {
        "content_id": str(content.id),
        "title": (platform_copy or {}).get("title") or content.title,
        "platform": content.platform,
        "content_type": content.content_type,
        "version_id": str(version.id) if version else None,
        "version": version.version if version else None,
        "body": (platform_copy or {}).get("caption") or ((script or {}).get("body") if isinstance(script, dict) else None),
        "cover_text": (platform_copy or {}).get("cover_text"),
        "hashtags": (platform_copy or {}).get("hashtags"),
        "platform_notes": (platform_copy or {}).get("platform_notes"),
        "guidance_stale": (platform_copy or {}).get("guidance_stale"),
        "platform_copy_task_id": (platform_copy or {}).get("task_id"),
        "captured_at": _now().isoformat(),
    }


def propose(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    content_id: uuid.UUID,
    user_id: uuid.UUID,
    platform: str | None = None,
    scheduled_for: datetime | None = None,
    note: str | None = None,
) -> PublishRequest:
    """Open a request. Status is fixed here, not by the caller."""
    content = content_service.get_content(db, workspace_id, content_id)
    resolved_platform = platform or content.platform
    if resolved_platform not in CONNECTORS:
        raise ValidationFailed(f"未知平台：{resolved_platform}")

    already = db.scalar(
        select(PublishRequest).where(
            PublishRequest.workspace_id == workspace_id,
            PublishRequest.content_id == content_id,
            PublishRequest.status.in_(OPEN_STATUSES),
        )
    )
    if already is not None:
        raise Conflict(
            "这条内容已有未完成的发布请求",
            details={"request_id": str(already.id), "status": already.status},
        )

    req = PublishRequest(
        workspace_id=workspace_id,
        content_id=content_id,
        platform=resolved_platform,
        status="proposed",  # never from the caller
        payload_json=_snapshot(db, workspace_id, content_id),
        readiness_json=publishing_service.readiness(db, workspace_id, content_id),
        scheduled_for=scheduled_for,
        proposed_by=user_id,
        expires_at=_now() + REQUEST_TTL,
        note=note,
    )
    db.add(req)
    db.flush()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="publish_request.propose",
        entity_type="publish_request",
        entity_id=req.id,
        actor_user_id=user_id,
        metadata={"content_id": str(content_id), "platform": resolved_platform},
    )
    db.commit()
    return req


def approve(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    request_id: uuid.UUID,
    user_id: uuid.UUID,
    body_override: str | None = None,
    note: str | None = None,
) -> PublishRequest:
    """Move proposed → approved, re-checking readiness at the moment of approval."""
    req = get_request(db, workspace_id, request_id)
    if req.status == "expired":
        raise Conflict("这条发布请求已过期，请重新提交")
    if req.status != "proposed":
        raise Conflict("只有待审批的请求可以被批准", details={"status": req.status})

    ready = publishing_service.readiness(db, workspace_id, req.content_id)
    if not ready.get("ready"):
        raise Conflict(
            "发布条件未满足，不能批准",
            details={"blockers": ready.get("blockers") or []},
        )

    payload = dict(req.payload_json or {})
    if body_override is not None:
        # Edit-then-Approve: the person approving may fix the text in the same step,
        # and what they approved is what gets recorded.
        payload["body"] = body_override
        payload["body_edited_at_approval"] = True

    req.payload_json = payload
    req.readiness_json = ready
    req.status = "approved"
    req.approved_by = user_id
    req.approved_at = _now()
    if note:
        req.note = note
    db.flush()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="publish_request.approve",
        entity_type="publish_request",
        entity_id=req.id,
        actor_user_id=user_id,
        metadata={"edited": body_override is not None},
    )
    db.commit()
    return req


def cancel(
    db: Session, *, workspace_id: uuid.UUID, request_id: uuid.UUID, user_id: uuid.UUID
) -> PublishRequest:
    req = get_request(db, workspace_id, request_id)
    if req.status not in OPEN_STATUSES:
        raise Conflict("这条请求已经结束，不能撤回", details={"status": req.status})
    req.status = "cancelled"
    db.flush()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="publish_request.cancel",
        entity_type="publish_request",
        entity_id=req.id,
        actor_user_id=user_id,
        metadata={},
    )
    db.commit()
    return req


def execute(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    request_id: uuid.UUID,
    user_id: uuid.UUID,
    live: bool = False,
) -> dict[str, Any]:
    """The single door out. Returns a preview for dry_run; refuses to lie for live."""
    req = get_request(db, workspace_id, request_id)
    if req.status == "expired":
        raise Conflict("这条发布请求已过期，请重新提交")
    if req.status != "approved":
        raise Conflict("只有已批准的请求可以执行", details={"status": req.status})

    # Approval can be minutes or hours old; brand facts and assets can change in between.
    ready = publishing_service.readiness(db, workspace_id, req.content_id)
    if not ready.get("ready"):
        raise Conflict(
            "批准之后发布条件发生变化，不能执行",
            details={"blockers": ready.get("blockers") or []},
        )

    connector = CONNECTORS.get(req.platform)
    payload = req.payload_json or {}

    if not live:
        # dry_run: show exactly what would go out. Status deliberately unchanged —
        # a rehearsal must not look like a send.
        return {
            "mode": "dry_run",
            "sent": False,
            "connector": connector,
            "would_send": payload,
            "blockers": [] if connector else ["该平台还没有连接器，真实发布不可用"],
            "request": req,
        }

    if connector is None:
        req.status = "blocked"
        req.error_code = "no_connector"
        req.error_message = f"平台 {req.platform} 尚未配置发布连接器"
        db.flush()
        audit.record(
            db,
            workspace_id=workspace_id,
            action="publish_request.blocked",
            entity_type="publish_request",
            entity_id=req.id,
            actor_user_id=user_id,
            metadata={"reason": "no_connector", "platform": req.platform},
        )
        db.commit()
        raise NotSent(
            "no_connector",
            f"平台 {req.platform} 尚未配置发布连接器，内容没有发出去",
            request=req,
        )

    raise NotImplementedYet(
        "连接器已登记但发送实现尚未接入；本系统不会在没有真实接口的情况下标记为已发送"
    )


def list_requests(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    content_id: uuid.UUID | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[PublishRequest], int]:
    conditions = [PublishRequest.workspace_id == workspace_id]
    if content_id is not None:
        conditions.append(PublishRequest.content_id == content_id)
    if status is not None:
        conditions.append(PublishRequest.status == status)

    rows = list(
        db.execute(
            select(PublishRequest)
            .where(*conditions)
            .order_by(PublishRequest.created_at.desc())
            .limit(limit)
            .offset(offset)
        ).scalars()
    )
    for row in rows:
        _expire_if_due(db, row)
    total = db.scalar(select(func.count()).select_from(PublishRequest).where(*conditions)) or 0
    return rows, int(total)
