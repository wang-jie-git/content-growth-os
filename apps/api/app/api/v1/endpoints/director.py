"""AI Director command center: closed-action plan proposals (ADR-0013)."""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field, model_validator

from app.api.envelopes import Page
from app.api.pagination import Pagination, pagination
from app.core.dependencies import DbSession, WsCtx
from app.core.rate_limit import get_rate_limiter, get_settings
from app.domains.ai_runtime import service as ai_runtime_service
from app.domains.ai_runtime.models import AgentTask, AgentUsageRecord
from app.domains.orchestration import director, engine
from app.domains.orchestration.models import AgentApprovalRequest, AgentTaskPlan, AgentWorkflowVersion
from app.domains.projects.schemas import ApprovalOut, PlanOut

router = APIRouter(prefix="/workspaces/{workspace_id}/director", tags=["director"])


class ProposalIn(BaseModel):
    objective: str = Field(min_length=3, max_length=2000)
    # Deliberately a string, validated by the domain: FastAPI's Literal error shape
    # drops the available-action list that the Command Center needs for recovery.
    action: str = Field(min_length=1, max_length=32)
    project_id: uuid.UUID | None = None
    content_id: uuid.UUID | None = None
    # Explicit opt-in for the single automatic revision round. Never the default.
    auto_revise: bool = False

    @model_validator(mode="after")
    def reject_auto_revise_on_other_actions(self) -> ProposalIn:
        # This is deliberately evaluated before workspace/project dependencies so a
        # client cannot probe unrelated actions with a flag only one action supports.
        if self.auto_revise and self.action != "script_revision_loop":
            raise ValueError("自动返修仅适用于有界返修循环")
        return self


class ActionOut(BaseModel):
    key: str
    label: str
    workflow_key: str
    needs_project: bool
    needs_content: bool


class ProposalOut(BaseModel):
    plan_id: uuid.UUID
    status: str
    workflow_key: str
    workflow_template_version: int
    workflow_template_sha256: str
    detail_url: str
    project_id: uuid.UUID | None
    auto_revision_at: datetime | None
    auto_revision_estimate: Decimal | None


ACTION_LABELS: dict[str, str] = {
    "strategy": "制定内容策略",
    "topics": "生成选题池",
    "script": "生成脚本",
    "production": "生成拍摄方案",
    "growth_review": "增长复盘",
    "diagnose": "内容诊断",
    "knowledge": "沉淀经验",
    "script_review": "审核脚本（人工发起返修计划）",
    "script_revision_loop": "审核并返修（逐轮人工决定）",
    "audience": "受众洞察",
    "calendar": "内容日历提案",
    "experiment": "增长实验设计",
    "experiment_review": "增长实验复盘",
    "visual": "视觉分镜提案",
    "repurpose": "内容改编",
    "platform_format": "平台格式与发布检查",
    "community": "社区反馈洞察",
    "quality_audit": "AI 质量审计",
    "trend_research": "趋势与选题研究",
    "competitor_analysis": "参考账号分析",
    "director_brief": "内容总监工作简报",
    "strategy_quality_review": "内容策略质量复核",
}


@router.get("/actions", response_model=Page[ActionOut])
def list_actions(ctx: WsCtx) -> Page[ActionOut]:
    items = [
        ActionOut(
            key=key,
            label=ACTION_LABELS[key],
            workflow_key=spec.workflow_key,
            needs_project=spec.needs_project,
            needs_content=spec.needs_content,
        )
        for key, spec in director.ACTIONS.items()
    ]
    return Page(items=sorted(items, key=lambda item: item.key), total=len(items))


