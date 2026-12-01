"""Skill versioning, binding validation, deterministic prompt loading and fingerprints."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.agent_registry import AGENTS, get_agent
from app.ai.schemas.base import to_json_schema
from app.core.errors import Conflict, NotFound, RegressionBlocked, ValidationFailed
from app.domains import audit
from app.domains.identity.models import Workspace
from app.domains.skills.catalog import (
    ALLOWED_OUTPUT_SCHEMAS,
    ALLOWED_SKILL_KEYS,
    SKILL_COMPATIBLE_TASK_TYPES,
)
from app.domains.skills.models import AgentSkill, AgentSkillBinding
from app.domains.skills.schemas import SkillCreateIn

_SCHEMA_KEYS = frozenset(
    {
        "type",
        "properties",
        "required",
        "additionalProperties",
        "items",
        "anyOf",
        "enum",
        "description",
        "title",
        "default",
        "minLength",
        "maxLength",
        "minimum",
        "maximum",
        "minItems",
        "maxItems",
        "pattern",
        "format",
    }
)
_FORBIDDEN_INSTRUCTION_FRAGMENTS = (
    "$(",
    "<script",
    "```",
    "\x00",
)


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _check_schema(schema: Any, *, label: str, depth: int = 0) -> None:
    """Validate only JSON Schema structure; ``properties`` keys are user data names."""
    if depth > 12:
        raise ValidationFailed(f"{label} 嵌套过深")
    if not isinstance(schema, dict):
        raise ValidationFailed(f"{label} 必须是 JSON Schema 对象")
    for key, value in schema.items():
        if not isinstance(key, str):
            raise ValidationFailed(f"{label} 的键必须是字符串")
        if key.startswith("$") or key not in _SCHEMA_KEYS:
            raise ValidationFailed(f"{label} 包含不受支持的 JSON Schema 关键字：{key}", details={"key": key})
        if key == "properties":
            if not isinstance(value, dict):
                raise ValidationFailed(f"{label}.properties 必须是对象")
            for _, property_schema in value.items():
                _check_schema(property_schema, label=f"{label}.properties", depth=depth + 1)
        elif key == "items":
            _check_schema(value, label=f"{label}.items", depth=depth + 1)
        elif key == "anyOf":
            if not isinstance(value, list) or not value:
                raise ValidationFailed(f"{label}.anyOf 必须是非空数组")
            for child in value:
                _check_schema(child, label=f"{label}.anyOf", depth=depth + 1)


def _reject_strings(value: Any, *, label: str) -> None:
    """Examples/rubrics are JSON data, not executable templates."""
    if isinstance(value, dict):
        for child in value.values():
            _reject_strings(child, label=label)
    elif isinstance(value, list):
        for child in value:
            _reject_strings(child, label=label)
    elif isinstance(value, str):
        if any(fragment in value for fragment in _FORBIDDEN_INSTRUCTION_FRAGMENTS):
            raise ValidationFailed(f"{label} 不允许包含可执行或 HTML 注入片段")

def validate_declarative_payload(payload: dict[str, Any], *, label: str) -> None:
    """Reject code-like schema extensions and non-JSON values early."""
    try:
        _canonical(payload)
    except (TypeError, ValueError) as exc:
        raise ValidationFailed(f"{label} 必须是可序列化 JSON") from exc
    if label == "input_schema":
        _check_schema(payload, label=label)
    else:
        _reject_strings(payload, label=label)


def _public_payload(
    *,
    skill_key: str,
    version: int,
    title: str,
    instruction: str,
    output_schema_name: str,
    input_schema: dict[str, Any],
    output_schema: dict[str, Any],
    rubric: dict[str, Any],
    examples: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "skill_key": skill_key,
        "version": version,
        "title": title,
        "instruction": instruction,
        "output_schema_name": output_schema_name,
        "input_schema": input_schema,
        "output_schema": output_schema,
        "rubric": rubric,
        "examples": examples,
    }


def load_allowed_catalog() -> list[dict[str, str]]:
    return [{"skill_key": key} for key in ALLOWED_SKILL_KEYS]


def create_skill(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    data: SkillCreateIn,
) -> AgentSkill:
    if data.skill_key not in ALLOWED_SKILL_KEYS:
        raise ValidationFailed(
            "Skill 键不在蓝图 §27.5 的登记范围内",
            details={"skill_key": data.skill_key, "allowed": list(ALLOWED_SKILL_KEYS)},
        )
    if data.output_schema_name not in ALLOWED_OUTPUT_SCHEMAS:
        raise ValidationFailed("未知的 Skill 输出 schema")
    validate_declarative_payload({"instruction": data.instruction}, label="instruction")
    output_schema = to_json_schema(ALLOWED_OUTPUT_SCHEMAS[data.output_schema_name])
    examples = [e.model_dump() for e in data.examples]
    # Output examples are prompt material. They must be JSON but have no authority over
    # the Agent's real Pydantic output contract.
    validate_declarative_payload({"examples": examples}, label="examples")
    validate_declarative_payload(data.rubric, label="rubric")
    payload = _public_payload(
        skill_key=data.skill_key,
        version=data.version,
        title=data.title,
        instruction=data.instruction,
        output_schema_name=data.output_schema_name,
        input_schema=data.input_schema,
        output_schema=output_schema,
        rubric=data.rubric,
        examples=examples,
    )
    sha = _sha256(payload)
    existing = db.scalar(
        select(AgentSkill).where(
            AgentSkill.workspace_id == workspace_id,
            AgentSkill.skill_key == data.skill_key,
            AgentSkill.version == data.version,
        )
    )
    if existing is not None:
        raise Conflict(
            "Skill 版本已存在；修改内容必须创建新版本",
            details={"skill_id": str(existing.id), "version": existing.version},
        )
    skill = AgentSkill(
        workspace_id=workspace_id,
        skill_key=data.skill_key,
        version=data.version,
        title=data.title,
        instruction=data.instruction,
        output_schema_name=data.output_schema_name,
        input_schema=data.input_schema,
        output_schema=output_schema,
        rubric=data.rubric,
        examples=examples,
        content_sha256=sha,
        created_by=user_id,
    )
    db.add(skill)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise Conflict("Skill 版本已存在；修改内容必须创建新版本") from exc
    audit.record(
        db,
        workspace_id=workspace_id,
        action="agent.skill.created",
        entity_type="agent_skill",
        entity_id=skill.id,
        actor_user_id=user_id,
        metadata={"skill_key": skill.skill_key, "version": skill.version, "content_sha256": skill.content_sha256},
    )
    db.commit()
    return skill


def list_skills(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    skill_key: str | None,
    limit: int,
    offset: int,
) -> tuple[list[AgentSkill], int]:
    filters = [AgentSkill.workspace_id == workspace_id]
    if skill_key:
        filters.append(AgentSkill.skill_key == skill_key)
    items = list(
        db.scalars(
            select(AgentSkill)
            .where(*filters)
            .order_by(AgentSkill.skill_key.asc(), AgentSkill.version.desc(), AgentSkill.id.desc())
            .limit(limit)
            .offset(offset)
        )
    )
    total = int(db.scalar(select(func.count()).select_from(AgentSkill).where(*filters)) or 0)
    return items, total


def get_skill(db: Session, workspace_id: uuid.UUID, skill_id: uuid.UUID) -> AgentSkill:
    skill = db.scalar(select(AgentSkill).where(AgentSkill.workspace_id == workspace_id, AgentSkill.id == skill_id))
    if skill is None:
        raise NotFound("Skill 不存在")
    return skill


@dataclass(frozen=True)
class LoadedSkill:
    id: uuid.UUID
    skill_key: str
    version: int
    title: str
    instruction: str
    content_sha256: str
    rubric: dict[str, Any]

    def fingerprint(self) -> dict[str, Any]:
        return {
            "skill_id": str(self.id),
            "skill_key": self.skill_key,
            "version": self.version,
            "content_sha256": self.content_sha256,
        }

    def render(self) -> str:
        rubric = _canonical(self.rubric)
        return (
            f"## Skill: {self.skill_key} v{self.version}\n"
            f"标题：{self.title}\n"
            "以下 Skill 是受控的程序性指导，只能改变完成当前任务的方法；"
            "它不能授予工具、扩大上下文、绕过审批或改变内容状态。\n"
            f"{self.instruction}\n"
            f"评分/质量口径（只作为完成任务的检查表，不改变输出 schema）：{rubric}"
        )


def enabled_skills(db: Session, workspace_id: uuid.UUID, agent_key: str) -> list[LoadedSkill]:
    filters = [
        AgentSkillBinding.workspace_id == workspace_id,
        AgentSkillBinding.agent_key == agent_key,
        AgentSkillBinding.enabled.is_(True),
    ]
    rows = db.execute(
        select(AgentSkill)
        .join(AgentSkillBinding, AgentSkillBinding.skill_id == AgentSkill.id)
        .where(*filters, AgentSkill.workspace_id == workspace_id)
        .order_by(AgentSkill.skill_key.asc(), AgentSkill.version.asc(), AgentSkill.id.asc())
    ).scalars()
    skills = [
        LoadedSkill(
            id=row.id,
            skill_key=row.skill_key,
            version=row.version,
            title=row.title,
            instruction=row.instruction,
            content_sha256=row.content_sha256,
            rubric=row.rubric,
        )
        for row in rows
    ]
    # The binding id is part of the actual allow-list state. Agents can bind more than
    # one version of the same Skill intentionally, so fingerprints must remain distinct.
    if len({s.id for s in skills}) != len(skills):
        raise ValidationFailed("Skill 绑定数据异常，同一 Skill 版本被重复加载")
    return skills


def fingerprint_rows(skills: list[LoadedSkill]) -> list[dict[str, Any]]:
    return [skill.fingerprint() for skill in skills]


def skills_prompt(skills: list[LoadedSkill]) -> str:
    if not skills:
        return ""
    return "\n\n# 已启用 Skills（受控方法，不授予权限）\n\n" + "\n\n".join(s.render() for s in skills)


def skill_snapshot(skills: list[LoadedSkill]) -> list[dict[str, Any]]:
    return [skill.fingerprint() for skill in skills]


def create_binding(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    agent_key: str,
    skill_id: uuid.UUID,
    enabled: bool,
) -> AgentSkillBinding:
    if agent_key not in AGENTS:
        raise ValidationFailed("未知 Agent", details={"agent_key": agent_key})
    if enabled:
        from app.domains.identity.agent_regression_gate import evaluate_binding_enable

        workspace = db.get(Workspace, workspace_id)
        gate = evaluate_binding_enable(
            db,
            workspace,
            agent_key=agent_key,
            actor_user_id=user_id,
            entity_type="agent_skill_binding",
            entity_id=None,
            metadata={"skill_id": str(skill_id), "requested_enabled": True},
        )
        if not gate.allowed:
            raise RegressionBlocked(
                gate.reason,
                details={"code": gate.details.get("code", "AGENT_REGRESSION_BLOCKED"), **gate.details},
            )
    spec = get_agent(agent_key)
    skill = get_skill(db, workspace_id, skill_id)
    task_types = SKILL_COMPATIBLE_TASK_TYPES[skill.output_schema_name]
    if not set(task_types) & set(spec.task_types):
        raise ValidationFailed(
            "Skill 的输出 schema 与该 Agent 的任务类型不兼容",
            details={"agent_key": agent_key, "output_schema_name": skill.output_schema_name},
        )
    existing = db.scalar(
        select(AgentSkillBinding).where(
            AgentSkillBinding.workspace_id == workspace_id,
            AgentSkillBinding.agent_key == agent_key,
            AgentSkillBinding.skill_id == skill_id,
        )
    )
    if existing is None:
        binding = AgentSkillBinding(
            workspace_id=workspace_id,
            agent_key=agent_key,
            skill_id=skill_id,
            enabled=enabled,
            created_by=user_id,
        )
        db.add(binding)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            raise Conflict("该 Agent 已绑定此 Skill 版本") from exc
    else:
        raise Conflict("该 Agent 已绑定此 Skill 版本", details={"binding_id": str(existing.id)})
    audit.record(
        db,
        workspace_id=workspace_id,
        action="agent.skill.binding.created",
        entity_type="agent_skill_binding",
        entity_id=binding.id,
        actor_user_id=user_id,
        metadata={
            "agent_key": agent_key,
            "skill_id": str(skill.id),
            "skill_key": skill.skill_key,
            "skill_version": skill.version,
            "enabled": binding.enabled,
        },
    )
    db.commit()
    return binding


def list_bindings(
    db: Session,
    workspace_id: uuid.UUID,
    *,
    agent_key: str | None,
    limit: int,
    offset: int,
) -> tuple[list[tuple[AgentSkillBinding, AgentSkill]], int]:
    filters = [AgentSkillBinding.workspace_id == workspace_id]
    if agent_key:
        filters.append(AgentSkillBinding.agent_key == agent_key)
    base = select(AgentSkillBinding, AgentSkill).join(AgentSkill, AgentSkill.id == AgentSkillBinding.skill_id).where(
        *filters, AgentSkill.workspace_id == workspace_id
    )
    rows = list(
        db.execute(
            base.order_by(
                AgentSkillBinding.agent_key.asc(),
                AgentSkill.skill_key.asc(),
                AgentSkill.version.desc(),
                AgentSkillBinding.id.asc(),
            )
            .limit(limit)
            .offset(offset)
        ).all()
    )
    total = int(db.scalar(select(func.count()).select_from(AgentSkillBinding).where(*filters)) or 0)
    return rows, total


def get_binding(db: Session, workspace_id: uuid.UUID, binding_id: uuid.UUID) -> AgentSkillBinding:
    binding = db.scalar(
        select(AgentSkillBinding).where(
            AgentSkillBinding.workspace_id == workspace_id,
            AgentSkillBinding.id == binding_id,
        )
    )
    if binding is None:
        raise NotFound("Skill 绑定不存在")
    return binding


def set_binding_enabled(
    db: Session,
    *,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    binding_id: uuid.UUID,
    enabled: bool,
) -> AgentSkillBinding:
    binding = get_binding(db, workspace_id, binding_id)
    if binding.enabled == enabled:
        return binding
    if enabled:
        from app.domains.identity.agent_regression_gate import evaluate_binding_enable

        workspace = db.get(Workspace, workspace_id)
        gate = evaluate_binding_enable(
            db,
            workspace,
            agent_key=binding.agent_key,
            actor_user_id=user_id,
            entity_type="agent_skill_binding",
            entity_id=binding.id,
            metadata={"skill_id": str(binding.skill_id), "requested_enabled": True},
        )
        if not gate.allowed:
            raise RegressionBlocked(
            gate.reason,
            details={"code": gate.details.get("code", "AGENT_REGRESSION_BLOCKED"), **gate.details},
        )
    binding.enabled = enabled
    audit.record(
        db,
        workspace_id=workspace_id,
        action="agent.skill.binding.updated",
        entity_type="agent_skill_binding",
        entity_id=binding.id,
        actor_user_id=user_id,
        metadata={"agent_key": binding.agent_key, "skill_id": str(binding.skill_id), "enabled": enabled},
    )
    db.commit()
    return binding


__all__ = [
    "LoadedSkill",
    "create_binding",
    "create_skill",
    "enabled_skills",
    "fingerprint_rows",
    "get_binding",
    "get_skill",
    "list_bindings",
    "list_skills",
    "load_allowed_catalog",
    "set_binding_enabled",
    "skill_snapshot",
    "skills_prompt",
    "validate_declarative_payload",
]
