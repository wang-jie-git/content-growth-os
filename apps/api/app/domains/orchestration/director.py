"""Controlled AI Director proposals (ADR-0013).

The Director chooses among registered workflows; it never invents topology. A proposal
is a normal ``awaiting_approval`` plan, so approval, execution and cancellation keep
using the existing plan gates and audit trail.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import BudgetExceeded, Conflict, NotFound, ValidationFailed
from app.domains import audit
from app.domains.content import service as content_service
from app.domains.orchestration import engine
from app.domains.orchestration.models import AgentTaskPlan
from app.domains.projects import service as project_service

DirectorAction = Literal[
    "strategy",
    "topics",
    "script",
    "production",
    "growth_review",
    "diagnose",
    "knowledge",
    "script_review",
    "script_revision_loop",
    "audience",
    "calendar",
    "experiment",
    "experiment_review",
    "visual",
    "repurpose",
    "platform_format",
    "community",
    "quality_audit",
    "trend_research",
    "competitor_analysis",
    "director_brief",
    "strategy_quality_review",
]


@dataclass(frozen=True)
class ActionSpec:
    workflow_key: str
    needs_project: bool = True
    needs_content: bool = False


ACTIONS: dict[str, ActionSpec] = {
    "strategy": ActionSpec("build_strategy"),
    "topics": ActionSpec("generate_topics"),
    "script": ActionSpec("write_script"),
    "production": ActionSpec("build_production_plan"),
    "growth_review": ActionSpec("growth_review"),
    "diagnose": ActionSpec("diagnose"),
    "knowledge": ActionSpec("extract_knowledge"),
    "script_review": ActionSpec("script_revision", needs_content=True),
    "script_revision_loop": ActionSpec("script_revision_loop", needs_content=True),
    "audience": ActionSpec("audience_insight"),
    "calendar": ActionSpec("plan_content_calendar"),
    "experiment": ActionSpec("plan_growth_experiment"),
    "experiment_review": ActionSpec("review_growth_experiment"),
    "visual": ActionSpec("visual_direction", needs_content=True),
    "repurpose": ActionSpec("repurpose_content", needs_content=True),
    "platform_format": ActionSpec("platform_format", needs_content=True),
    "community": ActionSpec("community_insight"),
    "quality_audit": ActionSpec("ai_quality_audit"),
    "trend_research": ActionSpec("trend_research"),
    "competitor_analysis": ActionSpec("competitor_analysis"),
    "director_brief": ActionSpec("director_brief", needs_project=False),
    "strategy_quality_review": ActionSpec("strategy_quality_review"),
}

# ADR-0027: the dynamic planner may only compose these *read-only* steps. Content
# creation, script generation, status changes and publication remain explicit human
# actions; a plan never becomes a write capability just because it was generated.
DYNAMIC_STEP_AGENTS: dict[str, tuple[str, str, str]] = {
    "research": ("content_researcher", "research_brief", "检索与研究证据"),
    "strategy": ("content_strategist", "strategy_generate", "起草内容策略"),
    "audience": ("audience_insight_agent", "audience_insight", "归纳受众需求"),
    "trend": ("trend_researcher", "trend_research", "趋势研究"),
    "competitor": ("competitor_analyst", "competitor_analysis", "参考账号分析"),
    "topics": ("topic_planner", "topic_generate", "生成选题提案"),
    "calendar": ("calendar_planner", "calendar_plan", "生成日历提案"),
    "experiment": ("experiment_planner", "experiment_design", "设计增长实验"),
    "visual": ("visual_director", "visual_direction", "生成视觉分镜提案"),
    "quality": ("ai_quality_auditor", "ai_quality_audit", "AI 质量审计"),
    "diagnose": ("diagnostician", "diagnosis", "内容诊断"),
    "growth": ("growth_analyst", "growth_review", "增长复盘"),
    "knowledge": ("knowledge_curator", "knowledge_extraction", "沉淀经验提案"),
}

CONTENT_ACTION_LABELS = {
    "script_review": "脚本审核",
    "script_revision_loop": "有界返修循环",
    "visual": "视觉分镜",
    "repurpose": "内容改编",
    "platform_format": "平台格式与发布检查",
}


def create_proposal(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    action: str,
    objective: str,
    project_id: uuid.UUID | None = None,
    content_id: uuid.UUID | None = None,
    auto_revise: bool = False,
) -> AgentTaskPlan:
    spec = ACTIONS.get(action)
    if spec is None:
        raise ValidationFailed("不支持的动作", details={"allowed_actions": sorted(ACTIONS)})
    if spec.needs_project and project_id is None:
        raise ValidationFailed("该动作需要指定项目", details={"action": action})
    project = project_service.get_project(db, workspace_id, project_id) if project_id else None
    estimate: str | None = None
    if project is not None and project.status == "archived":
        raise Conflict("项目已归档，不能创建计划")
    if not spec.needs_content:
        if content_id is not None:
            raise ValidationFailed("该动作不接受内容引用", details={"action": action})
        plan = engine.create_plan(
            db,
            workspace_id=workspace_id,
            user_id=user_id,
            workflow_key=spec.workflow_key,
            objective=objective,
            project_id=project_id,
            title=f"{project.name if project else '内容'} · {action}",
        )
    else:
        if content_id is None:
            raise ValidationFailed("该动作需要指定内容", details={"action": action})
        content = content_service.get_content(db, workspace_id, content_id)
        if content.project_id != project_id:
            raise NotFound("内容不属于指定项目")
        if auto_revise and action != "script_revision_loop":
            raise ValidationFailed("自动返修仅适用于有界返修循环", details={"action": action})
        if auto_revise:
            from app.ai.agent_registry import get_agent
            from app.domains.identity.ai_budget import evaluate
            from app.domains.identity.models import Workspace

            # Reserve the full configured automatic allowance, not a single call.
            # Two rounds means two writer calls; approval must not widen that bound.
            estimate = str(get_agent("script_writer").max_tokens * 2)
            gateway = evaluate(db, db.get(Workspace, workspace_id), agent_key="script_writer")
            if not gateway.allowed:
                raise BudgetExceeded(
                    f"自动返修预算闸门未通过：{gateway.message}", details=gateway.details
                )
        plan = engine.create_plan(
            db,
            workspace_id=workspace_id,
            user_id=user_id,
            workflow_key=spec.workflow_key,
            objective=objective,
            project_id=project_id,
            title=f"{project.name} · {CONTENT_ACTION_LABELS.get(action, action)}",
            content_id=content.id,
            auto_revision_at=datetime.now(UTC) if auto_revise else None,
            auto_revision_estimate=estimate,
        )
    audit.record(
        db,
        workspace_id=workspace_id,
        action="director.proposal_created",
        entity_type="agent_task_plan",
        entity_id=plan.id,
        actor_user_id=user_id,
        metadata={
            "action": action,
            "workflow": spec.workflow_key,
            "project_id": str(project_id) if project_id else None,
            "auto_revise": auto_revise,
            "auto_revision_estimate": estimate,
        },
    )
    db.commit()
    return plan


def proposals(db: Session, workspace_id: uuid.UUID, *, limit: int = 20, offset: int = 0) -> list[AgentTaskPlan]:
    return list(
        db.scalars(
            select(AgentTaskPlan)
            .where(AgentTaskPlan.workspace_id == workspace_id)
            .order_by(AgentTaskPlan.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
    )


def count_proposals(db: Session, workspace_id: uuid.UUID) -> int:
    return int(db.scalar(select(func.count()).select_from(AgentTaskPlan).where(AgentTaskPlan.workspace_id == workspace_id)) or 0)


# --------------------------------------------------------------------- ADR-0027
DYNAMIC_MAX_STEPS = 5
DYNAMIC_MIN_STEPS = 2
TASK_INPUT_FIELDS = {"instruction", "content_id", "version_id", "research_mode", "research_sources", "insight_ids"}


@dataclass(frozen=True)
class DraftStep:
    key: str
    purpose: str
    depends_on: tuple[str, ...] = ()


@dataclass(frozen=True)
class PlanDraft:
    draft_id: str
    rationale: str
    steps: tuple[DraftStep, ...]
    next_action: str
    facts: dict[str, object]
    warnings: list[str]


def validate_draft_steps(steps: list[DraftStep]) -> None:
    if not 2 <= len(steps) <= DYNAMIC_MAX_STEPS:
        raise ValidationFailed(f"动态计划必须包含 {DYNAMIC_MIN_STEPS}–{DYNAMIC_MAX_STEPS} 个步骤")
    keys: set[str] = set()
    for step in steps:
        if step.key not in DYNAMIC_STEP_AGENTS:
            raise ValidationFailed("动态计划包含未登记的动作", details={"step": step.key})
        if step.key in keys:
            raise ValidationFailed("动态计划步骤重复", details={"step": step.key})
        if len(step.purpose.strip()) < 4:
            raise ValidationFailed("动态计划步骤缺少可读目的", details={"step": step.key})
        if step.key in step.depends_on:
            raise ValidationFailed("动态计划步骤不能依赖自身", details={"step": step.key})
        keys.add(step.key)
    graph: dict[str, list[str]] = {}
    for step in steps:
        if any(dep not in keys for dep in step.depends_on):
            raise ValidationFailed("动态计划依赖了不存在的步骤", details={"step": step.key})
        graph[step.key] = list(step.depends_on)
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(key: str) -> None:
        if key in visiting:
            raise ValidationFailed("动态计划依赖存在环", details={"step": key})
        if key in visited:
            return
        visiting.add(key)
        for dep in graph[key]:
            visit(dep)
        visiting.remove(key)
        visited.add(key)

    for key in graph:
        visit(key)


def draft_id(steps: list[DraftStep]) -> str:
    payload = [[step.key, step.purpose, list(step.depends_on)] for step in steps]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _enabled_agents(db: Session, workspace_id: uuid.UUID) -> set[str]:
    from app.domains.ai_runtime.models import AgentDefinition

    disabled = set(
        db.scalars(
            select(AgentDefinition.agent_key).where(
                AgentDefinition.workspace_id == workspace_id, AgentDefinition.enabled.is_(False)
            )
        )
    )
    return {key for key in DYNAMIC_STEP_AGENTS if DYNAMIC_STEP_AGENTS[key][0] not in disabled}


def _approved_profile(db: Session, brand_id: uuid.UUID) -> bool:
    from app.domains.brands.models import BrandProfile

    return db.scalar(
        select(func.count())
        .select_from(BrandProfile)
        .where(BrandProfile.brand_id == brand_id, BrandProfile.status == "approved")
    ) > 0


def build_draft(
    db: Session, *, workspace_id: uuid.UUID, project_id: uuid.UUID, version_id: str, mode: str
) -> PlanDraft:
    from app.domains.content.models import Content
    from app.domains.topics import service as topic_service
    from app.domains.topics.models import Topic

    project = project_service.get_project(db, workspace_id, project_id)
    if project.status == "archived":
        raise Conflict("项目已归档，不能生成执行草案")
    enabled = _enabled_agents(db, workspace_id)
    if not enabled:
        raise ValidationFailed("当前工作区没有可用于动态计划的已启用 Agent")
    # The draft hash must be derived from the same topology the proposal freezes.
    # Otherwise a mode change or a later state change can be accepted against a stale
    # approval even though the concrete steps differ.
    def raw_step(key: str, purpose: str, *depends: str) -> DraftStep:
        return DraftStep(key=key, purpose=purpose, depends_on=tuple(depends))
    approved_profile = _approved_profile(db, project.brand_id)
    strategy = project_service.latest_strategy(db, project.id)
    approved_strategy = bool(strategy and strategy.status == "approved")
    topics = int(
        db.scalar(
            select(func.count())
            .select_from(Topic)
            .where(Topic.project_id == project.id, Topic.workspace_id == workspace_id)
        )
        or 0
    )
    contents = int(
        db.scalar(
            select(func.count())
            .select_from(Content)
            .where(Content.project_id == project.id, Content.workspace_id == workspace_id)
        )
        or 0
    )
    published = int(
        db.scalar(
            select(func.count())
            .select_from(Content)
            .where(
                Content.project_id == project.id,
                Content.workspace_id == workspace_id,
                Content.status.in_(("published", "analyzed")),
            )
        )
        or 0
    )
    batches = topic_service.list_batches(db, workspace_id, project.id)
    facts: dict[str, object] = {
        "project_id": str(project.id),
        "project_status": project.status,
        "brand_profile_approved": approved_profile,
        "strategy_status": strategy.status if strategy else None,
        "topics": topics,
        "contents": contents,
        "published": published,
        "topic_batches": len(batches),
    }
    warnings: list[str] = []
    if not approved_profile:
        warnings.append("品牌 DNA 尚未批准；策略类步骤可能被 Execution 拒绝。请先完成品牌画像审批。")
    if not approved_strategy:
        warnings.append("项目策略尚未批准；选题步骤缺少已批准策略。")
    if contents and not published:
        warnings.append("尚无已发布内容；增长复盘与诊断可能缺少可核对的数据。")

    name = project.name

    def step(key: str, purpose: str, *depends: str) -> DraftStep:
        return raw_step(key, purpose, *depends)

    if not topics:
        steps: list[DraftStep] = [
            step("research", f"为「{name}」收集受众、趋势与竞品证据"),
            step("audience", f"归纳「{name}」目标受众的需求与顾虑", "research"),
        ]
        if approved_profile and approved_strategy:
            steps.append(step("topics", "基于已批准策略生成首批选题提案", "audience"))
        steps.append(step("calendar", "把选题提案编排为可审阅的内容日历", "audience"))
        next_action = "topics" if approved_profile and approved_strategy else "strategy"
    elif contents == 0:
        steps = [
            step("trend", f"核对「{name}」当前选题与趋势的匹配度"),
            step("competitor", f"分析「{name}」参考账号的选题差异", "trend"),
            step("quality", "对该项目已有选题做一次质量审计", "trend", "competitor"),
        ]
        if "topics" in enabled and "calendar" in enabled:
            steps.append(step("calendar", "把选题池编排为可审阅的下阶段日历", "quality"))
        next_action = "script"
    elif published == 0:
        steps = [
            step("diagnose", "诊断现有内容的制作与发布阻塞"),
            step("quality", "审计现有内容是否达到发布标准", "diagnose"),
            step("calendar", "为待发布内容排定可审阅的发布日历", "quality"),
        ]
        next_action = "production"
    elif published < 3:
        steps = [
            step("growth", "对已发布内容做首轮增长复盘"),
            step("diagnose", "定位增长短板与下一步实验假设", "growth"),
            step("experiment", "基于诊断设计下一次单变量实验", "diagnose"),
        ]
        next_action = "growth"
    else:
        steps = [
            step("growth", "汇总近期已发布内容的增长表现"),
            step("diagnose", "定位增长短板与下一阶段机会", "growth"),
            step("experiment", "设计一次可归因的单变量实验", "diagnose"),
            step("knowledge", "把可复用的结论沉淀为待审经验提案", "experiment"),
        ]
        next_action = "experiment"
    # Keep the dynamic graph bounded and deterministic to the requested focus mode.
    if mode == "content":
        steps = [step("diagnose", "诊断现有内容是否具备发布条件")]
        if "quality" in enabled:
            steps.append(step("quality", "审计脚本与制作标准的差距", "diagnose"))
        if "calendar" in enabled:
            steps.append(step("calendar", "为内容排定待审的发布日历", "diagnose"))
        next_action = "production"
    elif mode == "growth":
        steps = [step("growth", "汇总已发布内容的表现")]
        if "diagnose" in enabled:
            steps.append(step("diagnose", "定位增长短板与可验证假设", "growth"))
        if "experiment" in enabled:
            steps.append(step("experiment", "设计下一次单变量实验", "diagnose"))
        next_action = "experiment"
    # Skip disabled Agents without inventing a replacement. A step whose dependency was
    # skipped must be removed too, otherwise the draft could execute with missing context.
    available = [s for s in steps if s.key in enabled]
    keys = {s.key for s in available}
    available = [s for s in available if all(dep in keys for dep in s.depends_on)]
    if len(available) < DYNAMIC_MIN_STEPS:
        raise ValidationFailed("可用 Agent 不足以组成至少两步的动态计划", details={"enabled_steps": sorted(keys)})
    validate_draft_steps(available)
    # Hash the mode and every step, not only the final selected subset. A draft created
    # under another mode (or with another raw topology) must never be replayed as if it
    # had described the newly computed plan.
    return PlanDraft(
        draft_id=_draft_id_for_build(mode, version_id, steps, available),
        rationale=(
            f"项目「{name}」当前已有 {topics} 个选题、{contents} 条内容、{published} 条已发布内容；"
            f"因此建议按 {version_id} 的只读证据推进下一步。"
        ),
        steps=tuple(available),
        next_action=next_action,
        facts=facts,
        warnings=warnings,
    )


def _draft_id_for_build(mode: str, version_id: str, raw_steps: list[DraftStep], selected: list[DraftStep]) -> str:
    payload = {
        "mode": mode,
        "version": version_id,
        "raw": [[s.key, s.purpose, list(s.depends_on)] for s in raw_steps],
        "selected": [[s.key, s.purpose, list(s.depends_on)] for s in selected],
    }
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _draft_preflight(db: Session, workspace_id: uuid.UUID, steps: tuple[DraftStep, ...]) -> dict[str, object]:
    from app.ai.agent_registry import get_agent, unavailable_tools

    checks: list[dict[str, object]] = []
    blocked = False
    for step in steps:
        agent_key, _task_type, _label = DYNAMIC_STEP_AGENTS[step.key]
        agent = get_agent(agent_key)
        missing = unavailable_tools(agent)
        status = "blocked" if missing else "ready"
        blocked = blocked or bool(missing)
        checks.append({"key": step.key, "agent_key": agent_key, "status": status, "missing_tools": list(missing)})
    return {"status": "blocked" if blocked else "ready", "checks": checks}


def dynamic_proposal(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    project_id: uuid.UUID,
    draft_id_value: str,
    objective: str,
    mode: str = "auto",
    include_research: bool = True,
) -> AgentTaskPlan:
    from app.domains.orchestration import engine

    if mode not in ("auto", "content", "growth"):
        raise ValidationFailed("动态计划模式无效", details={"allowed": ["auto", "content", "growth"]})
    draft = build_draft(db, workspace_id=workspace_id, project_id=project_id, version_id="v2", mode=mode)
    if draft.draft_id != draft_id_value:
        raise Conflict(
            "项目状态已变化，草案已过期；请刷新后重新生成",
            details={"expected": draft.draft_id, "received": draft_id_value},
        )
    steps = list(draft.steps)
    if not include_research:
        removed = {s.key for s in steps if s.key == "research"}
        steps = [
            DraftStep(s.key, s.purpose, tuple(d for d in s.depends_on if d not in removed))
            for s in steps
            if s.key not in removed
        ]
    validate_draft_steps(steps)
    step_templates: list[engine.StepTemplate] = []
    for step in steps:
        agent_key, task_type, label = DYNAMIC_STEP_AGENTS[step.key]
        step_templates.append(
            engine.StepTemplate(
                key=step.key,
                label=label,
                agent_key=agent_key,
                task_type=task_type,
                depends_on=step.depends_on,
                optional=step.key in ("research", "trend", "competitor"),
                with_brand=agent_key not in ("diagnostician",),
                with_project=task_type not in ("growth_review", "diagnosis", "knowledge_extraction"),
            )
        )
    # Dependencies may now point at a removed research node only if all dependents were
    # also removed; make that invariant explicit before snapshotting.
    keys = {s.key for s in step_templates}
    if any(dep not in keys for s in step_templates for dep in s.depends_on):
        raise ValidationFailed("移除步骤后动态计划依赖无效")
    project = project_service.get_project(db, workspace_id, project_id)
    workflow_key = f"dynamic_{draft.draft_id[:20]}"
    template = engine.WorkflowTemplate(key=workflow_key, title=f"{project.name} · 动态执行草案", steps=tuple(step_templates))
    preflight = _draft_preflight(db, workspace_id, tuple(steps))
    # The whole draft must be runnable before it is offered for approval. Blocked
    # tools are surfaced by the read-only draft; creating a plan they cannot execute
    # would merely defer the failure to the operator.
    if preflight["status"] != "ready":
        raise ValidationFailed("动态草案存在不可用工具，请先修复运行前置条件", details=preflight)
    # Validate and persist the exact topology before any plan exists, so the approval
    # card can show the frozen SHA instead of a future mutable draft.
    snapshot = engine.prepare_template(db, workspace_id=workspace_id, user_id=user_id, template=template)
    plan = engine.create_plan(
        db,
        workspace_id=workspace_id,
        user_id=user_id,
        workflow_key=workflow_key,
        objective=(
            f"{objective.strip()}\n"
            f"动态草案：{draft.draft_id}\n"
            f"草案步骤：" + "、".join(s.key for s in steps) + "\n"
            f"动态模式：{mode}\n"
            f"步骤意图：" + "；".join(f"{s.key}={s.purpose}" for s in steps)
        ),
        project_id=project.id,
        title=f"{project.name} · 动态执行草案",
        template=template,
    )
    plan.warnings = [*plan.warnings, *draft.warnings]
    db.commit()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="director.dynamic_proposal_created",
        entity_type="agent_task_plan",
        entity_id=plan.id,
        actor_user_id=user_id,
        metadata={
            "draft_id": draft.draft_id,
            "mode": mode,
            "steps": [s.key for s in steps],
            "workflow_template_id": str(snapshot.id),
            "include_research": include_research,
            "preflight": preflight,
            "warnings": draft.warnings,
        },
    )
    db.commit()
    return plan


def create_node(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    project_id: uuid.UUID,
    draft_id_value: str,
    step_key: str,
    objective: str,
    mode: str = "auto",
    include_research: bool = True,
) -> tuple[AgentTaskPlan, DraftStep]:
    from app.domains.orchestration import engine

    project = project_service.get_project(db, workspace_id, project_id)
    if project.status == "archived":
        raise Conflict("项目已归档，不能创建动态计划")
    draft = build_draft(db, workspace_id=workspace_id, project_id=project.id, version_id="v2", mode=mode)
    if draft.draft_id != draft_id_value:
        raise Conflict("项目状态已变化，草案已过期；请刷新后重新生成")
    selected = next((s for s in draft.steps if s.key == step_key), None)
    if selected is None:
        raise ValidationFailed("该步骤不在当前动态草案中", details={"step": step_key})
    agent_key, task_type, _label = DYNAMIC_STEP_AGENTS[step_key]
    # Standalone plans do not carry the draft's upstream outputs. Keep those steps as
    # honest prerequisites instead of pre-creating nodes whose content can never be
    # produced in this plan. A research-only opt-out is the only removable dependency.
    standalone_deps = tuple(
        dep for dep in selected.depends_on if not (dep == "research" and not include_research)
    )
    if standalone_deps:
        raise ValidationFailed(
            "该步骤依赖上游草案产出，不能单独创建；请创建整体草案计划",
            details={"step": step_key, "depends_on": list(standalone_deps)},
        )
    preflight = _draft_preflight(db, workspace_id, (selected,))
    if preflight["status"] != "ready":
        raise ValidationFailed("该步骤存在不可用工具，请先修复运行前置条件", details=preflight)
    workflow_key = f"dynamic_step_{draft.draft_id[:12]}_{step_key}"
    template = engine.WorkflowTemplate(
        key=workflow_key,
        title=f"{project.name} · {DYNAMIC_STEP_AGENTS[step_key][2]}",
        steps=(
            engine.StepTemplate(
                key=step_key,
                label=DYNAMIC_STEP_AGENTS[step_key][2],
                agent_key=agent_key,
                task_type=task_type,
                optional=step_key in ("research", "trend", "competitor"),
                with_brand=agent_key != "diagnostician",
                with_project=task_type not in ("growth_review", "diagnosis", "knowledge_extraction"),
            ),
        ),
    )
    snapshot = engine.prepare_template(db, workspace_id=workspace_id, user_id=user_id, template=template)
    plan = engine.create_plan(
        db,
        workspace_id=workspace_id,
        user_id=user_id,
        workflow_key=workflow_key,
        objective=(
            f"{objective.strip()}\n动态草案：{draft.draft_id}\n动态模式：{mode}\n"
            f"步骤意图：{step_key}={selected.purpose}"
        ),
        project_id=project.id,
        title=f"{project.name} · {DYNAMIC_STEP_AGENTS[step_key][2]}",
        template=template,
    )
    db.commit()
    audit.record(
        db,
        workspace_id=workspace_id,
        action="director.dynamic_node_created",
        entity_type="agent_task_plan",
        entity_id=plan.id,
        actor_user_id=user_id,
        metadata={
            "draft_id": draft.draft_id,
            "step": step_key,
            "mode": mode,
            "workflow_template_id": str(snapshot.id),
            "preflight": preflight,
            "include_research": include_research,
        },
    )
    db.commit()
    return plan, selected


# --------------------------------------------------------------------- ADR-0028
WORKFLOW_H_KINDS = ("action", "dynamic", "clarification", "blocked")
WORKFLOW_H_MISSING_FIELDS = ("project_id", "content_id", "instruction")


@dataclass(frozen=True)
class WorkflowHPreview:
    """Validated, read-only interpretation of one natural-language instruction.

    ``binding_sha256`` is recomputed by the server before a later proposal. It binds
    the exact instruction, project and content the operator saw, so a stale or
    mismatched preview cannot silently create a plan against another target.
    """

    kind: str
    action: str | None
    action_label: str | None
    dynamic_mode: str | None
    objective: str | None
    reason: str
    missing_fields: tuple[str, ...]
    project_id: uuid.UUID | None
    content_id: uuid.UUID | None
    content_version_id: uuid.UUID | None
    draft: PlanDraft | None
    binding_sha256: str
    model_summary: str
    model_assumptions: tuple[str, ...]
    model_warnings: tuple[str, ...]


def workflow_h_binding(
    *,
    instruction: str,
    project_id: uuid.UUID | None,
    content_id: uuid.UUID | None,
    action: str | None = None,
    dynamic_mode: str | None = None,
    draft_id: str | None = None,
    objective: str | None = None,
    content_version_id: uuid.UUID | None = None,
) -> str:
    """Hash exactly what the operator reviewed.

    The preview response binds the instruction and explicit project/content; the
    confirmation response additionally binds the chosen action (or dynamic mode and
    draft) and objective. A client cannot reuse a token to re-target another action.
    """
    payload = json.dumps(
        {
            "instruction": instruction.strip(),
            "project_id": str(project_id) if project_id else None,
            "content_id": str(content_id) if content_id else None,
            "action": action,
            "dynamic_mode": dynamic_mode,
            "draft_id": draft_id,
            "objective": objective.strip() if objective else None,
            "content_version_id": str(content_version_id) if content_version_id else None,
        },
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def validate_workflow_h_binding(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    instruction: str,
    project_id: uuid.UUID | None,
    content_id: uuid.UUID | None,
    action: str | None,
    dynamic_mode: str | None,
    draft_id: str | None,
    objective: str | None,
    binding_sha256: str,
    content_version_id: uuid.UUID | None = None,
) -> None:
    if content_id is not None:
        if project_id is None:
            raise ValidationFailed("指定内容时必须同时指定所属项目", details={"missing_fields": ["project_id"]})
        content = content_service.get_content(db, workspace_id, content_id)
        if content.project_id != project_id:
            raise NotFound("内容不属于指定项目")
    if project_id is not None:
        project = project_service.get_project(db, workspace_id, project_id)
        if project.status == "archived":
            raise Conflict("项目已归档，不能从指令生成计划")
    # Every token must cover the exact binding the operator saw, not merely the
    # instruction text. A preview token is insufficient for action/dynamic confirmation.
    if action is not None:
        choices = {
            workflow_h_binding(
                instruction=instruction,
                project_id=project_id,
                content_id=content_id,
                action=action,
                objective=objective,
                content_version_id=content_version_id,
            )
        }
    elif dynamic_mode is not None:
        choices = {
            workflow_h_binding(
                instruction=instruction,
                project_id=project_id,
                content_id=None,
                action="dynamic",
                dynamic_mode=dynamic_mode,
                draft_id=draft_id,
                objective=objective,
            )
        }
    else:
        choices = {
            workflow_h_binding(
                instruction=instruction,
                project_id=project_id,
                content_id=content_id,
            )
        }
    if binding_sha256 not in choices:
        raise Conflict(
            "指令预览与当前项目、内容或动作绑定不一致，请重新解析后再确认",
            details={"expected": sorted(choices), "received": binding_sha256},
        )


def apply_workflow_h_intent(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    instruction: str,
    output: dict[str, object],
    project_id: uuid.UUID | None,
    content_id: uuid.UUID | None,
) -> WorkflowHPreview:
    """Fail-closed domain validation of the model's classification.

    The model never supplies workflow keys, Agent keys, dependencies, UUIDs or step
    lists. Unknown fields are rejected by the response schema; here every semantic
    precondition is rechecked against the explicit request binding and live project.
    """
    kind = str(output.get("kind") or "")
    if kind not in WORKFLOW_H_KINDS:
        raise ValidationFailed("指令解析返回了未知类型", details={"allowed_kinds": list(WORKFLOW_H_KINDS)})
    reason = str(output.get("reason") or "").strip()
    if not reason:
        raise ValidationFailed("指令解析缺少理由，无法形成可审阅预览")
    action = output.get("action")
    dynamic_mode = output.get("dynamic_mode")
    objective = output.get("objective")
    raw_missing = output.get("missing_fields") or []
    if not isinstance(raw_missing, list) or any(str(x) not in WORKFLOW_H_MISSING_FIELDS for x in raw_missing):
        raise ValidationFailed(
            "指令解析返回了未知缺失字段", details={"allowed_missing_fields": list(WORKFLOW_H_MISSING_FIELDS)}
        )
    missing_fields = tuple(dict.fromkeys(str(x) for x in raw_missing))
    summary = str(output.get("summary") or "").strip()
    assumptions = tuple(str(x) for x in (output.get("assumptions") or []) if str(x).strip())
    warnings = tuple(str(x) for x in (output.get("warnings") or []) if str(x).strip())

    project = project_service.get_project(db, workspace_id, project_id) if project_id else None
    if project is not None and project.status == "archived":
        raise Conflict("项目已归档，不能生成指令预览")
    content = content_service.get_content(db, workspace_id, content_id) if content_id else None
    if content is not None and (project is None or content.project_id != project.id):
        raise NotFound("内容不属于指定项目")

    if kind == "action":
        if content_id is not None and project_id is None:
            raise ValidationFailed("指定内容时必须同时指定所属项目", details={"missing_fields": ["project_id"]})
        selected = str(action) if action is not None else ""
        spec = ACTIONS.get(selected)
        if spec is None:
            raise ValidationFailed(
                "模型选择了未登记的动作，已拒绝生成预览",
                details={
                    "action": action,
                    "allowed_actions": sorted(ACTIONS),
                    "reason": "解析结果越界时不会回退到默认动作",
                },
            )
        if dynamic_mode is not None:
            raise ValidationFailed("动作预览不能携带动态草案模式", details={"action": selected})
        if spec.needs_project and project is None:
            raise ValidationFailed(
                "该动作需要显式选择项目", details={"action": selected, "missing_fields": ["project_id"]}
            )
        if spec.needs_content and content is None:
            raise ValidationFailed(
                "该动作需要先显式选择内容，再解析指令；系统不会从自然语言或最新内容推断",
                details={"action": selected, "missing_fields": ["content_id"]},
            )
        if not spec.needs_content and content_id is not None:
            raise ValidationFailed("该动作不接受内容引用", details={"action": selected})
        clean_objective = str(objective or "").strip()
        if len(clean_objective) < 3:
            raise ValidationFailed("动作目标过短，无法形成可审阅计划", details={"action": selected})
        return WorkflowHPreview(
            kind=kind,
            action=selected,
            action_label=selected,
            dynamic_mode=None,
            objective=clean_objective,
            reason=reason,
            missing_fields=(),
            project_id=project.id if project else None,
            content_id=content.id if content else None,
            content_version_id=content.current_version_id if content else None,
            draft=None,
            binding_sha256=workflow_h_binding(
                instruction=instruction,
                project_id=project.id if project else None,
                content_id=content.id if content else None,
                action=selected,
                objective=clean_objective,
                content_version_id=content.current_version_id if content else None,
            ),
            model_summary=summary,
            model_assumptions=assumptions,
            model_warnings=warnings,
        )

    if kind == "dynamic":
        if action is not None:
            raise ValidationFailed("动态草案不能同时携带动作", details={"action": action})
        if project is None:
            raise ValidationFailed(
                "动态草案需要显式选择项目", details={"missing_fields": ["project_id"]}
            )
        if content_id is not None:
            raise ValidationFailed("动态草案不接受内容引用；请从项目范围重新发起")
        mode = str(dynamic_mode or "")
        if mode not in ("auto", "content", "growth"):
            raise ValidationFailed(
                "动态草案模式无效", details={"allowed_modes": ["auto", "content", "growth"]}
            )
        clean_objective = str(objective or "").strip()
        if len(clean_objective) < 3:
            raise ValidationFailed("动态草案目标过短，无法形成可审阅计划")
        draft = build_draft(db, workspace_id=workspace_id, project_id=project.id, version_id="v2", mode=mode)
        return WorkflowHPreview(
            kind=kind,
            action=None,
            action_label=None,
            dynamic_mode=mode,
            objective=clean_objective,
            reason=reason,
            missing_fields=(),
            project_id=project.id,
            content_id=None,
            content_version_id=None,
            draft=draft,
            binding_sha256=workflow_h_binding(
                instruction=instruction,
                project_id=project.id,
                content_id=None,
                action="dynamic",
                dynamic_mode=mode,
                draft_id=draft.draft_id,
                objective=clean_objective,
            ),
            model_summary=summary,
            model_assumptions=assumptions,
            model_warnings=warnings,
        )

    if action is not None or dynamic_mode is not None or objective is not None:
        raise ValidationFailed("澄清或阻断结果不能携带动作、模式和目标")
    if kind == "clarification":
        if (
            project_id is None
            and "project_id" not in missing_fields
            and "content_id" not in missing_fields
            and "instruction" not in missing_fields
        ):
            raise ValidationFailed("缺少项目时必须在 missing_fields 中说明 project_id")
        if project_id is not None and "project_id" in missing_fields:
            raise ValidationFailed("已提供项目时不能声称缺少 project_id")
        if content_id is not None and "content_id" in missing_fields:
            raise ValidationFailed("已提供内容时不能声称缺少 content_id")
        if not missing_fields:
            raise ValidationFailed("澄清结果必须列出缺少的绑定或信息")
    return WorkflowHPreview(
        kind=kind,
        action=None,
        action_label=None,
        dynamic_mode=None,
        objective=None,
        reason=reason,
        missing_fields=missing_fields,
        project_id=project.id if project else None,
        content_id=content.id if content else None,
        content_version_id=content.current_version_id if content else None,
        draft=None,
        binding_sha256=workflow_h_binding(
            instruction=instruction,
            project_id=project.id if project else None,
            content_id=content.id if content else None,
        ),
        model_summary=summary,
        model_assumptions=assumptions,
        model_warnings=warnings,
    )
