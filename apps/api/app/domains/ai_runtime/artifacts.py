"""Artifact sinks: how a succeeded AI task becomes a durable domain artifact.

The runner calls ``persist_artifact(task, output)`` after schema validation.
Sinks are domain-owned: the AI layer never writes business tables directly.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.domains.ai_runtime.models import AgentTask

log = logging.getLogger("cgos.artifact_sink")

ArtifactSink = Callable[[Session, AgentTask, dict[str, Any]], None]


def _persist_brand_profile_draft(db: Session, task: AgentTask, output: dict[str, Any]) -> None:
    from app.ai.schemas.agent_outputs import BrandProfileDraft
    from app.domains.brands import dna as dna_logic
    from app.domains.brands import service as brand_service

    brand_id = task.input_json.get("brand_id")
    if not brand_id:
        return  # interview or ad-hoc run: nothing to persist
    import uuid

    draft = BrandProfileDraft.model_validate(output)
    brand_service.create_profile(
        db,
        workspace_id=task.workspace_id,
        brand_id=uuid.UUID(str(brand_id)),
        user_id=task.created_by,
        profile_json={"dna": dna_logic.from_ai_draft(draft), "meta": {"agent_key": task.agent_key}},
        summary=draft.summary,
        source="ai",
        task_id=task.id,
    )


def _plan_id_for(task: AgentTask) -> Any:
    """A strategy produced by a plan node must be traceable to that plan."""
    from sqlalchemy import select

    from app.domains.orchestration.models import AgentTaskNode

    if task.subject_type != "plan_node" or task.subject_id is None:
        return None
    node = select(AgentTaskNode.plan_id).where(AgentTaskNode.id == task.subject_id)
    from app.db.session import SessionLocal

    with SessionLocal() as s:
        return s.scalar(node)


def _persist_strategy_draft(db: Session, task: AgentTask, output: dict[str, Any]) -> None:
    from app.ai.schemas.agent_outputs import ContentStrategyDraft
    from app.domains.projects import service as project_service
    from app.domains.projects import strategy as strategy_logic

    project_id = task.input_json.get("project_id") or (str(task.project_id) if task.project_id else None)
    if not project_id:
        return  # ad-hoc strategy run without a project: nothing to persist
    import uuid as _uuid

    draft = ContentStrategyDraft.model_validate(output)
    normalized = strategy_logic.from_ai_draft(draft)
    # Sources actually retrieved for this step (the plan node's upstream), not just what
    # the model remembered to cite.
    task_sources = (task.input_json or {}).get("research_sources") or []
    project_service.create_strategy(
        db,
        workspace_id=task.workspace_id,
        project_id=_uuid.UUID(str(project_id)),
        user_id=task.created_by,
        strategy_json=normalized,
        summary=draft.summary,
        source="ai",
        task_id=task.id,
        plan_id=_plan_id_for(task),
        sources=task_sources,
    )


def _persist_topic_batch(db: Session, task: AgentTask, output: dict[str, Any]) -> None:
    from app.ai.schemas.agent_outputs import TopicBatchDraft
    from app.domains.topics import service as topic_service

    project_id = task.input_json.get("project_id") or (str(task.project_id) if task.project_id else None)
    if not project_id:
        raise RuntimeError("topic_batch artifact 缺少 project_id，无法落库")
    import uuid as _uuid

    draft = TopicBatchDraft.model_validate(output)
    topics = [t.model_dump() for t in draft.topics]
    research = (task.input_json or {}).get("research_sources") or []
    mode = (task.input_json or {}).get("research_mode") or ("grounded" if research else "none")
    topic_service.persist_batch(
        db,
        workspace_id=task.workspace_id,
        project_id=_uuid.UUID(str(project_id)),
        user_id=task.created_by,
        proposals=topics,
        requested=int((task.input_json or {}).get("requested") or len(topics)),
        research_mode=mode,
        instruction=(task.input_json or {}).get("user_instruction"),
        summary=draft.summary,
        task_id=task.id,
        plan_id=_plan_id_for(task),
    )


def _persist_script_draft(db: Session, task: AgentTask, output: dict[str, Any]) -> None:
    from app.ai.schemas.agent_outputs import ScriptDraft
    from app.domains.content import script as script_logic
    from app.domains.content import service as content_service

    content_id = task.input_json.get("content_id")
    if not content_id:
        raise RuntimeError("content_script_draft artifact 缺少 content_id，无法落库")
    import uuid as _uuid

    draft = ScriptDraft.model_validate(output)
    payload = script_logic.normalize(draft.model_dump())
    sources = [s.get("url") for s in (task.input_json or {}).get("research_sources") or [] if isinstance(s, dict)]
    problems = script_logic.check_claims(payload, [u for u in sources if u])
    if problems:
        payload["notes"] = (payload["notes"] + "\n").lstrip() + "\n".join(f"[核对] {p}" for p in problems)
    content_service.create_version(
        db,
        workspace_id=task.workspace_id,
        content_id=_uuid.UUID(str(content_id)),
        user_id=task.created_by,
        content_json=payload,
        change_summary=(draft.summary or "AI 生成脚本")[:300],
        source="ai",
        task_id=task.id,
    )


def _persist_production_plan(db: Session, task: AgentTask, output: dict[str, Any]) -> None:
    from app.ai.schemas.agent_outputs import ProductionPlanDraft
    from app.domains.production import service as production_service

    content_id = task.input_json.get("content_id")
    if not content_id:
        raise RuntimeError("production_plan artifact 缺少 content_id，无法落库")
    import uuid as _uuid

    draft = ProductionPlanDraft.model_validate(output)
    if not draft.shot_list:
        # An empty plan is not a plan. Fail loudly so the node reports the real reason
        # instead of marking a blank shoot list as success.
        raise RuntimeError("模型未产出任何镜头：" + (draft.summary or "未说明原因"))
    production_service.save_plan(
        db,
        workspace_id=task.workspace_id,
        content_id=_uuid.UUID(str(content_id)),
        user_id=task.created_by,
        plan_json=draft.model_dump(),
        source="ai",
    )


def _persist_growth_review(db: Session, task: AgentTask, output: dict[str, Any]) -> None:
    import uuid

    from app.ai.schemas.agent_outputs import GrowthReviewDraft
    from app.domains.insights import service as insights_service

    draft = GrowthReviewDraft.model_validate(output)
    project_id = task.input_json.get("project_id")
    metrics_ids = (task.input_json or {}).get("metric_ids") or []
    insights_service.save_insight(
        db,
        workspace_id=task.workspace_id,
        user_id=task.created_by,
        project_id=uuid.UUID(str(project_id)) if project_id else None,
        content_id=None,
        payload=draft.model_dump(),
        source_metrics_ids=[str(m) for m in metrics_ids],
        task_id=task.id,
    )


SINKS: dict[str, ArtifactSink] = {
    "growth_review": _persist_growth_review,
    "production_plan": _persist_production_plan,
    "content_script_draft": _persist_script_draft,
    "topic_batch": _persist_topic_batch,
    "brand_profile_draft": _persist_brand_profile_draft,
    "project_strategy_draft": _persist_strategy_draft,
}


def persist_artifact(db: Session, task: AgentTask, output: dict[str, Any]) -> bool:
    sink = SINKS.get(task.artifact_type or "")
    if sink is None:
        return False
    try:
        sink(db, task, output)
        return True
    except Exception as exc:
        log.exception("artifact sink failed for task %s", task.id)
        task.warnings = [*task.warnings, f"工件落库失败：{type(exc).__name__}: {str(exc)[:200]}"]
        db.commit()
        return False