@router.post("/proposals", response_model=ProposalOut, status_code=status.HTTP_201_CREATED)
def create_proposal(payload: ProposalIn, db: DbSession, ctx: WsCtx) -> ProposalOut:
    ctx.require("editor")
    plan = director.create_proposal(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        action=payload.action,
        objective=payload.objective,
        project_id=payload.project_id,
        content_id=payload.content_id,
        auto_revise=payload.auto_revise,
    )
    template = db.get(AgentWorkflowVersion, plan.workflow_template_id)
    return ProposalOut(
        plan_id=plan.id,
        status=plan.status,
        workflow_key=plan.workflow_key,
        workflow_template_version=template.version if template else 1,
        workflow_template_sha256=plan.workflow_template_sha256 or "",
        # Commands are reviewed in the Director's paginated plan list, including
        # workspace-level briefs that have no project page.
        detail_url=f"/api/v1/workspaces/{ctx.workspace.id}/director/plans/{plan.id}",
        project_id=plan.project_id,
        auto_revision_at=plan.auto_revision_at,
        auto_revision_estimate=plan.auto_revision_estimate,
    )


@router.get("/plans", response_model=Page[PlanOut])
def list_plans(db: DbSession, ctx: WsCtx, page: Pagination = Depends(pagination)) -> Page[PlanOut]:
    total = director.count_proposals(db, ctx.workspace.id)
    rows = director.proposals(db, ctx.workspace.id, limit=page.limit, offset=page.offset)
    return Page(items=[PlanOut.model_validate(p) for p in rows], total=total, next_cursor=page.next_cursor(total))


@router.get("/approvals", response_model=Page[ApprovalOut])
def pending_approvals(db: DbSession, ctx: WsCtx) -> Page[ApprovalOut]:
    from sqlalchemy import select

    rows = list(
        db.scalars(
            select(AgentApprovalRequest)
            .join(AgentTaskPlan, AgentTaskPlan.id == AgentApprovalRequest.plan_id)
            .where(
                AgentApprovalRequest.workspace_id == ctx.workspace.id,
                AgentApprovalRequest.status == "pending",
                AgentApprovalRequest.approval_type == "plan_approval",
                AgentTaskPlan.status == "awaiting_approval",
            )
            .order_by(AgentApprovalRequest.created_at.desc())
            .limit(50)
        )
    )
    return Page(items=[ApprovalOut.model_validate(r) for r in rows], total=len(rows))


# --------------------------------------------------------------------- ADR-0027
class DynamicDraftIn(BaseModel):
    project_id: uuid.UUID
    mode: str = Field(default="auto", pattern="^(auto|content|growth)$")


class DynamicStepOut(BaseModel):
    key: str
    label: str
    purpose: str
    agent_key: str
    task_type: str
    depends_on: list[str]
    preflight: str
    missing_tools: list[str]


class DynamicDraftOut(BaseModel):
    draft_id: str
    project_id: uuid.UUID
    mode: str
    rationale: str
    steps: list[DynamicStepOut]
    next_action: str
    next_action_label: str
    preflight: str
    facts: dict[str, object]
    warnings: list[str]
    read_only: bool = True
    creates_tasks: bool = False


class DynamicProposalIn(BaseModel):
    project_id: uuid.UUID
    draft_id: str = Field(min_length=64, max_length=64)
    objective: str = Field(min_length=3, max_length=2000)
    mode: str = Field(default="auto", pattern="^(auto|content|growth)$")
    include_research: bool = True


class DynamicProposalOut(ProposalOut):
    draft_id: str
    steps: list[str]
    step_details: list[DynamicStepOut]
    preflight: str
    warnings: list[str]


class DynamicNodeIn(BaseModel):
    project_id: uuid.UUID
    draft_id: str = Field(min_length=64, max_length=64)
    step_key: str = Field(min_length=1, max_length=48)
    objective: str = Field(min_length=3, max_length=2000)
    mode: str = Field(default="auto", pattern="^(auto|content|growth)$")
    include_research: bool = True


