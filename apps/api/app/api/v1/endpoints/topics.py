"""Topic Center endpoints — pool, generation (workflow C), selection, conversion."""

from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Depends, status

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.domains.brands import service as brand_service
from app.domains.projects import service as project_service
from app.domains.topics import scoring, service
from app.domains.topics.schemas import (
    BatchOut,
    GenerateTopicsIn,
    TopicCreate,
    TopicOut,
    TopicPatch,
    TopicStats,
    TopicStatusIn,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["topics"])


def _topic_out(topic: Any) -> TopicOut:
    payload = TopicOut.model_validate(topic)
    payload.score = service.project_score(topic)
    return payload


@router.get("/topics", response_model=Page[TopicOut])
def list_topics(
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    project_id: uuid.UUID | None = None,
    status_filter: str | None = None,
    pillar_id: uuid.UUID | None = None,
    sort: str = "score",
    desc: bool = True,
) -> Page[TopicOut]:
    # 蓝图 §9：limit 默认 20、最大 100。此前该接口忽略 limit 直接返回全量，
    # 数据量小时看不出来，项目累积几百条选题时会一次全拉。
    items = service.list_topics(
        db,
        ctx.workspace.id,
        project_id=project_id,
        status=status_filter,
        pillar_id=pillar_id,
        sort=sort,
        desc=desc,
        limit=page.offset + page.limit,
    )
    window = page.slice(items)
    # total 必须是筛选后的真实条数，不是本页条数——否则前端分页器只显示一页。
    total = service.count_topics(db, ctx.workspace.id, project_id=project_id, status=status_filter, pillar_id=pillar_id)
    return Page(items=[_topic_out(t) for t in window], total=total, next_cursor=page.next_cursor(total))


@router.post("/projects/{project_id}/topics", response_model=TopicOut, status_code=status.HTTP_201_CREATED)
def create_topic(project_id: uuid.UUID, payload: TopicCreate, db: DbSession, ctx: WsCtx) -> TopicOut:
    ctx.require("editor")
    topic = service.create_topic(
        db, workspace_id=ctx.workspace.id, project_id=project_id, user_id=ctx.user.id, data=payload.model_dump()
    )
    return _topic_out(topic)


@router.get("/topics/{topic_id}", response_model=TopicOut)
def get_topic(topic_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> TopicOut:
    return _topic_out(service.get_topic(db, ctx.workspace.id, topic_id))


@router.patch("/topics/{topic_id}", response_model=TopicOut)
def patch_topic(topic_id: uuid.UUID, payload: TopicPatch, db: DbSession, ctx: WsCtx) -> TopicOut:
    ctx.require("editor")
    topic = service.patch_topic(
        db, workspace_id=ctx.workspace.id, topic_id=topic_id, user_id=ctx.user.id, patch=payload.model_dump(exclude_unset=True)
    )
    return _topic_out(topic)


@router.post("/topics/{topic_id}/status", response_model=TopicOut)
def change_status(topic_id: uuid.UUID, payload: TopicStatusIn, db: DbSession, ctx: WsCtx) -> TopicOut:
    ctx.require("editor")
    topic = service.change_status(
        db, workspace_id=ctx.workspace.id, topic_id=topic_id, user_id=ctx.user.id, target=payload.status
    )
    return _topic_out(topic)


@router.post("/topics/{topic_id}/convert", response_model=TopicOut)
def convert_topic(topic_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> TopicOut:
    ctx.require("editor")
    return _topic_out(service.to_content(db, workspace_id=ctx.workspace.id, topic_id=topic_id, user_id=ctx.user.id))


@router.get("/projects/{project_id}/topics/stats", response_model=TopicStats)
def topic_stats(project_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> TopicStats:
    return TopicStats(**service.topic_stats(db, ctx.workspace.id, project_id))


# ------------------------------------------------------------------ generate
@router.post("/projects/{project_id}/topics/generate-plan", status_code=status.HTTP_201_CREATED)
def create_topic_plan(project_id: uuid.UUID, payload: GenerateTopicsIn, db: DbSession, ctx: WsCtx) -> Any:
    """Workflow C: research (optional) → topic generation. Requires an approved strategy."""
    ctx.require("editor")
    project = project_service.get_project(db, ctx.workspace.id, project_id)
    dna = brand_service.current_profile(db, project.brand_id)
    from app.core.errors import Conflict

    if dna is None:
        raise Conflict("该项目的品牌还没有已批准的 Brand DNA")
    plan = service.plan_topic_batch(
        db,
        workspace_id=ctx.workspace.id,
        project_id=project_id,
        user_id=ctx.user.id,
        count=payload.count,
        instruction=payload.instruction,
    )
    from app.api.v1.endpoints.projects import _plan_detail

    return _plan_detail(db, ctx.workspace.id, plan.id)


@router.get("/projects/{project_id}/topic-batches", response_model=Page[BatchOut])
def list_batches(project_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Page[BatchOut]:
    items = service.list_batches(db, ctx.workspace.id, project_id)
    return Page(items=[BatchOut.model_validate(b) for b in items], total=len(items))


@router.get("/topic-batches/{batch_id}/diversity")
def batch_diversity(batch_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> dict[str, Any]:
    return service.batch_diversity(db, ctx.workspace.id, batch_id)


@router.get("/topics/{topic_id}/similar")
def similar_topics(topic_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> dict[str, Any]:
    """Explain duplicate flags with the actual similarity numbers."""
    topic = service.get_topic(db, ctx.workspace.id, topic_id)
    peers = service.list_topics(db, ctx.workspace.id, project_id=topic.project_id)
    threshold = scoring.DUPLICATE_THRESHOLD
    scored = [
        {
            "id": str(p.id),
            "title": p.title,
            "similarity": scoring.similarity(f"{topic.title} {topic.premise}", f"{p.title} {p.premise}"),
        }
        for p in peers
        if p.id != topic.id
    ]
    scored.sort(key=lambda x: x["similarity"], reverse=True)
    return {
        "threshold": threshold,
        "candidates": scored[:5],
        "is_duplicate": bool(scored and scored[0]["similarity"] >= threshold),
    }
