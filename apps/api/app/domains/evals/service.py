"""Agent version snapshots + reproducible offline evaluation execution.

Phase 1 intentionally has no model routing overrides, no live provider call and no
LLM-as-judge. Results are a deterministic regression baseline for prompts, schemas and
context assembly; they are not a measure of live model quality.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.agent_registry import AgentSpec, schema_for_task_type
from app.ai.orchestration.context_builder import PRODUCT_RULES, ContextBuilder
from app.ai.orchestration.runner import TaskRunner, _repair_parsed
from app.ai.prompts.templates import get_prompt
from app.ai.providers.base import ProviderError_
from app.ai.providers.mock import MockProvider
from app.ai.schemas.base import to_json_schema, validate_output
from app.core.errors import NotFound, ValidationFailed
from app.domains import audit
from app.domains.ai_runtime.models import AgentTask
from app.domains.evals.models import AgentEvaluation, AgentVersion
from app.domains.evals.suite import (
    RUBRIC_VERSION,
    EvalSuite,
    assert_builtin_case,
    list_available_suites,
    load_suite,
    score_output,
)
from app.domains.identity.models import User, Workspace, WorkspaceMember
from app.domains.skills import service as skill_service

RUNNER = "offline_mock"
PROVIDER = "mock"
MODEL = "mock-model"
FIXTURE_ROOT = Path(__file__).resolve().parents[2] / "ai" / "providers" / "fixtures"
STRATEGY_FIXTURE_NAME = "strategy_generate.json"
EVAL_ONLY_FIXTURES = {
    "strategy_generate": ("strategy_generate.json", "pillars"),
    "research_brief": ("research_brief.json", "findings"),
    "diagnosis": ("diagnosis.json", "facts"),
    "knowledge_extraction": ("knowledge_extraction.json", "proposals"),
    "ai_quality_audit": ("quality_audit.json", "findings"),
}


def _sha256_json(value: Any) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _eval_fixture(task_type: str) -> dict[str, Any] | None:
    """Load the checked-in offline response baseline for one task type.

    ``MockProvider`` intentionally has no fixture rule for these task types, so
    production tasks keep their existing minimal schema-shaped response. Offline
    evaluation passes these fixtures explicitly. If a fixture is missing or emptied,
    the run fails instead of silently scoring an all-empty artifact as a baseline.
    """
    configured = EVAL_ONLY_FIXTURES.get(task_type)
    if configured is None:
        return None
    fixture_name, required_field = configured
    path = FIXTURE_ROOT / fixture_name
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValidationFailed(f"离线基线夹具不可用：{fixture_name}") from exc
    if not isinstance(payload, dict) or not payload.get(required_field):
        raise ValidationFailed(f"离线基线夹具不完整：{fixture_name}")
    return {key: value for key, value in payload.items() if key != "schema_version"}


def _contract(task_type: str) -> tuple[AgentSpec, type, dict[str, Any], str]:
    resolved = schema_for_task_type(task_type)
    if resolved is None:
        raise ValidationFailed(f"任务类型没有注册 Agent：{task_type}")
    spec, schema = resolved
    if task_type not in spec.task_types:
        raise ValidationFailed(f"{spec.key} 不支持任务类型 {task_type}")
    try:
        prompt = get_prompt(task_type, spec.prompt_version)
    except KeyError as exc:
        raise ValidationFailed(f"缺少 prompt：{task_type}@{spec.prompt_version}") from exc
    return spec, schema, to_json_schema(schema), prompt


def get_or_create_version(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    agent_key: str,
    task_type: str,
    created_by: uuid.UUID | None,
) -> AgentVersion:
    spec, schema, json_schema, prompt = _contract(task_type)
    if spec.key != agent_key:
        raise ValidationFailed(f"Agent {agent_key} 不支持任务类型 {task_type}；应为 {spec.key}")
    # This column is the exact *base* prompt hash. The Skill contribution is versioned
    # separately in ``config_json.contract.skill_fingerprints`` (and the combined system
    # prompt is rebuilt from those immutable versions at run time).
    prompt_sha = hashlib.sha256(prompt.encode()).hexdigest()
    schema_sha = _sha256_json(json_schema)
    config = {
        "agent_key": spec.key,
        "task_type": task_type,
        "version": spec.version,
        "prompt_version": spec.prompt_version,
        "prompt_sha256": prompt_sha,
        "output_schema_name": f"{schema.__module__}.{schema.__qualname__}",
        "output_schema_sha256": schema_sha,
        "allowed_tools": list(spec.allowed_tools),
        "context_profile": spec.context_profile,
        "max_retries": spec.max_retries,
        "timeout_seconds": spec.timeout_seconds,
        "max_tokens": spec.max_tokens,
        "human_review_policy": spec.human_review_policy,
        "prohibited_actions": list(spec.prohibited_actions),
        "skill_fingerprints": [],
    }
    loaded_skills = skill_service.enabled_skills(db, workspace_id, spec.key)
    config["skill_fingerprints"] = skill_service.fingerprint_rows(loaded_skills)
    config_sha = _sha256_json(config)
    fingerprint = _sha256_json(
        {"agent_key": spec.key, "task_type": task_type, "version": spec.version, "config_sha256": config_sha}
    )
    existing = db.scalar(
        select(AgentVersion).where(
            AgentVersion.workspace_id == workspace_id,
            AgentVersion.fingerprint == fingerprint,
        )
    )
    if existing is not None:
        return existing
    version = AgentVersion(
        workspace_id=workspace_id,
        agent_key=spec.key,
        task_type=task_type,
        version_label=(
            f"{spec.version}/{spec.prompt_version}+skills" if loaded_skills else f"{spec.version}/{spec.prompt_version}"
        ),
        prompt_version=spec.prompt_version,
        prompt_sha256=prompt_sha,
        output_schema_name=config["output_schema_name"],
        output_schema_sha256=schema_sha,
        config_sha256=config_sha,
        fingerprint=fingerprint,
        config_json={"contract": config, "prompt": prompt},
        created_by=created_by,
    )
    db.add(version)
    db.flush()
    return version


def execute_evaluation(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    agent_key: str,
    task_type: str,
    suite_key: str,
) -> AgentEvaluation:
    suite = load_suite(suite_key)
    if suite.task_type != task_type:
        raise ValidationFailed(f"套件 {suite_key} 只适用于任务类型 {suite.task_type}")
    version = get_or_create_version(
        db,
        workspace_id=workspace_id,
        agent_key=agent_key,
        task_type=task_type,
        created_by=user_id,
    )
    workspace = db.get(Workspace, workspace_id)
    user = db.get(User, user_id)
    if workspace is None or user is None:
        raise NotFound("工作区或用户不存在")

    run_key = uuid.uuid4().hex
    evaluation = AgentEvaluation(
        workspace_id=workspace_id,
        agent_version_id=version.id,
        agent_key=version.agent_key,
        task_type=version.task_type,
        suite_key=suite.key,
        suite_sha256=suite.sha256,
        rubric_version=RUBRIC_VERSION,
        runner=RUNNER,
        provider=PROVIDER,
        model=MODEL,
        status="running",
        run_key=run_key,
        started_at=datetime.now(UTC),
        created_by=user_id,
    )
    db.add(evaluation)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="agent.evaluation.started",
        entity_type="agent_evaluation",
        entity_id=evaluation.id,
        actor_user_id=user_id,
        metadata={
            "agent_key": agent_key,
            "task_type": task_type,
            "agent_version_id": str(version.id),
            "suite_key": suite.key,
            "suite_sha256": suite.sha256,
            "runner": RUNNER,
        },
    )
    db.commit()

    try:
        results = _run_cases(db, workspace, user, evaluation, version, suite)
        passed = sum(1 for result in results if result["passed"])
        evaluation.case_results = results
        evaluation.case_count = len(results)
        evaluation.passed_count = passed
        evaluation.failed_count = len(results) - passed
        evaluation.average_score = Decimal(str(round(sum(r["score"] for r in results) / len(results), 2)))
        evaluation.status = "succeeded"
    except Exception as exc:
        evaluation.status = "failed"
        evaluation.error_message = f"{type(exc).__name__}: {str(exc)[:500]}"
        evaluation.case_count = len(evaluation.case_results or [])
        evaluation.passed_count = sum(1 for r in evaluation.case_results or [] if r.get("passed"))
        evaluation.failed_count = evaluation.case_count - evaluation.passed_count
    evaluation.finished_at = datetime.now(UTC)
    audit.record(
        db,
        workspace_id=workspace_id,
        action="agent.evaluation.finished",
        entity_type="agent_evaluation",
        entity_id=evaluation.id,
        actor_user_id=user_id,
        metadata={
            "status": evaluation.status,
            "passed": evaluation.passed_count,
            "failed": evaluation.failed_count,
            "case_count": evaluation.case_count,
            "error": evaluation.error_message,
        },
    )
    db.commit()
    return evaluation


def _run_cases(
    db: Session,
    workspace: Workspace,
    user: User,
    evaluation: AgentEvaluation,
    version: AgentVersion,
    suite: EvalSuite,
) -> list[dict[str, Any]]:
    try:
        spec, schema, _, prompt = _contract(version.task_type)
        if hashlib.sha256(prompt.encode()).hexdigest() != version.prompt_sha256:
            raise ValidationFailed("版本快照的 prompt 已与当前注册表不一致，请用新版本重新评测")
        # Evaluate exactly the Skills recorded in the snapshot, not whatever happens to be
        # enabled now. Bindings are checked against the recorded fingerprints.
        snapshot_rows = (version.config_json.get("contract") or {}).get("skill_fingerprints") or []
        expected_skills = [
            {
                "skill_id": row["skill_id"],
                "skill_key": row["skill_key"],
                "version": row["version"],
                "content_sha256": row["content_sha256"],
            }
            for row in snapshot_rows
        ]
        current_skills = [s.fingerprint() for s in skill_service.enabled_skills(db, evaluation.workspace_id, spec.key)]
        if current_skills != expected_skills:
            raise ValidationFailed("版本快照的 Skill 绑定已变化，请用新版本重新评测")
        loaded_skills = skill_service.enabled_skills(db, evaluation.workspace_id, spec.key)
        json_schema = to_json_schema(schema)
        if _sha256_json(json_schema) != version.output_schema_sha256:
            raise ValidationFailed("版本快照的 schema 已与当前注册表不一致，请用新版本重新评测")
        canned = _eval_fixture(version.task_type)
        provider = MockProvider(canned=canned, default_model=MODEL)
    except Exception as exc:
        raise ValidationFailed(f"无法准备 Agent 版本快照：{type(exc).__name__}: {str(exc)[:500]}") from exc
    member = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner")
    results: list[dict[str, Any]] = []
    for case in suite.cases:
        assert_builtin_case(case)
        started = datetime.now(UTC)
        try:
            task = AgentTask(
                workspace_id=evaluation.workspace_id,
                project_id=None,
                task_type=evaluation.task_type,
                agent_key=spec.key,
                agent_version=spec.version,
                prompt_version=spec.prompt_version,
                input_json=case.input,
                created_by=evaluation.created_by,
            )
            extra = {k: v for k, v in case.input.items() if k != "instruction"}
            extra = TaskRunner(db, provider=provider)._load_domain_context(task, spec, extra)
            ctx = ContextBuilder(db).build(
                workspace=workspace,
                member=member,
                user=user,
                agent_key=spec.key,
                task_type=evaluation.task_type,
                instruction=case.instruction,
                extra=extra,
                include=tuple(spec.context_profile.get("sections", ("workspace",))),
            )
            user_prompt = ctx.render_user_prompt(case.instruction)
            result = provider.generate_structured(
                system=PRODUCT_RULES + "\n\n" + prompt + skill_service.skills_prompt(loaded_skills),
                user=user_prompt,
                json_schema=json_schema,
                model=MODEL,
                max_tokens=spec.max_tokens,
                timeout=float(spec.timeout_seconds),
            )
            if result.provider != PROVIDER:
                raise ProviderError_("EVAL_PROVIDER_DRIFT", f"离线评测只能使用 mock，实际为 {result.provider}")
            parsed = _repair_parsed(result)
            validated = validate_output(schema, parsed)
            output = validated.model_dump()
            scoring = score_output(case, output)
            results.append(
                {
                    "case_key": case.case_key,
                    "case_sha256": case.sha256,
                    "passed": scoring["passed"],
                    "score": scoring["score"],
                    "checks": scoring["checks"],
                    "output": output,
                    "raw_output": result.text[:12000],
                    "context_snapshot": ctx.to_snapshot(),
                    "started_at": started.isoformat(),
                    "finished_at": datetime.now(UTC).isoformat(),
                }
            )
        except Exception as exc:
            results.append(
                {
                    "case_key": case.case_key,
                    "case_sha256": case.sha256,
                    "passed": False,
                    "score": 0.0,
                    "checks": [],
                    "output": None,
                    "raw_output": None,
                    "error": f"{type(exc).__name__}: {str(exc)[:500]}",
                    "started_at": started.isoformat(),
                    "finished_at": datetime.now(UTC).isoformat(),
                }
            )
    return results


def list_versions(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    agent_key: str | None = None,
    task_type: str | None = None,
    limit: int,
    offset: int,
) -> tuple[list[AgentVersion], int]:
    filters = [AgentVersion.workspace_id == workspace_id]
    if agent_key:
        filters.append(AgentVersion.agent_key == agent_key)
    if task_type:
        filters.append(AgentVersion.task_type == task_type)
    items = list(
        db.scalars(
            select(AgentVersion)
            .where(*filters)
            .order_by(AgentVersion.created_at.desc(), AgentVersion.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    total = int(db.scalar(select(func.count()).select_from(AgentVersion).where(*filters)) or 0)
    return items, total


def get_version(db: Session, workspace_id: uuid.UUID, version_id: uuid.UUID) -> AgentVersion:
    version = db.scalar(select(AgentVersion).where(AgentVersion.workspace_id == workspace_id, AgentVersion.id == version_id))
    if version is None:
        raise NotFound("Agent 版本不存在")
    return version


def list_evaluations(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    agent_key: str | None = None,
    task_type: str | None = None,
    agent_version_id: uuid.UUID | None = None,
    status: str | None = None,
    limit: int,
    offset: int,
) -> tuple[list[AgentEvaluation], int]:
    filters = [AgentEvaluation.workspace_id == workspace_id]
    if agent_key:
        filters.append(AgentEvaluation.agent_key == agent_key)
    if task_type:
        filters.append(AgentEvaluation.task_type == task_type)
    if agent_version_id:
        filters.append(AgentEvaluation.agent_version_id == agent_version_id)
    if status:
        filters.append(AgentEvaluation.status == status)
    items = list(
        db.scalars(
            select(AgentEvaluation)
            .where(*filters)
            .order_by(AgentEvaluation.created_at.desc(), AgentEvaluation.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    total = int(db.scalar(select(func.count()).select_from(AgentEvaluation).where(*filters)) or 0)
    return items, total


def get_evaluation(db: Session, workspace_id: uuid.UUID, evaluation_id: uuid.UUID) -> AgentEvaluation:
    evaluation = db.scalar(
        select(AgentEvaluation).where(
            AgentEvaluation.workspace_id == workspace_id,
            AgentEvaluation.id == evaluation_id,
        )
    )
    if evaluation is None:
        raise NotFound("评测记录不存在")
    return evaluation


__all__ = [
    "compare_evaluations",
    "execute_evaluation",
    "get_evaluation",
    "get_or_create_version",
    "get_version",
    "list_available_suites",
    "list_evaluations",
    "list_versions",
]


_REGRESSION_IDENTITY_FIELDS = (
    "agent_key",
    "task_type",
    "suite_key",
    "suite_sha256",
    "rubric_version",
    "runner",
    "provider",
    "model",
)


def _check_status(passed: bool) -> str:
    return "passed" if passed else "failed"


def _case_status(
    baseline: dict[str, Any] | None, candidate: dict[str, Any] | None
) -> tuple[str, dict[str, dict[str, str | None]]]:
    if baseline is None:
        return "added", {
            str(c["check"]): {"baseline": None, "candidate": _check_status(c["passed"])}
            for c in (candidate or {}).get("checks") or []
        }
    if candidate is None:
        return "removed", {
            str(c["check"]): {"baseline": _check_status(c["passed"]), "candidate": None}
            for c in baseline.get("checks") or []
        }
    base_checks = {
        str(c["check"]): _check_status(c["passed"]) for c in baseline.get("checks") or []
    }
    cand_checks = {
        str(c["check"]): _check_status(c["passed"]) for c in candidate.get("checks") or []
    }
    regressed = any(base_checks.get(key) == "passed" and cand_checks.get(key) == "failed" for key in base_checks)
    improved = any(base_checks.get(key) == "failed" and cand_checks.get(key) == "passed" for key in base_checks)
    if regressed:
        status = "regressed"
    elif improved:
        status = "improved"
    else:
        status = "unchanged"
    checks = {
        key: {"baseline": base_checks.get(key), "candidate": cand_checks.get(key)}
        for key in sorted(set(base_checks) | set(cand_checks))
    }
    return status, checks


def compare_evaluations(
    db: Session,
    workspace_id: uuid.UUID,
    baseline_id: uuid.UUID,
    candidate_id: uuid.UUID,
) -> dict[str, Any]:
    """Return deterministic evidence for two completed runs of the same immutable suite.

    This is a read-only comparison. It never changes evaluation/version state, never
    resolves a model provider and never claims to be a deployment gate.
    """
    if baseline_id == candidate_id:
        raise ValidationFailed("基线评测与对照评测必须是两次不同的运行")
    baseline = get_evaluation(db, workspace_id, baseline_id)
    candidate = get_evaluation(db, workspace_id, candidate_id)
    for role, evaluation in (("baseline", baseline), ("candidate", candidate)):
        if evaluation.status != "succeeded":
            raise ValidationFailed(
                f"{role} 评测不是已完成状态，不能比较",
                details={"role": role, "evaluation_id": str(evaluation.id), "status": evaluation.status},
            )
        if evaluation.case_count <= 0:
            raise ValidationFailed(
                f"{role} 评测没有用例结果，不能比较",
                details={"role": role, "evaluation_id": str(evaluation.id)},
            )
    for field in _REGRESSION_IDENTITY_FIELDS:
        base_value = getattr(baseline, field)
        cand_value = getattr(candidate, field)
        if base_value != cand_value:
            raise ValidationFailed(
                f"两次评测的 {field} 不一致，不能比较",
                details={"field": field, "baseline": base_value, "candidate": cand_value},
            )
    if baseline.agent_version_id == candidate.agent_version_id:
        raise ValidationFailed(
            "两次评测使用同一个不可变 Agent 版本；复现性检查不属于版本回归比较",
            details={"agent_version_id": str(baseline.agent_version_id)},
        )

    suite = load_suite(baseline.suite_key)
    if suite.sha256 != baseline.suite_sha256:
        raise ValidationFailed(
            "评测记录的套件 SHA 与当前已登记的不可变套件不一致，拒绝比较",
            details={"recorded": baseline.suite_sha256, "current": suite.sha256},
        )
    expected_cases = {case.case_key: case.sha256 for case in suite.cases}

    def indexed(evaluation: AgentEvaluation) -> dict[str, dict[str, Any]]:
        indexed_cases: dict[str, dict[str, Any]] = {}
        for result in evaluation.case_results or []:
            case_key = result.get("case_key")
            if not isinstance(case_key, str) or case_key in indexed_cases:
                raise ValidationFailed(
                    "评测记录包含缺失或重复的用例键，拒绝比较",
                    details={"evaluation_id": str(evaluation.id), "case_key": case_key},
                )
            if expected_cases.get(case_key) != result.get("case_sha256"):
                raise ValidationFailed(
                    "评测用例哈希与固定套件不一致，拒绝比较",
                    details={"evaluation_id": str(evaluation.id), "case_key": case_key},
                )
            indexed_cases[case_key] = result
        return indexed_cases

    base_cases = indexed(baseline)
    cand_cases = indexed(candidate)
    base_version = get_version(db, workspace_id, baseline.agent_version_id)
    cand_version = get_version(db, workspace_id, candidate.agent_version_id)
    case_comparisons: list[dict[str, Any]] = []
    for case_key in sorted(set(base_cases) | set(cand_cases)):
        base_case = base_cases.get(case_key)
        cand_case = cand_cases.get(case_key)
        status, checks = _case_status(base_case, cand_case)
        base_score = base_case.get("score") if base_case is not None else None
        cand_score = cand_case.get("score") if cand_case is not None else None
        case_comparisons.append(
            {
                "case_key": case_key,
                "status": status,
                "baseline_passed": base_case.get("passed") if base_case is not None else None,
                "candidate_passed": cand_case.get("passed") if cand_case is not None else None,
                "baseline_score": base_score,
                "candidate_score": cand_score,
                "score_delta": (
                    round(float(cand_score) - float(base_score), 2)
                    if base_score is not None and cand_score is not None
                    else None
                ),
                "checks": [
                    {"check": key, "baseline_status": values["baseline"], "candidate_status": values["candidate"]}
                    for key, values in checks.items()
                ],
            }
        )

    statuses = {case["status"] for case in case_comparisons}
    overall = "regressed" if "regressed" in statuses else (
        "changed" if statuses & {"improved", "added", "removed"} else "unchanged"
    )
    baseline_avg = float(baseline.average_score) if baseline.average_score is not None else None
    candidate_avg = float(candidate.average_score) if candidate.average_score is not None else None

    def participant(evaluation: AgentEvaluation, version: AgentVersion) -> dict[str, Any]:
        return {
            "evaluation_id": evaluation.id,
            "agent_version_id": version.id,
            "version_label": version.version_label,
            "fingerprint": version.fingerprint,
            "passed_count": evaluation.passed_count,
            "failed_count": evaluation.failed_count,
            "case_count": evaluation.case_count,
            "average_score": float(evaluation.average_score) if evaluation.average_score is not None else None,
            "finished_at": evaluation.finished_at,
        }

    return {
        "agent_key": baseline.agent_key,
        "task_type": baseline.task_type,
        "suite_key": baseline.suite_key,
        "suite_sha256": baseline.suite_sha256,
        "rubric_version": baseline.rubric_version,
        "status": overall,
        "baseline": participant(baseline, base_version),
        "candidate": participant(candidate, cand_version),
        "passed_delta": candidate.passed_count - baseline.passed_count,
        "failed_delta": candidate.failed_count - baseline.failed_count,
        "average_score_delta": (
            round(candidate_avg - baseline_avg, 2)
            if baseline_avg is not None and candidate_avg is not None
            else None
        ),
        "cases": case_comparisons,
    }