def _draft_out(
    db: DbSession, workspace_id: uuid.UUID, project_id: uuid.UUID, draft: director.PlanDraft, mode: str
) -> DynamicDraftOut:
    preflight = director._draft_preflight(db, workspace_id, draft.steps)
    checks = {c["key"]: c for c in preflight["checks"]}
    return DynamicDraftOut(
        draft_id=draft.draft_id,
        project_id=project_id,
        mode=mode,
        rationale=draft.rationale,
        steps=[
            DynamicStepOut(
                key=s.key,
                label=director.DYNAMIC_STEP_AGENTS[s.key][2],
                purpose=s.purpose,
                agent_key=director.DYNAMIC_STEP_AGENTS[s.key][0],
                task_type=director.DYNAMIC_STEP_AGENTS[s.key][1],
                depends_on=list(s.depends_on),
                preflight=str(checks[s.key]["status"]),
                missing_tools=list(checks[s.key]["missing_tools"]),
            )
            for s in draft.steps
        ],
        next_action=draft.next_action,
        next_action_label=ACTION_LABELS.get(draft.next_action, draft.next_action),
        preflight=str(preflight["status"]),
        facts=draft.facts,
        warnings=draft.warnings,
    )


@router.post("/dynamic-drafts", response_model=DynamicDraftOut)
def dynamic_draft(payload: DynamicDraftIn, db: DbSession, ctx: WsCtx) -> DynamicDraftOut:
    """Read-only plan derivation; it writes no task, plan or business artifact."""
    # Viewers may inspect the same plan evidence as editors. Creating a proposal is
    # still editor-only; the draft endpoint has no side effects.
    ctx.require("viewer")
    draft = director.build_draft(
        db, workspace_id=ctx.workspace.id, project_id=payload.project_id, version_id="v2", mode=payload.mode
    )
    return _draft_out(db, ctx.workspace.id, payload.project_id, draft, payload.mode)


@router.post("/dynamic-proposals", response_model=DynamicProposalOut, status_code=status.HTTP_201_CREATED)
def create_dynamic_proposal(payload: DynamicProposalIn, db: DbSession, ctx: WsCtx) -> DynamicProposalOut:
    ctx.require("editor")
    plan = director.dynamic_proposal(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        project_id=payload.project_id,
        draft_id_value=payload.draft_id,
        objective=payload.objective,
        mode=payload.mode,
        include_research=payload.include_research,
    )
    template = db.get(AgentWorkflowVersion, plan.workflow_template_id)
    draft = director.build_draft(
        db, workspace_id=ctx.workspace.id, project_id=payload.project_id, version_id="v2", mode=payload.mode
    )
    steps = [n.key for n in engine.plan_nodes(db, plan.id)]
    draft_out = _draft_out(db, ctx.workspace.id, payload.project_id, draft, payload.mode)
    return DynamicProposalOut(
        plan_id=plan.id,
        status=plan.status,
        workflow_key=plan.workflow_key,
        workflow_template_version=template.version if template else 1,
        workflow_template_sha256=plan.workflow_template_sha256 or "",
        detail_url=f"/api/v1/workspaces/{ctx.workspace.id}/director/plans/{plan.id}",
        project_id=plan.project_id,
        auto_revision_at=None,
        auto_revision_estimate=None,
        draft_id=payload.draft_id,
        steps=steps,
        step_details=draft_out.steps,
        preflight=draft_out.preflight,
        warnings=list(plan.warnings),
    )


@router.post("/dynamic-nodes", response_model=DynamicProposalOut, status_code=status.HTTP_201_CREATED)
def create_dynamic_node(payload: DynamicNodeIn, db: DbSession, ctx: WsCtx) -> DynamicProposalOut:
    ctx.require("editor")
    plan, step = director.create_node(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        project_id=payload.project_id,
        draft_id_value=payload.draft_id,
        step_key=payload.step_key,
        objective=payload.objective,
        mode=payload.mode,
        include_research=payload.include_research,
    )
    template = db.get(AgentWorkflowVersion, plan.workflow_template_id)
    draft = director.build_draft(
        db, workspace_id=ctx.workspace.id, project_id=payload.project_id, version_id="v2", mode=payload.mode
    )
    draft_out = _draft_out(db, ctx.workspace.id, payload.project_id, draft, payload.mode)
    detail = next((s for s in draft_out.steps if s.key == step.key), None)
    return DynamicProposalOut(
        plan_id=plan.id,
        status=plan.status,
        workflow_key=plan.workflow_key,
        workflow_template_version=template.version if template else 1,
        workflow_template_sha256=plan.workflow_template_sha256 or "",
        detail_url=f"/api/v1/workspaces/{ctx.workspace.id}/director/plans/{plan.id}",
        project_id=plan.project_id,
        auto_revision_at=None,
        auto_revision_estimate=None,
        draft_id=payload.draft_id,
        steps=[step.key],
        step_details=[detail] if detail else [],
        preflight=detail.preflight if detail else "ready",
        warnings=list(plan.warnings),
    )


