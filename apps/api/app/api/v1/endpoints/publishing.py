"""Assets, publishing readiness, manual publish records and the calendar."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import BaseModel, Field

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.config import get_settings
from app.core.dependencies import DbSession, WsCtx
from app.core.errors import Conflict, NotFound, ValidationFailed
from app.domains.content.schemas import ContentOut
from app.domains.publishing import requests as request_service
from app.domains.publishing import service
from app.domains.publishing.schemas import (
    ApproveRequestIn,
    AssetOut,
    AssetPatch,
    CalendarEntry,
    ExecuteRequestIn,
    ExecuteResultOut,
    PublishRecordIn,
    PublishRecordOut,
    PublishRequestIn,
    PublishRequestOut,
    ReadinessOut,
    ScheduleIn,
    UploadUrlIn,
    UploadUrlOut,
)
from app.storage import local as storage

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["publishing"])

class ApplyProposalIn(BaseModel):
    project_id: uuid.UUID
    indexes: list[int] = Field(default_factory=list)


# ------------------------------------------------------------------ assets
@router.get("/assets", response_model=Page[AssetOut])
def list_assets(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    asset_type: str | None = None,
    project_id: uuid.UUID | None = None,
    content_id: uuid.UUID | None = None,
    q: str | None = None,
) -> Page[AssetOut]:
    items = service.list_assets(
        db,
        ctx.workspace.id,
        asset_type=asset_type,
        project_id=project_id,
        content_id=content_id,
        query=q,
        limit=page.limit,
        offset=page.offset,
    )
    total = service.count_assets(
        db, ctx.workspace.id, asset_type=asset_type, project_id=project_id, content_id=content_id, query=q
    )
    return Page(items=[AssetOut.model_validate(a) for a in items], total=total, next_cursor=page.next_cursor(total))


@router.post("/assets/upload-url", response_model=UploadUrlOut, status_code=status.HTTP_201_CREATED)
def create_upload(payload: UploadUrlIn, db: DbSession, ctx: WsCtx) -> UploadUrlOut:
    ctx.require("editor")
    asset, url = service.create_upload(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        filename=payload.filename,
        mime_type=payload.mime_type,
        size_bytes=payload.size_bytes,
        project_id=payload.project_id,
        content_id=payload.content_id,
        brand_id=payload.brand_id,
        tags=payload.tags,
        source=payload.source,
        usage_rights_notes=payload.usage_rights_notes,
    )
    return UploadUrlOut(asset=AssetOut.model_validate(asset), **url)


@router.post("/assets/{asset_id}/complete", response_model=AssetOut)
def complete_upload(asset_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> AssetOut:
    ctx.require("editor")
    return AssetOut.model_validate(
        service.complete_upload(db, workspace_id=ctx.workspace.id, asset_id=asset_id, user_id=ctx.user.id)
    )


@router.get("/assets/{asset_id}/download-url")
def asset_download_url(asset_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> dict[str, str]:
    ctx.require("viewer")
    asset = service.get_asset(db, ctx.workspace.id, asset_id)
    return {"download_url": service.asset_download_url(asset)}


@router.patch("/assets/{asset_id}", response_model=AssetOut)
def patch_asset(asset_id: uuid.UUID, payload: AssetPatch, db: DbSession, ctx: WsCtx) -> AssetOut:
    ctx.require("editor")
    asset = service.patch_asset(
        db,
        workspace_id=ctx.workspace.id,
        asset_id=asset_id,
        user_id=ctx.user.id,
        patch=payload.model_dump(exclude_unset=True),
    )
    return AssetOut.model_validate(asset)


@router.delete("/assets/{asset_id}", response_model=AssetOut)
def delete_asset(asset_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> AssetOut:
    ctx.require("editor")
    return AssetOut.model_validate(
        service.delete_asset(db, workspace_id=ctx.workspace.id, asset_id=asset_id, user_id=ctx.user.id)
    )


# ------------------------------------------------------------------ readiness
@router.get("/contents/{content_id}/readiness", response_model=ReadinessOut)
def readiness(content_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> ReadinessOut:
    return ReadinessOut(**service.readiness(db, ctx.workspace.id, content_id))


# ------------------------------------------------------------------ publish records
@router.post("/contents/{content_id}/publish-records", response_model=PublishRecordOut, status_code=201)
def record_publish(content_id: uuid.UUID, payload: PublishRecordIn, db: DbSession, ctx: WsCtx) -> PublishRecordOut:
    ctx.require("editor")
    record = service.record_publish(
        db,
        workspace_id=ctx.workspace.id,
        content_id=content_id,
        user_id=ctx.user.id,
        platform=payload.platform,
        published_at=payload.published_at,
        post_url=payload.post_url,
        account_name=payload.account_name,
        notes=payload.notes,
    )
    return PublishRecordOut.model_validate(record)


@router.get("/publish-records", response_model=Page[PublishRecordOut])
def list_records(
    db: DbSession, ctx: WsCtx, page: Pagination = Depends(pagination), content_id: uuid.UUID | None = None
) -> Page[PublishRecordOut]:
    items = service.list_records(db, ctx.workspace.id, content_id, limit=page.limit, offset=page.offset)
    total = service.count_records(db, ctx.workspace.id, content_id)
    return Page(items=[PublishRecordOut.model_validate(r) for r in items], total=total, next_cursor=page.next_cursor(total))


# ------------------------------------------------------------------ calendar
@router.get("/calendar", response_model=Page[CalendarEntry])
def calendar(
    db: DbSession,
    ctx: WsCtx,
    start: datetime,
    end: datetime,
    project_id: uuid.UUID | None = None,
    platform: str | None = None,
    status_filter: str | None = None,
) -> Page[CalendarEntry]:
    items = service.calendar(
        db, ctx.workspace.id, start=start, end=end, project_id=project_id, platform=platform, status=status_filter
    )
    return Page(items=[CalendarEntry(**i) for i in items], total=len(items))


@router.patch("/contents/{content_id}/schedule", response_model=ContentOut)
def schedule(content_id: uuid.UUID, payload: ScheduleIn, db: DbSession, ctx: WsCtx) -> ContentOut:
    ctx.require("editor")
    content = service.schedule(
        db,
        workspace_id=ctx.workspace.id,
        content_id=content_id,
        user_id=ctx.user.id,
        patch=payload.model_dump(exclude_unset=True),
    )
    return ContentOut.model_validate(content)


# The storage routes live outside the workspace scope on purpose: the signed URL is the
# credential (it carries its own expiry), and pushing bytes must not require a session.
storage_router = APIRouter(prefix="/storage", tags=["storage"])


def _require_local_storage() -> None:
    if get_settings().storage_backend != "local":
        raise NotFound("当前存储后端不提供 API 文件路由")


@storage_router.put("/upload")
async def storage_upload(key: str, expires: int, sig: str, request: Request) -> dict[str, Any]:
    """Local-backend upload target. Signature checked before a single byte is written."""
    _require_local_storage()
    storage.verify(key, expires, sig)
    data = await request.body()
    if not data:
        raise ValidationFailed("上传内容为空")
    written = storage.write(key, data)
    return {"ok": True, "bytes": written}


@storage_router.get("/file")
def storage_file(key: str, expires: int, sig: str) -> Response:
    _require_local_storage()
    storage.verify(key, expires, sig)
    return Response(
        content=storage.read(key),
        media_type="application/octet-stream",
        headers={"Content-Disposition": "inline"},
    )


@router.get("/calendar/proposals")
def list_calendar_proposals(db: DbSession, ctx: WsCtx, limit: int = 20) -> list[dict[str, Any]]:
    """Schedules the planner suggested. Proposals, not commitments, until applied."""
    from app.domains.content import calendar_proposals

    return calendar_proposals.list_proposals(db, ctx.workspace.id, limit=min(limit, 50))

@router.post("/calendar/proposals/{task_id}/apply")
def apply_calendar_proposal(
    task_id: uuid.UUID, payload: ApplyProposalIn, db: DbSession, ctx: WsCtx
) -> dict[str, Any]:
    """Apply only the ticked items. No "apply all": each entry is a separate decision."""
    ctx.require("editor")
    from app.domains.content import calendar_proposals

    created = calendar_proposals.apply_items(
        db,
        workspace_id=ctx.workspace.id,
        task_id=task_id,
        project_id=payload.project_id,
        indexes=payload.indexes,
        user_id=ctx.user.id,
    )
    db.commit()
    return {
        "created": [
            {
                "id": str(c.id),
                "title": c.title,
                "content_type": c.content_type,
                "planned_publish_at": c.planned_publish_at.isoformat() if c.planned_publish_at else None,
            }
            for c in created
        ]
    }


# ------------------------------------------------------------------ publish requests
# The one path that could ever publish. See domains/publishing/requests.py for the rules;
# the short version is that status is server-controlled and no connector means no send.
@router.post("/contents/{content_id}/publish-requests", response_model=PublishRequestOut, status_code=201)
def propose_publish(
    content_id: uuid.UUID, payload: PublishRequestIn, db: DbSession, ctx: WsCtx
) -> PublishRequestOut:
    ctx.require("editor")
    req = request_service.propose(
        db,
        workspace_id=ctx.workspace.id,
        content_id=content_id,
        user_id=ctx.user.id,
        platform=payload.platform,
        scheduled_for=payload.scheduled_for,
        note=payload.note,
    )
    return PublishRequestOut.model_validate(req)


@router.get("/publish-requests", response_model=Page[PublishRequestOut])
def list_publish_requests(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    content_id: uuid.UUID | None = None,
    status: str | None = None,
) -> Page[PublishRequestOut]:
    rows, total = request_service.list_requests(
        db,
        ctx.workspace.id,
        content_id=content_id,
        status=status,
        limit=page.limit,
        offset=page.offset,
    )
    return Page[PublishRequestOut](
        items=[PublishRequestOut.model_validate(r) for r in rows], total=total, next_cursor=None
    )


@router.post("/publish-requests/{request_id}/approve", response_model=PublishRequestOut)
def approve_publish(
    request_id: uuid.UUID, payload: ApproveRequestIn, db: DbSession, ctx: WsCtx
) -> PublishRequestOut:
    # Approval is a higher bar than proposing: an editor can ask, an admin must agree.
    ctx.require("admin")
    req = request_service.approve(
        db,
        workspace_id=ctx.workspace.id,
        request_id=request_id,
        user_id=ctx.user.id,
        body_override=payload.body_override,
        note=payload.note,
    )
    return PublishRequestOut.model_validate(req)


@router.post("/publish-requests/{request_id}/cancel", response_model=PublishRequestOut)
def cancel_publish(request_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> PublishRequestOut:
    ctx.require("editor")
    req = request_service.cancel(
        db, workspace_id=ctx.workspace.id, request_id=request_id, user_id=ctx.user.id
    )
    return PublishRequestOut.model_validate(req)


@router.post("/publish-requests/{request_id}/execute", response_model=ExecuteResultOut)
def execute_publish(
    request_id: uuid.UUID, payload: ExecuteRequestIn, db: DbSession, ctx: WsCtx
) -> ExecuteResultOut:
    """The single door out. Real sending stays owner-only, as in the reference system."""
    ctx.require("editor")
    if payload.live:
        ctx.require("owner")
    try:
        result = request_service.execute(
            db,
            workspace_id=ctx.workspace.id,
            request_id=request_id,
            user_id=ctx.user.id,
            live=payload.live,
        )
    except request_service.NotSent as exc:
        # 409 with a machine-readable code: the caller must see "not sent", not "done".
        raise Conflict(f"{exc.message}", details={"error_code": exc.code}) from exc
    return ExecuteResultOut(
        mode=result["mode"],
        sent=result["sent"],
        connector=result["connector"],
        would_send=result["would_send"],
        blockers=result["blockers"],
        request=PublishRequestOut.model_validate(result["request"]),
    )
