"""Project, strategy, pillar and plan endpoints.

Routes stay thin: validation → service call → response model. Every business rule
(approval invariants, checks, state transitions) lives in the domain services.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, status

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.domains.brands import service as brand_service
from app.domains.brands.models import Brand
from app.domains.orchestration import engine
from app.domains.orchestration.models import AgentApprovalRequest
from app.domains.projects import service
from app.domains.projects.schemas import (
    ApprovalOut,
    ApproveIn,
    GenerateStrategyIn,
    LoopSummaryOut,
    NodeOut,
    PillarCreate,
    PillarOut,
    PillarPatch,
    PlanDetailOut,
    PlanOut,
    ProjectCreate,
    ProjectDetailOut,
    ProjectOut,
    ProjectPatch,
    ProjectStatusIn,
    RevisionRequestIn,
    RevisionSuggestionOut,
    StrategyOut,
    StrategyUpdate,
)

router = APIRouter(prefix="/workspaces/{workspace_id}", tags=["projects"])


# ------------------------------------------------------------------ projects
@router.get("/projects", response_model=Page[ProjectOut])
def list_projects(
    db: DbSession, ctx: WsCtx, page: Pagination = Depends(pagination), brand_id: uuid.UUID | None = None
) -> Page[ProjectOut]:
    items = service.list_projects(db, ctx.workspace.id, brand_id, limit=page.limit, offset=page.offset)
    total = service.count_projects(db, ctx.workspace.id, brand_id)
    return Page(items=[ProjectOut.model_validate(p) for p in items], total=total, next_cursor=page.next_cursor(total))


@router.post("/projects", response_model=ProjectOut, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: DbSession, ctx: WsCtx) -> ProjectOut:
    ctx.require("editor")
    project = service.create_project(db, workspace_id=ctx.workspace.id, user_id=ctx.user.id, data=payload.model_dump())
    return ProjectOut.model_validate(project)


@router.get("/projects/{project_id}", response_model=ProjectDetailOut)
def get_project(project_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> ProjectDetailOut:
    project = service.get_project(db, ctx.workspace.id, project_id)
    brand = db.get(Brand, project.brand_id)
    current = service.current_strategy(db, project_id)
    latest = service.latest_strategy(db, project_id)
    dna = brand_service.current_profile(db, project.brand_id)
    return ProjectDetailOut(
        project=ProjectOut.model_validate(project),
        brand_name=brand.name if brand else "（品牌已删除）",
        brand_dna_version=dna.version if dna else None,
        current_strategy=StrategyOut.model_validate(current) if current else None,
        latest_strategy=StrategyOut.model_validate(latest) if latest else None,
        strategies_count=service.count_strategies(db, ctx.workspace.id, project_id),
        pillars_count=service.count_pillars(db, ctx.workspace.id, project_id),
    )


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def patch_project(project_id: uuid.UUID, payload: ProjectPatch, db: DbSession, ctx: WsCtx) -> ProjectOut:
    ctx.require("editor")
    project = service.patch_project(
        db,
        workspace_id=ctx.workspace.id,
        project_id=project_id,
        user_id=ctx.user.id,
        patch=payload.model_dump(exclude_unset=True),
    )
    return ProjectOut.model_validate(project)


@router.post("/projects/{project_id}/status", response_model=ProjectOut)
def change_status(project_id: uuid.UUID, payload: ProjectStatusIn, db: DbSession, ctx: WsCtx) -> ProjectOut:
    ctx.require("editor")
    project = service.change_status(
        db, workspace_id=ctx.workspace.id, project_id=project_id, user_id=ctx.user.id, target=payload.status
    )
    return ProjectOut.model_validate(project)


# ------------------------------------------------------------------ strategy
@router.get("/projects/{project_id}/strategies", response_model=Page[StrategyOut])
def list_strategies(
    project_id: uuid.UUID, db: DbSession, ctx: WsCtx, page: Pagination = Depends(pagination)
) -> Page[StrategyOut]:
    items = service.list_strategies(db, ctx.workspace.id, project_id, limit=page.limit, offset=page.offset)
    total = service.count_strategies(db, ctx.workspace.id, project_id)
    return Page(items=[StrategyOut.model_validate(s) for s in items], total=total, next_cursor=page.next_cursor(total))


@router.post("/projects/{project_id}/strategies", response_model=StrategyOut, status_code=status.HTTP_201_CREATED)
def create_strategy(project_id: uuid.UUID, payload: StrategyUpdate, db: DbSession, ctx: WsCtx) -> StrategyOut:
    ctx.require("editor")
    strategy = service.create_strategy(
        db, workspace_id=ctx.workspace.id, project_id=project_id, user_id=ctx.user.id, strategy_json=payload.strategy_json
    )
    return StrategyOut.model_validate(strategy)


@router.patch("/projects/{project_id}/strategies/{strategy_id}", response_model=StrategyOut)
def update_strategy(
    project_id: uuid.UUID, strategy_id: uuid.UUID, payload: StrategyUpdate, db: DbSession, ctx: WsCtx
) -> StrategyOut:
    ctx.require("editor")
    strategy = service.update_strategy_draft(
        db,
        workspace_id=ctx.workspace.id,
        project_id=project_id,
        strategy_id=strategy_id,
        user_id=ctx.user.id,
        strategy_json=payload.strategy_json,
        expected_revision=payload.expected_revision,
    )
    return StrategyOut.model_validate(strategy)


@router.post("/projects/{project_id}/strategies/{strategy_id}/approve", response_model=StrategyOut)
def approve_strategy(project_id: uuid.UUID, strategy_id: uuid.UUID, payload: ApproveIn, db: DbSession, ctx: WsCtx) -> StrategyOut:
    ctx.require("admin")
    strategy = service.approve_strategy(
        db,
        workspace_id=ctx.workspace.id,
        project_id=project_id,
        strategy_id=strategy_id,
        user_id=ctx.user.id,
        override_reason=payload.override_reason,
    )
    return StrategyOut.model_validate(strategy)


# ------------------------------------------------------------------ pillars
@router.get("/projects/{project_id}/pillars", response_model=Page[PillarOut])
def list_pillars(
    project_id: uuid.UUID,
    db: DbSession,
    ctx: WsCtx,
    page: Pagination = Depends(pagination),
    include_archived: bool = False,
) -> Page[PillarOut]:
    items = service.list_pillars(
        db, ctx.workspace.id, project_id, include_archived, limit=page.limit, offset=page.offset
    )
    total = service.count_pillars(db, ctx.workspace.id, project_id, include_archived)
    return Page(items=[PillarOut.model_validate(p) for p in items], total=total, next_cursor=page.next_cursor(total))


@router.post("/projects/{project_id}/pillars", response_model=PillarOut, status_code=status.HTTP_201_CREATED)
def create_pillar(project_id: uuid.UUID, payload: PillarCreate, db: DbSession, ctx: WsCtx) -> PillarOut:
    ctx.require("editor")
    pillar = service.create_pillar(
        db, workspace_id=ctx.workspace.id, project_id=project_id, user_id=ctx.user.id, data=payload.model_dump()
    )
    return PillarOut.model_validate(pillar)


@router.patch("/pillars/{pillar_id}", response_model=PillarOut)
def patch_pillar(pillar_id: uuid.UUID, payload: PillarPatch, db: DbSession, ctx: WsCtx) -> PillarOut:
    ctx.require("editor")
    pillar = service.update_pillar(
        db, workspace_id=ctx.workspace.id, pillar_id=pillar_id, user_id=ctx.user.id, patch=payload.model_dump(exclude_unset=True)
    )
    return PillarOut.model_validate(pillar)


# ------------------------------------------------------------------ plan
@router.post("/projects/{project_id}/strategy/plan", response_model=PlanDetailOut, status_code=status.HTTP_201_CREATED)
def create_strategy_plan(project_id: uuid.UUID, payload: GenerateStrategyIn, db: DbSession, ctx: WsCtx) -> PlanDetailOut:
    ctx.require("editor")
    project = service.get_project(db, ctx.workspace.id, project_id)
    dna = brand_service.current_profile(db, project.brand_id)
    from app.core.errors import Conflict

    if dna is None:
        raise Conflict("该项目的品牌还没有已批准的 Brand DNA，先生成并批准品牌 DNA 再制定策略")
    objective = payload.instruction or f"{project.name}：把品牌 DNA 落成 {project.primary_platform} 上可执行的内容策略"
    plan = engine.create_plan(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        workflow_key="build_strategy",
        objective=objective,
        project_id=project_id,
        title=f"内容策略：{project.name}",
    )
    return _plan_detail(db, ctx.workspace.id, plan.id)


@router.get("/plans/{plan_id}", response_model=PlanDetailOut)
def get_plan(plan_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> PlanDetailOut:
    return _plan_detail(db, ctx.workspace.id, plan_id)


@router.post("/plans/{plan_id}/approve", response_model=PlanDetailOut)
def approve_plan(plan_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> PlanDetailOut:
    ctx.require("editor")
    engine.approve_plan(db, workspace_id=ctx.workspace.id, plan_id=plan_id, user_id=ctx.user.id)
    engine.advance(db, workspace_id=ctx.workspace.id, plan_id=plan_id)
    return _plan_detail(db, ctx.workspace.id, plan_id)


@router.post("/plans/{plan_id}/resume", response_model=PlanDetailOut)
def resume_plan(plan_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> PlanDetailOut:
    """Continue a plan after a human decision or a step retry."""
    ctx.require("editor")
    engine.advance(db, workspace_id=ctx.workspace.id, plan_id=plan_id)
    return _plan_detail(db, ctx.workspace.id, plan_id)


@router.post("/plans/{plan_id}/cancel", response_model=PlanDetailOut)
def cancel_plan(plan_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> PlanDetailOut:
    ctx.require("editor")
    engine.cancel_plan(db, workspace_id=ctx.workspace.id, plan_id=plan_id, user_id=ctx.user.id)
    return _plan_detail(db, ctx.workspace.id, plan_id)


@router.post("/plans/{plan_id}/revisions", response_model=PlanDetailOut)
def create_plan_revision(
    plan_id: uuid.UUID, payload: RevisionRequestIn, db: DbSession, ctx: WsCtx
) -> PlanDetailOut:
    """Human-approved repair round for an audited script plan.

    Only an explicit ``revise`` verdict on a finished plan can create the node. The
    model response becomes a new draft version; it never approves or publishes.
    """
    ctx.require("editor")
    outcome = engine.create_revision(
        db, workspace_id=ctx.workspace.id, plan_id=plan_id, user_id=ctx.user.id, note=payload.note
    )
    if outcome == "executed":
        # The inline runner commits from its own session. End this request's read
        # transaction and force a fresh load; ``expire_all`` alone is insufficient
        # because the request session would keep its pre-execution snapshot.
        db.rollback()
        db.expire_all()
    return _plan_detail(db, ctx.workspace.id, plan_id)


@router.get("/projects/{project_id}/plans", response_model=Page[PlanOut])
def list_plans(project_id: uuid.UUID, db: DbSession, ctx: WsCtx) -> Page[PlanOut]:
    service.get_project(db, ctx.workspace.id, project_id)
    from sqlalchemy import select

    from app.domains.orchestration.models import AgentTaskPlan

    plans = list(
        db.scalars(
            select(AgentTaskPlan)
            .where(AgentTaskPlan.project_id == project_id, AgentTaskPlan.workspace_id == ctx.workspace.id)
            .order_by(AgentTaskPlan.created_at.desc())
        )
    )
    return Page(items=[PlanOut.model_validate(p) for p in plans], total=len(plans))


@router.get("/approvals", response_model=Page[ApprovalOut])
def list_approvals(db: DbSession, ctx: WsCtx, status_filter: str | None = None) -> Page[ApprovalOut]:
    from sqlalchemy import select

    stmt = select(AgentApprovalRequest).where(AgentApprovalRequest.workspace_id == ctx.workspace.id)
    if status_filter:
        stmt = stmt.where(AgentApprovalRequest.status == status_filter)
    rows = list(db.scalars(stmt.order_by(AgentApprovalRequest.created_at.desc()).limit(50)))
    return Page(items=[ApprovalOut.model_validate(r) for r in rows], total=len(rows))


def _plan_detail(db: DbSession, workspace_id: uuid.UUID, plan_id: uuid.UUID) -> PlanDetailOut:
    engine.reconcile_stale_plans(db, workspace_id)
    plan = engine.get_plan(db, workspace_id, plan_id)
    nodes = engine.plan_nodes(db, plan_id)
    from sqlalchemy import select

    approvals = list(
        db.scalars(
            select(AgentApprovalRequest).where(AgentApprovalRequest.plan_id == plan_id).order_by(AgentApprovalRequest.created_at)
        )
    )
    workflow_template = None
    if plan.workflow_template_id is not None:
        row = engine.get_workflow_version(db, workspace_id, plan.workflow_template_id)
        engine._verify_template_binding(row, plan.workflow_template_sha256)
        workflow_template = {
            "id": row.id,
            "workflow_key": row.workflow_key,
            "version": row.version,
            "content_sha256": row.content_sha256,
            "source": row.source,
        }
    suggestion = engine.plan_revision_suggestion(db, workspace_id, plan_id)
    return PlanDetailOut(
        plan=PlanOut.model_validate(plan),
        nodes=[
            NodeOut(
                id=n.id,
                key=n.key,
                label=n.label,
                agent_key=n.agent_key,
                task_type=n.task_type,
                depends_on=n.depends_on,
                status=n.status,
                task_id=n.task_id,
                error_message=n.error_message,
                skipped_reason=n.skipped_reason,
                output_json=n.output_json,
            )
            for n in nodes
        ],
        approvals=[ApprovalOut.model_validate(a) for a in approvals],
        workflow_template=workflow_template,
        revision_suggestion=_revision_suggestion_out(suggestion) if suggestion is not None else None,
    )


def _revision_suggestion_out(data: dict) -> RevisionSuggestionOut:
    payload = dict(data)
    loop = payload.pop("loop", None)
    return RevisionSuggestionOut(**payload, loop=LoopSummaryOut(**loop) if loop else None)