# --------------------------------------------------------------------- ADR-0028 Workflow H
class WorkflowHPreviewIn(BaseModel):
    instruction: str = Field(min_length=3, max_length=2000)
    project_id: uuid.UUID | None = None
    content_id: uuid.UUID | None = None


class WorkflowHStepOut(BaseModel):
    key: str
    label: str
    purpose: str
    depends_on: list[str]


class WorkflowHEvidenceOut(BaseModel):
    task_id: uuid.UUID
    status: str
    provider: str | None
    model: str | None
    prompt_tokens: int | None
    completion_tokens: int | None
    cost_usd: float | None


class WorkflowHPreviewOut(BaseModel):
    kind: str
    action: str | None
    action_label: str | None
    dynamic_mode: str | None
    objective: str | None
    reason: str
    missing_fields: list[str]
    project_id: uuid.UUID | None
    content_id: uuid.UUID | None
    draft_id: str | None
    steps: list[WorkflowHStepOut]
    warnings: list[str]
    binding_sha256: str
    content_version_id: uuid.UUID | None = None
    preview_task: WorkflowHEvidenceOut
    creates_business_plan: bool = False
    creates_business_tasks: bool = False
    requires_human_confirmation: bool = True
    requires_plan_approval: bool = True


class WorkflowHActionConfirmIn(BaseModel):
    instruction: str = Field(min_length=3, max_length=2000)
    project_id: uuid.UUID | None = None
    content_id: uuid.UUID | None = None
    binding_sha256: str = Field(min_length=64, max_length=64)
    action: str = Field(min_length=1, max_length=32)
    objective: str = Field(min_length=3, max_length=2000)
    content_version_id: uuid.UUID | None = None


class WorkflowHDynamicConfirmIn(BaseModel):
    instruction: str = Field(min_length=3, max_length=2000)
    project_id: uuid.UUID | None = None
    binding_sha256: str = Field(min_length=64, max_length=64)
    mode: str = Field(pattern="^(auto|content|growth)$")
    objective: str = Field(min_length=3, max_length=2000)
    draft_id: str = Field(min_length=64, max_length=64)
    include_research: bool = True


def _usage_evidence(db: DbSession, task: AgentTask) -> WorkflowHEvidenceOut:
    usage = db.query(AgentUsageRecord).filter(AgentUsageRecord.task_id == task.id).all()
    cost = sum(
        float(row.input_cost_usd or 0) + float(row.output_cost_usd or 0)
        for row in usage
        if row.input_cost_usd is not None or row.output_cost_usd is not None
    )
    return WorkflowHEvidenceOut(
        task_id=task.id,
        status=task.status,
        provider=task.model_provider,
        model=task.model_name,
        prompt_tokens=task.prompt_tokens,
        completion_tokens=task.completion_tokens,
        cost_usd=round(cost, 8) if usage else None,
    )


