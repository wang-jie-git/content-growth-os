"""AI Task Center + Agent Registry + Tool Registry endpoints (blueprint §8 / §27.7)."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Body, Header, Query, status
from pydantic import BaseModel, ConfigDict, Field

from app.ai.agent_registry import AGENTS
from app.ai.schemas.base import to_json_schema
from app.ai.tool_registry import TOOLS
from app.api.envelopes import AiTaskAccepted, Page
from app.api.pagination import Pagination
from app.core.dependencies import DbSession, WsCtx
from app.core.rate_limit import get_rate_limiter, get_settings
from app.domains.ai_runtime import service, usage_service

router = APIRouter(tags=["ai"])


# ---------------------------------------------------------------- schemas
class TaskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    task_type: str
    agent_key: str
    agent_version: str
    prompt_version: str
    status: str
    input_json: dict[str, Any]
    output_json: dict[str, Any] | None
    artifact_type: str | None
    model_provider: str | None
    model_name: str | None
    attempts: int
    max_attempts: int
    error_code: str | None
    error_message: str | None
    warnings: list[str]
    duration_ms: int | None
    prompt_tokens: int | None
    completion_tokens: int | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    attempt: int
    status: str
    context_snapshot: dict[str, Any] | None
    output_json: dict[str, Any] | None
    error_json: dict[str, Any] | None
    validation_repair_attempted: bool
    duration_ms: int | None
    started_at: datetime | None
    finished_at: datetime | None


class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    event_type: str
    payload: dict[str, Any]
    created_at: datetime


class UsageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    provider: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    latency_ms: int | None
    request_id: str | None
    model_tier: str | None = None
    agent_key: str | None = None
    input_cost_usd: float | None = None
    output_cost_usd: float | None = None
    created_at: datetime


class UsageBucketOut(BaseModel):
    key: str
    calls: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    input_cost_usd: float
    output_cost_usd: float
    cost_usd: float
    unpriced_calls: int
    avg_latency_ms: int | None


class UsageTotalOut(BaseModel):
    calls: int
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    unpriced_calls: int


class UsageSummaryOut(BaseModel):
    group_by: str
    since: datetime | None
    buckets: list[UsageBucketOut]
    total: UsageTotalOut
    priced_calls: int
    cost_complete: bool


class TaskCreateRequest(BaseModel):
    task_type: str = Field(max_length=64)
    input: dict[str, Any] = Field(default_factory=dict)
    project_id: uuid.UUID | None = None


class AgentOut(BaseModel):
    agent_key: str
    name: str
    description: str
    category: str
    version: str
    task_types: list[str]
    artifact_type: str
    allowed_tools: list[str]
    human_review_policy: str
    default_max_tokens: int
    default_timeout_seconds: int
    enabled: bool = True


class AgentEnabledIn(BaseModel):
    enabled: bool


class AgentEnabledOut(BaseModel):
    agent_key: str
    enabled: bool


class ToolOut(BaseModel):
    tool_key: str
    name: str
    description: str
    category: str
    risk: str
    version: str


# ---------------------------------------------------------------- tasks
@router.post(
    "/workspaces/{workspace_id}/ai-tasks",
    response_model=AiTaskAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
def create_task(
    payload: TaskCreateRequest,
    db: DbSession,
    ctx: WsCtx,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> AiTaskAccepted:
    ctx.require("editor")
    get_rate_limiter().hit(
        scope="ai",
        identity=f"{ctx.workspace.id}:{ctx.user.id}",
        limit=get_settings().rate_limit_ai_per_minute,
    )
    task = service.create_task(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        task_type=payload.task_type,
        input_json=payload.input,
        idempotency_key=idempotency_key,
        project_id=payload.project_id,
    )
    service.dispatch(task)
    db.refresh(task)
    return AiTaskAccepted(
        task_id=str(task.id),
        status=task.status,
        poll_url=f"/api/v1/workspaces/{ctx.workspace.id}/ai-tasks/{task.id}",
    )


@router.get("/workspaces/{workspace_id}/ai-tasks", response_model=Page[TaskOut])
def list_tasks(
    db: DbSession,
    ctx: WsCtx,
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    agent_key: str | None = None,
    task_type: Annotated[str | None, Query(max_length=64)] = None,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> Page[TaskOut]:
    items, total = service.list_tasks(
        db,
        workspace_id=ctx.workspace.id,
        status=status_filter,
        agent_key=agent_key,
        task_type=task_type,
        limit=limit,
        offset=offset,
    )
    return Page(
        items=[TaskOut.model_validate(t) for t in items], total=total, next_cursor=Pagination(limit, offset).next_cursor(total)
    )


@router.get("/workspaces/{workspace_id}/ai-tasks/stats")
def task_stats(db: DbSession, ctx: WsCtx) -> dict[str, Any]:
    return {"statuses": service.task_stats(db, ctx.workspace.id)}


@router.get("/workspaces/{workspace_id}/ai-usage", response_model=UsageSummaryOut)
def usage_summary(
    db: DbSession,
    ctx: WsCtx,
    days: Annotated[int, Query(ge=1, le=365)] = 30,
    group_by: Annotated[str, Query(pattern="^(model|agent)$")] = "model",
) -> UsageSummaryOut:
    since = datetime.now(UTC) - timedelta(days=days)
    data = usage_service.summary(db, workspace_id=ctx.workspace.id, since=since, group_by=group_by)
    return UsageSummaryOut.model_validate(data)


@router.get("/workspaces/{workspace_id}/ai-tasks/{task_id}", response_model=TaskOut)
def get_task(task_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> TaskOut:
    return TaskOut.model_validate(service.get_task(db, ctx.workspace.id, task_id))


@router.get("/workspaces/{workspace_id}/ai-tasks/{task_id}/runs", response_model=Page[RunOut])
def get_runs(task_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Page[RunOut]:
    runs = service.get_runs(db, ctx.workspace.id, task_id)
    return Page(items=[RunOut.model_validate(r) for r in runs], total=len(runs))


@router.get("/workspaces/{workspace_id}/ai-tasks/{task_id}/events", response_model=Page[EventOut])
def get_events(task_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Page[EventOut]:
    events = service.get_events(db, ctx.workspace.id, task_id)
    return Page(items=[EventOut.model_validate(e) for e in events], total=len(events))


@router.get("/workspaces/{workspace_id}/ai-tasks/{task_id}/usage", response_model=Page[UsageOut])
def get_usage(task_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Page[UsageOut]:
    rows = service.get_usage(db, ctx.workspace.id, task_id)
    return Page(items=[UsageOut.model_validate(r) for r in rows], total=len(rows))


@router.post("/workspaces/{workspace_id}/ai-tasks/{task_id}/retry", response_model=AiTaskAccepted)
def retry_task(task_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> AiTaskAccepted:
    ctx.require("editor")
    task = service.retry(db, workspace_id=ctx.workspace.id, task_id=task_id, user_id=ctx.user.id)
    service.dispatch(task)
    db.refresh(task)
    return AiTaskAccepted(
        task_id=str(task.id),
        status=task.status,
        poll_url=f"/api/v1/workspaces/{ctx.workspace.id}/ai-tasks/{task.id}",
    )


@router.post("/workspaces/{workspace_id}/ai-tasks/{task_id}/cancel", response_model=TaskOut)
def cancel_task(task_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> TaskOut:
    ctx.require("editor")
    task = service.request_cancel(db, workspace_id=ctx.workspace.id, task_id=task_id, user_id=ctx.user.id)
    return TaskOut.model_validate(task)


# ---------------------------------------------------------------- registry
@router.get("/workspaces/{workspace_id}/agents", response_model=Page[AgentOut])
def list_agents(db: DbSession, ctx: WsCtx) -> Page[AgentOut]:
    # A missing override means the registry default (enabled); only an explicit
    # disabled definition removes an Agent from the enabled set.
    disabled_agents = service.disabled_agent_keys(db, ctx.workspace.id)
    items = [
        AgentOut(
            agent_key=spec.key,
            name=spec.name,
            description=spec.description,
            category=spec.category,
            version=spec.version,
            task_types=list(spec.task_types),
            artifact_type=spec.artifact_type,
            allowed_tools=list(spec.allowed_tools),
            human_review_policy=spec.human_review_policy,
            default_max_tokens=spec.max_tokens,
            default_timeout_seconds=spec.timeout_seconds,
            enabled=spec.key in AGENTS and spec.key not in disabled_agents,
        )
        for spec in AGENTS.values()
    ]
    return Page(items=items, total=len(items))


@router.patch("/workspaces/{workspace_id}/agents/{agent_key}/enabled", response_model=AgentEnabledOut)
def set_agent_enabled(
    agent_key: str, payload: AgentEnabledIn, db: DbSession, ctx: WsCtx
) -> AgentEnabledOut:
    ctx.require("admin")
    enabled = service.set_agent_enabled(
        db, workspace_id=ctx.workspace.id, agent_key=agent_key, user_id=ctx.user.id, enabled=payload.enabled
    )
    return AgentEnabledOut(agent_key=agent_key, enabled=enabled)


@router.get("/workspaces/{workspace_id}/agents/{agent_key}/schema")
def agent_schema(agent_key: str, ctx: WsCtx) -> dict[str, Any]:
    spec = AGENTS.get(agent_key)
    if spec is None:
        from app.core.errors import NotFound

        raise NotFound(f"未知 Agent：{agent_key}")
    return {"agent_key": agent_key, "json_schema": to_json_schema(spec.output_schema)}


@router.get("/workspaces/{workspace_id}/tools", response_model=Page[ToolOut])
def list_tools(ctx: WsCtx) -> Page[ToolOut]:
    items = [
        ToolOut(
            tool_key=t.key,
            name=t.name,
            description=t.description,
            category=t.category,
            risk=t.risk,
            version=t.version,
        )
        for t in TOOLS.values()
    ]
    return Page(items=items, total=len(items))


@router.post("/workspaces/{workspace_id}/tools/{tool_key}/policy-check")
def tool_policy_check(
    tool_key: str,
    ctx: WsCtx,
    db: DbSession,
    agent_key: Annotated[str, Body(embed=True)],
) -> dict[str, Any]:
    """Explain (without executing) whether an agent may call a tool."""
    from app.ai.tool_registry import ToolGate
    from app.core.errors import AgentToolDenied

    spec = AGENTS.get(agent_key)
    if spec is None:
        return {"allowed": False, "reason": "unknown_agent"}
    try:
        ToolGate(db).check(agent_key=agent_key, allowed_tools=spec.allowed_tools, tool_key=tool_key)
        return {"allowed": True, "reason": "ok"}
    except AgentToolDenied as exc:
        return {"allowed": False, "reason": exc.message}
