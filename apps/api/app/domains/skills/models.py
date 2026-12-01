"""Versioned, workspace-scoped Agent Skills and their allow-list bindings.

A Skill is procedural prompt guidance only. It is deliberately not an executable tool,
permission grant, provider route, or business write. The tables have no agent-definition
foreign key for bindings because ``agent_key`` is the registry contract; the service
validates it against the in-code registry.
"""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import Boolean, CheckConstraint, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, fk, uuid_pk


class AgentSkill(Base, TimestampMixin):
    __tablename__ = "agent_skills"
    __table_args__ = (
        UniqueConstraint("workspace_id", "skill_key", "version", name="uq_agent_skill_ws_key_version"),
        CheckConstraint("version >= 1", name="ck_agent_skill_version_positive"),
        CheckConstraint("content_sha256 ~ '^[0-9a-f]{64}$'", name="ck_agent_skill_content_sha256"),
        Index("ix_agent_skills_ws_key_version", "workspace_id", "skill_key", "version"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    skill_key: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    instruction: Mapped[str] = mapped_column(Text, nullable=False)
    output_schema_name: Mapped[str] = mapped_column(String(80), nullable=False)
    input_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    output_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    rubric: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    examples: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    # Calculated by the server from the canonical public skill payload. Client-supplied
    # hashes are rejected by the request schema.
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")


class AgentSkillBinding(Base, TimestampMixin):
    __tablename__ = "agent_skill_bindings"
    __table_args__ = (
        UniqueConstraint("workspace_id", "agent_key", "skill_id", name="uq_agent_skill_binding_ws_agent_skill"),
        Index("ix_agent_skill_bindings_ws_agent_enabled", "workspace_id", "agent_key", "enabled"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    agent_key: Mapped[str] = mapped_column(String(64), nullable=False)
    skill_id: Mapped[uuid.UUID] = fk("agent_skills.id", ondelete="RESTRICT")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")


# Kept out of the ORM classes' timestamp use for static readers: both tables are
# append-only except ``enabled`` on a binding.
IMMUTABLE_SKILL_FIELDS = (
    "workspace_id",
    "skill_key",
    "version",
    "title",
    "instruction",
    "output_schema_name",
    "input_schema",
    "output_schema",
    "rubric",
    "examples",
    "content_sha256",
)

__all__ = ["IMMUTABLE_SKILL_FIELDS", "AgentSkill", "AgentSkillBinding"]