def _preview_out(preview: director.WorkflowHPreview, task: AgentTask, db: DbSession) -> WorkflowHPreviewOut:
    steps: list[WorkflowHStepOut] = []
    if preview.draft is not None:
        steps = [
            WorkflowHStepOut(
                key=step.key,
                label=director.DYNAMIC_STEP_AGENTS[step.key][2],
                purpose=step.purpose,
                depends_on=list(step.depends_on),
            )
            for step in preview.draft.steps
        ]
    return WorkflowHPreviewOut(
        kind=preview.kind,
        action=preview.action,
        action_label=ACTION_LABELS.get(preview.action, preview.action) if preview.action else None,
        dynamic_mode=preview.dynamic_mode,
        objective=preview.objective,
        reason=preview.reason,
        missing_fields=list(preview.missing_fields),
        project_id=preview.project_id,
        content_id=preview.content_id,
        draft_id=preview.draft.draft_id if preview.draft else None,
        steps=steps,
        warnings=[*preview.model_warnings, *preview.model_assumptions, *(preview.draft.warnings if preview.draft else [])],
        binding_sha256=preview.binding_sha256,
        content_version_id=preview.content_version_id,
        preview_task=_usage_evidence(db, task),
    )


@router.post("/workflow-h-previews", response_model=WorkflowHPreviewOut)
def workflow_h_preview(payload: WorkflowHPreviewIn, db: DbSession, ctx: WsCtx) -> WorkflowHPreviewOut:
    """Parse an instruction through the real task runner; never create a business plan."""
    ctx.require("editor")
    get_rate_limiter().hit(
        scope="ai",
        identity=f"{ctx.workspace.id}:{ctx.user.id}",
        limit=get_settings().rate_limit_ai_per_minute,
    )
    if payload.content_id is not None:
        if payload.project_id is None:
            from app.core.errors import ValidationFailed

            raise ValidationFailed("指定内容时必须同时指定所属项目", details={"missing_fields": ["project_id"]})
        from app.domains.content import service as content_service

        content = content_service.get_content(db, ctx.workspace.id, payload.content_id)
        if content.project_id != payload.project_id:
            from app.core.errors import NotFound

            raise NotFound("内容不属于指定项目")
    if payload.project_id is not None:
        from app.domains.projects import service as project_service

        project_service.get_project(db, ctx.workspace.id, payload.project_id)
    task = ai_runtime_service.create_task(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        task_type="workflow_h_intent",
        input_json={
            "instruction": payload.instruction.strip(),
            "project_id": str(payload.project_id) if payload.project_id else None,
            "content_id": str(payload.content_id) if payload.content_id else None,
        },
        idempotency_key=None,
        project_id=payload.project_id,
        subject_type="workflow_h_preview",
    )
    ai_runtime_service.dispatch(task)
    db.refresh(task)
    if task.status != "succeeded" or not task.output_json:
        from app.core.errors import ValidationFailed

        raise ValidationFailed(
            f"指令解析未成功：{task.error_message or task.error_code or task.status}",
            details={"task_id": str(task.id), "status": task.status},
        )
    preview = director.apply_workflow_h_intent(
        db,
        workspace_id=ctx.workspace.id,
        instruction=payload.instruction,
        output=task.output_json,
        project_id=payload.project_id,
        content_id=payload.content_id,
    )
    binding = preview.binding_sha256
    task.input_json = {**task.input_json, "binding_sha256": binding}
    from app.domains import audit

    audit.record(
        db,
        workspace_id=ctx.workspace.id,
        action="director.workflow_h_previewed",
        entity_type="agent_task",
        entity_id=task.id,
        actor_user_id=ctx.user.id,
        metadata={
            "kind": preview.kind,
            "action": preview.action,
            "dynamic_mode": preview.dynamic_mode,
            "draft_id": preview.draft.draft_id if preview.draft else None,
            "binding_sha256": binding,
            "business_plan_created": False,
        },
    )
    db.commit()
    return _preview_out(preview, task, db)


