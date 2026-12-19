"""Content Studio endpoints (blueprint §7.10 / §7.11)."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, status

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.core.errors import Conflict, ValidationFailed
from app.domains.content import script as script_logic
from app.domains.content import service
from app.domains.content.models import CONTENT_TYPES
from app.domains.content.schemas import (
    ContentAiActionIn,
    ContentCreateFromTopic,
    ContentDetailOut,
    ContentOut,
    ContentPatch,
    ContentStatusIn,
    DiffItem,
    GeneratePlatformCopyIn,
    GenerateScriptIn,
    GenerateVariantsIn,
    Readiness,
    VersionIn,
    VersionOut,
)
from app.domains.projects.models import PLATFORMS
from app.domains.topics.models import Topic

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["content"])


@router.get("/contents", response_model=Page[ContentOut])
def list_contents(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    project_id: uuid.UUID | None = None,
    status_filter: str | None = None,
) -> Page[ContentOut]:
    items = service.list_contents(
        db, ctx.workspace.id, project_id=project_id, status=status_filter, limit=page.limit, offset=page.offset
    )
    total = service.count_contents(db, ctx.workspace.id, project_id=project_id, status=status_filter)
    return Page(items=[ContentOut.model_validate(c) for c in items], total=total, next_cursor=page.next_cursor(total))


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
    readiness = (
        Readiness(**script_logic.completeness(version.content_json, content_type=content.content_type))
        if version
        else None
    )
    return ContentDetailOut(
        content=ContentOut.model_validate(content),
        topic_title=topic.title if topic else None,
        current_version=VersionOut.model_validate(version) if version else None,
        versions_count=service.count_versions(db, content.id),
        readiness=readiness,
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
def list_versions(
    content_id: uuid.UUID,
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
) -> Page[VersionOut]:
    service.get_content(db, ctx.workspace.id, content_id)
    items = service.list_versions(db, content_id, limit=page.limit, offset=page.offset)
    total = service.count_versions(db, content_id)
    return Page(items=[VersionOut.model_validate(v) for v in items], total=total, next_cursor=page.next_cursor(total))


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


@router.post(
    "/contents/{content_id}/versions/{version_id}/restore",
    response_model=VersionOut,
    status_code=status.HTTP_201_CREATED,
)
def restore_version(content_id: uuid.UUID, version_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> VersionOut:
    """恢复 = 基于旧快照创建新版本；任何历史版本都不被改写。"""
    ctx.require("editor")
    version = service.restore_version(
        db,
        workspace_id=ctx.workspace.id,
        content_id=content_id,
        version_id=version_id,
        user_id=ctx.user.id,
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
def generate_script(content_id: uuid.UUID, db: DbSession, ctx: WsCtx, payload: GenerateScriptIn | None = None) -> Any:
    """Workflow D: one human-approved step that writes a new script version.

    The script shape is explicit. A platform switch in the publish panel must not
    leave the script writer silently producing the short-video contract for every
    foreign platform.
    """
    ctx.require("editor")
    content = service.get_content(db, ctx.workspace.id, content_id)
    body = payload or GenerateScriptIn()
    target_platform = body.platform or content.platform
    if target_platform not in PLATFORMS:
        raise ValidationFailed("未知平台", details={"platform": target_platform})
    content_type = body.content_type or content.content_type
    if content_type not in CONTENT_TYPES:
        raise ValidationFailed("未知内容类型", details={"content_type": content_type})
    script_mode = body.script_mode or content_type
    if target_platform != content.platform or content_type != content.content_type:
        content = service.patch_meta(
            db,
            workspace_id=ctx.workspace.id,
            content_id=content.id,
            user_id=ctx.user.id,
            patch={"platform": target_platform, "content_type": content_type},
        )

    from app.domains.orchestration import engine

    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="write_script",
        objective=(
            f"内容ID：{content.id}\n"
            f"目标平台：{target_platform}\n"
            f"内容类型：{content_type}\n"
            f"脚本模式：{script_mode}\n"
            f"形态硬要求：{script_logic.shape_instruction(script_mode)}\n"
            f"为《{content.title}》写一版符合 {target_platform} 与 {script_mode} 的脚本。"
        ),
        project_id=content.project_id,
        content_id=content.id,
        title=f"写脚本：{content.title[:40]}",
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)


@router.post("/contents/{content_id}/generate-platform-copy", status_code=status.HTTP_201_CREATED)
def generate_platform_copy(content_id: uuid.UUID, payload: GeneratePlatformCopyIn, db: DbSession, ctx: WsCtx) -> Any:
    """Workflow D variant: platform-specific publishing copy, approved by a human.

    The output is kept on the succeeded task until a person approves the plan. It is
    never written into the script version, because that would silently reopen review.
    """
    ctx.require("editor")
    content = service.get_content(db, ctx.workspace.id, content_id)
    target_platform = payload.platform or content.platform
    if target_platform not in PLATFORMS:
        raise ValidationFailed("未知平台", details={"platform": target_platform})
    if target_platform != content.platform:
        content.platform = target_platform
        db.commit()
    from app.domains.orchestration import engine

    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="platform_format",
        objective=(
            f"内容ID：{content.id}\n"
            f"目标平台：{target_platform}\n"
            f"为《{content.title}》生成目标平台 {target_platform} 的发布标题、正文、"
            "封面文字、话题词与平台规则提醒。"
        ),
        project_id=content.project_id,
        content_id=content.id,
        title=f"平台格式与发布检查：{content.title[:40]}",
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)


@router.post("/contents/{content_id}/ai-action", status_code=status.HTTP_201_CREATED)
def ai_action(content_id: uuid.UUID, payload: ContentAiActionIn, db: DbSession, ctx: WsCtx) -> Any:
    """Workflow D variant: one allow-listed local edit, approved by a human before it runs."""
    ctx.require("editor")
    content = service.get_content(db, ctx.workspace.id, content_id)
    version = service.current_version(db, content)
    if version is None:
        raise Conflict("内容还没有脚本版本，无法局部优化", details={"content_id": str(content.id)})

    from app.domains.orchestration import engine

    selection_warning = _selection_scope_warning(payload.action, payload.target_section_index, payload.instruction)
    action_label = engine.SCRIPT_ACTION_LABELS[payload.action]
    if payload.action == "rewrite_section":
        index = payload.target_section_index
        sections = (version.content_json or {}).get("script_sections") or []
        if index is None:
            raise ValidationFailed("重写分段时必须指定分段序号", details={"field": "target_section_index"})
        if index >= len(sections):
            raise ValidationFailed(
                "分段序号超出当前脚本范围",
                details={"target_section_index": index, "section_count": len(sections)},
            )
    objective_lines = [
        f"内容ID：{content.id}",
        f"动作：{payload.action}",
        f"版本：v{version.version}",
    ]
    if payload.target_section_index is not None:
        objective_lines.append(f"分段序号：{payload.target_section_index}")
    if payload.instruction:
        objective_lines.append(f"用户要求：{payload.instruction}")
    if selection_warning:
        objective_lines.append(f"范围提示：{selection_warning}")
    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="script_action",
        objective="\n".join(objective_lines),
        project_id=content.project_id,
        title=f"脚本优化（{action_label}）：{content.title[:30]}",
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)


@router.post("/contents/{content_id}/generate-variants", status_code=status.HTTP_201_CREATED)
def generate_variants(content_id: uuid.UUID, payload: GenerateVariantsIn, db: DbSession, ctx: WsCtx) -> Any:
    """Workflow D variant: proposals only — never overwrite the operator's current script."""
    ctx.require("editor")
    content = service.get_content(db, ctx.workspace.id, content_id)
    version = service.current_version(db, content)
    if version is None:
        raise Conflict("内容还没有脚本版本，无法生成变体", details={"content_id": str(content.id)})
    objective_lines = [f"内容ID：{content.id}", f"变体数量：{payload.count}", f"版本：v{version.version}"]
    if payload.instruction:
        objective_lines.append(f"用户要求：{payload.instruction}")

    from app.domains.orchestration import engine

    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="script_variants",
        objective="\n".join(objective_lines),
        project_id=content.project_id,
        title=f"生成脚本变体：{content.title[:40]}",
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)


def _selection_scope_warning(action: str, target_section_index: int | None, instruction: str | None) -> str | None:
    """The API takes a section index, not arbitrary selected text; tell the model the real scope."""
    if action != "rewrite_section" or not instruction:
        return None
    scope = f"脚本第 {target_section_index + 1} 段" if target_section_index is not None else "整份脚本"
    return f"本次改动范围是{scope}，没有任意选中文本；用户要求只是该动作的补充说明。"
