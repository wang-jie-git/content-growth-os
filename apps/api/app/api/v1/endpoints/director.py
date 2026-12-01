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
from app.domains.orchestration import director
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