@router.post("/workflow-h-confirmations/actions", response_model=ProposalOut, status_code=status.HTTP_201_CREATED)
def confirm_workflow_h_action(payload: WorkflowHActionConfirmIn, db: DbSession, ctx: WsCtx) -> ProposalOut:
    """Explicit confirmation of an action preview; still only a pending approval plan."""
    ctx.require("editor")
    director.validate_workflow_h_binding(
        db,
        workspace_id=ctx.workspace.id,
        instruction=payload.instruction,
        project_id=payload.project_id,
        content_id=payload.content_id,
        action=payload.action,
        dynamic_mode=None,
        draft_id=None,
        objective=payload.objective,
        binding_sha256=payload.binding_sha256,
        content_version_id=payload.content_version_id,
    )
    if payload.content_id is not None and payload.content_version_id is None:
        from app.core.errors import ValidationFailed

        raise ValidationFailed("内容动作确认缺少预览时的脚本版本", details={"missing_fields": ["content_version_id"]})
    if payload.content_id is not None:
        from app.domains.content import service as content_service

        content = content_service.get_content(db, ctx.workspace.id, payload.content_id)
        if content.current_version_id != payload.content_version_id:
            from app.core.errors import Conflict

            raise Conflict("内容脚本版本已变化，请重新解析预览后再确认")
    plan = director.create_proposal(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        action=payload.action,
        objective=payload.objective,
        project_id=payload.project_id,
        content_id=payload.content_id,
    )
    template = db.get(AgentWorkflowVersion, plan.workflow_template_id)
    return ProposalOut(
        plan_id=plan.id,
        status=plan.status,
        workflow_key=plan.workflow_key,
        workflow_template_version=template.version if template else 1,
        workflow_template_sha256=plan.workflow_template_sha256 or "",
        detail_url=f"/api/v1/workspaces/{ctx.workspace.id}/director/plans/{plan.id}",
        project_id=plan.project_id,
        auto_revision_at=None,
        auto_revision_estimate=None,
    )


@router.post("/workflow-h-confirmations/dynamic", response_model=DynamicProposalOut, status_code=status.HTTP_201_CREATED)
def confirm_workflow_h_dynamic(payload: WorkflowHDynamicConfirmIn, db: DbSession, ctx: WsCtx) -> DynamicProposalOut:
    """Explicit confirmation of a dynamic preview; topology remains server-derived and stale-safe."""
    ctx.require("editor")
    if payload.project_id is None:
        from app.core.errors import ValidationFailed

        raise ValidationFailed("动态草案需要显式选择项目", details={"missing_fields": ["project_id"]})
    director.validate_workflow_h_binding(
        db,
        workspace_id=ctx.workspace.id,
        instruction=payload.instruction,
        project_id=payload.project_id,
        content_id=None,
        action=None,
        dynamic_mode=payload.mode,
        draft_id=payload.draft_id,
        objective=payload.objective,
        binding_sha256=payload.binding_sha256,
    )
    plan = director.dynamic_proposal(
        db,
        workspace_id=ctx.workspace.id,
        user_id=ctx.user.id,
        project_id=payload.project_id,
        draft_id_value=payload.draft_id,
        objective=payload.objective,
        mode=payload.mode,
        include_research=payload.include_research,
    )
    template = db.get(AgentWorkflowVersion, plan.workflow_template_id)
    draft = director.build_draft(
        db, workspace_id=ctx.workspace.id, project_id=payload.project_id, version_id="v2", mode=payload.mode
    )
    draft_out = _draft_out(db, ctx.workspace.id, payload.project_id, draft, payload.mode)
    steps = [n.key for n in engine.plan_nodes(db, plan.id)]
    return DynamicProposalOut(
        plan_id=plan.id,
        status=plan.status,
        workflow_key=plan.workflow_key,
        workflow_template_version=template.version if template else 1,
        workflow_template_sha256=plan.workflow_template_sha256 or "",
        detail_url=f"/api/v1/workspaces/{ctx.workspace.id}/director/plans/{plan.id}",
        project_id=plan.project_id,
        auto_revision_at=None,
        auto_revision_estimate=None,
        draft_id=payload.draft_id,
        steps=steps,
        step_details=draft_out.steps,
        preflight=draft_out.preflight,
        warnings=list(plan.warnings),
    )
