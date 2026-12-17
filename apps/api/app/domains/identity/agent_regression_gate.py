"""Workspace policy for using offline regression evidence as a Skill-binding gate.

This does not change the meaning of ``compare_evaluations``: comparison stays read-only.
The gate is an explicit, workspace-owned policy applied only when a Skill binding is
being enabled. It blocks ``regressed`` evidence and fails closed on invalid evidence;
it never rolls back, promotes, deploys, or changes content.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.domains import audit
from app.domains.identity.model_routing_schemas import AgentRegressionGateConfig
from app.domains.identity.models import Workspace

_SETTINGS_KEY = "agent_regression_gate"


@dataclass(frozen=True)
class GateDecision:
    allowed: bool
    status: str
    reason: str
    details: dict[str, Any]


def default_gate() -> AgentRegressionGateConfig:
    return AgentRegressionGateConfig()


def resolve_gate(workspace: Workspace | None) -> AgentRegressionGateConfig:
    if workspace is not None:
        from app.domains.identity.workspace_settings import assert_supported

        assert_supported(workspace.settings)
    raw = (workspace.settings or {}).get(_SETTINGS_KEY) if workspace is not None else None
    if not isinstance(raw, dict):
        return default_gate()
    try:
        return AgentRegressionGateConfig.model_validate(raw)
    except (TypeError, ValueError):
        return default_gate()


def describe_gate(
    db: Session, workspace: Workspace
) -> tuple[
    AgentRegressionGateConfig,
    str | None,
    str | None,
    uuid.UUID | None,
    uuid.UUID | None,
]:
    """Return config plus read-only context for the settings console."""
    config = resolve_gate(workspace)
    if config.baseline_evaluation_id is None or config.candidate_evaluation_id is None:
        return config, None, "尚未配置基线与对照评测", None, None

    from app.domains.evals.service import compare_evaluations, get_evaluation

    try:
        baseline = get_evaluation(db, workspace.id, config.baseline_evaluation_id)
        candidate = get_evaluation(db, workspace.id, config.candidate_evaluation_id)
        result = compare_evaluations(db, workspace.id, baseline.id, candidate.id)
        return (
            config,
            str(result["status"]),
            None,
            baseline.agent_version_id,
            candidate.agent_version_id,
        )
    except AppError as exc:
        return config, "invalid", f"证据不可核实：{exc.message}", None, None


def evaluate_binding_enable(
    db: Session,
    workspace: Workspace,
    *,
    agent_key: str,
    actor_user_id: uuid.UUID | None = None,
    entity_type: str,
    entity_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
) -> GateDecision:
    config = resolve_gate(workspace)
    if not config.enabled:
        return GateDecision(allowed=True, status="disabled", reason="自动回归拦截未启用", details={})
    if config.agent_key is not None and config.agent_key != agent_key:
        return GateDecision(
            allowed=True,
            status="not_applicable",
            reason=f"拦截策略仅适用于 {config.agent_key}",
            details={"agent_key": agent_key},
        )
    if config.baseline_evaluation_id is None or config.candidate_evaluation_id is None:
        return _blocked(
            db,
            workspace,
            agent_key,
            status="invalid",
            reason="拦截策略缺少基线或对照评测，拒绝启用绑定",
            details={"code": "AGENT_REGRESSION_GATE_INCOMPLETE"},
            actor_user_id=actor_user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata=metadata,
        )

    from app.domains.evals.service import compare_evaluations

    try:
        result = compare_evaluations(
            db,
            workspace.id,
            config.baseline_evaluation_id,
            config.candidate_evaluation_id,
        )
    except AppError as exc:
        return _blocked(
            db,
            workspace,
            agent_key,
            status="invalid",
            reason=f"拦截证据不可核实：{exc.message}",
            details={"code": "AGENT_REGRESSION_GATE_INVALID_EVIDENCE", "cause": exc.code},
            actor_user_id=actor_user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata=metadata,
        )

    details = {
        "baseline_evaluation_id": str(config.baseline_evaluation_id),
        "candidate_evaluation_id": str(config.candidate_evaluation_id),
        "status": result["status"],
        "passed_delta": result["passed_delta"],
        "failed_delta": result["failed_delta"],
    }
    if result["agent_key"] != agent_key:
        return _blocked(
            db,
            workspace,
            agent_key,
            status="invalid",
            reason="拦截证据对应的 Agent 与待启用绑定不一致",
            details={**details, "code": "AGENT_REGRESSION_GATE_AGENT_MISMATCH", "evidence_agent": result["agent_key"]},
            actor_user_id=actor_user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata=metadata,
        )
    if result["status"] == "regressed":
        return _blocked(
            db,
            workspace,
            agent_key,
            status="regressed",
            reason="离线回归证据显示检查项退化，拒绝启用 Skill 绑定；请人工复核后重试",
            details=details,
            actor_user_id=actor_user_id,
            entity_type=entity_type,
            entity_id=entity_id,
            metadata=metadata,
        )
    return GateDecision(allowed=True, status=str(result["status"]), reason="未发现回归退化", details=details)


def _blocked(
    db: Session,
    workspace: Workspace,
    agent_key: str,
    *,
    status: str,
    reason: str,
    details: dict[str, Any],
    actor_user_id: uuid.UUID | None,
    entity_type: str,
    entity_id: uuid.UUID | None,
    metadata: dict[str, Any] | None,
) -> GateDecision:
    audit.record(
        db,
        workspace_id=workspace.id,
        action="agent.skill.binding.regression_blocked",
        entity_type=entity_type,
        entity_id=entity_id,
        actor_user_id=actor_user_id,
        metadata={
            "agent_key": agent_key,
            "status": status,
            "reason": reason,
            "details": details,
            **(metadata or {}),
        },
    )
    db.commit()
    return GateDecision(allowed=False, status=status, reason=reason, details=details)
