"""Content Studio endpoints (blueprint §7.10 / §7.11)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, status

from app.api.envelopes import Page
from app.core.dependencies import DbSession, WsCtx
from app.domains.content import script as script_logic
from app.domains.content import service
from app.domains.content.schemas import (
    ContentCreateFromTopic,
    ContentDetailOut,
    ContentOut,
    ContentPatch,
    ContentStatusIn,
    DiffItem,
    Readiness,
    VersionIn,
    VersionOut,
)
from app.domains.topics.models import Topic

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["content"])


@router.get("/contents", response_model=Page[ContentOut])
def list_contents(
    db: DbSession, ctx: WsCtx, project_id: uuid.UUID | None = None, status_filter: str | None = None
) -> Page[ContentOut]:
    items = service.list_contents(db, ctx.workspace.id, project_id=project_id, status=status_filter)
    return Page(items=[ContentOut.model_validate(c) for c in items], total=len(items))


@router.post("/topics/{topic_id}/content", response_model=ContentOut, status_code=status.HTTP_201_CREATED)
def create_from_topic(topic_id: uuid.UUID, payload: ContentCreateFromTopic, db: DbSession, ctx: WsCtx) -> ContentOut:
    ctx.require("editor")
    content = service.create_from_topic(
        db, workspace_id=ctx.workspace.id, topic_id=topic_id, user_id=ctx.user.id, title=payload.title
    )
    return ContentOut.model_validate(content)


@router.get("/contents/{content_id}", response_model=ContentDetailOut)
def get_content(content_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> ContentDetailOut:
    content = service.get_content(db, ctx.workspace.id, content_id)
    version = service.current_version(db, content)
    topic = db.get(Topic, content.topic_id) if content.topic_id else None
    return ContentDetailOut(
        content=ContentOut.model_validate(content),
        topic_title=topic.title if topic else None,
        current_version=VersionOut.model_validate(version) if version else None,
        versions_count=len(service.list_versions(db, content.id)),
        readiness=Readiness(**script_logic.completeness(version.content_json)) if version else None,
    )


@router.patch("/contents/{content_id}", response_model=ContentOut)
def patch_content(content_id: uuid.UUID, payload: ContentPatch, db: DbSession, ctx: WsCtx) -> ContentOut:
    ctx.require("editor")
    content = service.patch_meta(
        db,
        workspace_id=ctx.workspace.id,
        content_id=content_id,
        user_id=ctx.user.id,
        patch=payload.model_dump(exclude_unset=True),
    )
    return ContentOut.model_validate(content)


@router.post("/contents/{content_id}/status", response_model=ContentOut)
def change_status(content_id: uuid.UUID, payload: ContentStatusIn, db: DbSession, ctx: WsCtx) -> ContentOut:
    ctx.require("editor")
    content = service.change_status(
        db, workspace_id=ctx.workspace.id, content_id=content_id, user_id=ctx.user.id, target=payload.status
    )
    return ContentOut.model_validate(content)


@router.get("/contents/{content_id}/versions", response_model=Page[VersionOut])
def list_versions(content_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Page[VersionOut]:
    service.get_content(db, ctx.workspace.id, content_id)
    items = service.list_versions(db, content_id)
    return Page(items=[VersionOut.model_validate(v) for v in items], total=len(items))


@router.post("/contents/{content_id}/versions", response_model=VersionOut, status_code=status.HTTP_201_CREATED)
def create_version(content_id: uuid.UUID, payload: VersionIn, db: DbSession, ctx: WsCtx) -> VersionOut:
    ctx.require("editor")
    version = service.create_version(
        db,
        workspace_id=ctx.workspace.id,
        content_id=content_id,
        user_id=ctx.user.id,
        content_json=payload.content_json,
        change_summary=payload.change_summary,
    )
    return VersionOut.model_validate(version)


@router.get("/contents/{content_id}/versions/{version_id}/diff", response_model=Page[DiffItem])
def version_diff(content_id: uuid.UUID, version_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Page[DiffItem]:
    """What this version changed relative to the one before it.

    Comparing against "current" is wrong: asking for the diff of the newest version
    compared it with itself and always returned nothing.
    """
    service.get_content(db, ctx.workspace.id, content_id)
    version = service.get_version(db, ctx.workspace.id, content_id, version_id)
    previous = service.previous_version(db, content_id, version)
    items = script_logic.diff(previous.content_json if previous else None, version.content_json)
    return Page(items=[DiffItem(**i) for i in items], total=len(items))


@router.post("/contents/{content_id}/generate-script", status_code=status.HTTP_201_CREATED)
def generate_script(content_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Any:
    """Workflow D: one human-approved step that writes a new script version."""
    ctx.require("editor")
    content = service.get_content(db, ctx.workspace.id, content_id)
    from app.domains.orchestration import engine

    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="write_script",
        objective=f"内容ID：{content.id}\n为《{content.title}》写一版脚本。",
        project_id=content.project_id,
        title=f"写脚本：{content.title[:40]}",
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)
