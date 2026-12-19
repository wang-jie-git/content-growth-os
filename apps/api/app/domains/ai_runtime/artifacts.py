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
    if task.task_type == "script_variants":
        return  # Variants stay on task.output_json for human comparison; never overwrite content.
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
    content_type = str((task.input_json or {}).get("content_type") or "")
    if content_type in ("article", "long_post"):
        report = script_logic.completeness(payload, content_type=content_type)
        shape_warnings = [w for w in report["warnings"] if "证据位置" in w or "行动号召" in w or "正文偏短" in w]
        if shape_warnings:
            task.warnings = [
                *task.warnings,
                "文章草稿结构提示：" + "；".join(shape_warnings) + "。是否扩写或补充由人工判断。",
            ]
    action_label = task.input_json.get("action_label")
    summary_prefix = f"AI 优化（{action_label}）：" if action_label else ""
    if task.task_type == "script_action" and not _action_kept_other_sections(task, payload):
        # "Keep the untouched parts" is in the prompt; if the model still replaces the whole
        # script, surface it as a task warning instead of silently presenting a rewrite as a local edit.
        task.warnings = [
            *task.warnings,
            "模型清空或未保留一部分未涉及的原本合理段落，请逐段核对是否被整体重写。",
        ]
    content_service.create_version(
        db,
        workspace_id=task.workspace_id,
        content_id=_uuid.UUID(str(content_id)),
        user_id=task.created_by,
        content_json=payload,
        change_summary=(summary_prefix + (draft.summary or "AI 生成脚本"))[:300],
        source="ai",
        task_id=task.id,
    )


def _action_kept_other_sections(task: AgentTask, payload: dict[str, Any]) -> bool:
    """A local action targets one section; the other sections should survive as a subsequence.

    A generic action such as ``shorten`` may legitimately merge sections, so this is advisory
    evidence (a warning), never a hard failure of an otherwise valid schema output.
    """
    if task.task_type != "script_action":
        return True
    if task.input_json.get("action") != "rewrite_section":
        return True
    index = task.input_json.get("target_section_index")
    if not isinstance(index, int):
        return True
    original = task.input_json.get("_original_script") or {}
    sections = original.get("script_sections") if isinstance(original, dict) else None
    if not isinstance(sections, list) or not 0 <= index < len(sections):
        return True
    untouched = [s.get("voiceover", "") for i, s in enumerate(sections) if i != index and s.get("voiceover")]
    produced = {s.get("voiceover", "") for s in payload.get("script_sections") or []}
    return all(v in produced for v in untouched)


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

    # The schema forbids extra keys, so drop any model-supplied type before validating.
    sanitized = {k: v for k, v in output.items() if k != "insight_type"}
    draft = GrowthReviewDraft.model_validate(sanitized)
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


def _persist_diagnosis(db: Session, task: AgentTask, output: dict[str, Any]) -> None:
    import uuid

    from app.ai.schemas.agent_outputs import DiagnosisDraft
    from app.domains.insights import service as insights_service

    sanitized = {k: v for k, v in output.items() if k != "insight_type"}
    draft = DiagnosisDraft.model_validate(sanitized)
    project_id = task.input_json.get("project_id")
    payload = draft.model_dump()
    # The model kept choosing its own insight_type ("insufficient_data"), which would
    # make downstream lookups by type fail. The type is a system fact, not a model choice.
    payload["insight_type"] = "diagnosis"
    # Issues are folded into hypotheses-with-evidence so no new table is needed and
    # nothing is lost; the title already carries the diagnosis framing.
    issues = payload.pop("issues", [])
    for issue in issues:
        payload["hypotheses"].append(
            {
                "statement": f"[{issue.get('severity')}] {issue.get('symptom')} → {issue.get('cause')}",
                "test": "见 evidence：" + "；".join(issue.get("evidence") or []) if issue.get("evidence") else "待验证",
                "confidence": payload.get("confidence", "low"),
            }
        )
    insights_service.save_insight(
        db,
        workspace_id=task.workspace_id,
        user_id=task.created_by,
        project_id=uuid.UUID(str(project_id)) if project_id else None,
        content_id=None,
        payload=payload,
        source_metrics_ids=[str(m) for m in (task.input_json or {}).get("metric_ids") or []],
        task_id=task.id,
    )


def _persist_knowledge_proposals(db: Session, task: AgentTask, output: dict[str, Any]) -> None:
    import uuid

    from app.ai.schemas.agent_outputs import KnowledgeExtraction
    from app.domains.knowledge import service as knowledge_service

    draft = KnowledgeExtraction.model_validate(output)
    project_raw = task.input_json.get("project_id")
    brand_raw = task.input_json.get("brand_id")
    insight_ids = [str(i) for i in (task.input_json or {}).get("insight_ids") or []]
    for proposal in draft.proposals:
        knowledge_service.create_item(
            db,
            workspace_id=task.workspace_id,
            user_id=task.created_by,
            # Default scope is the project; promoting to brand/workspace is a human act.
            scope_type="project" if project_raw else "workspace",
            scope_id=uuid.UUID(str(project_raw)) if project_raw else None,
            category=proposal.category,
            title=proposal.title,
            body=proposal.body,
            source_type="insight" if insight_ids else "manual",
            source_ids=insight_ids,
            confidence=proposal.confidence,
            task_id=task.id,
            status="proposed",
        )
    _ = brand_raw


SINKS: dict[str, ArtifactSink] = {
    "diagnosis": _persist_diagnosis,
    "knowledge_proposals": _persist_knowledge_proposals,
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
