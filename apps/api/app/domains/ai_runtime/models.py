"""AI runtime persistence: agent registry, tools, tasks, runs, events, usage, memory.

Canonical task model (ADR-0002): ``agent_tasks`` is the single source of truth for a
task; ``agent_task_runs`` holds each attempt; ``agent_events`` is append-only.
The blueprint's ``ai_tasks`` / ``ai_task_runs`` are realised by these tables rather
than duplicated.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, fk, uuid_pk

TASK_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")


class AgentDefinition(Base, TimestampMixin):
    """Registry entry for one Agent role (blueprint §27.4)."""

    __tablename__ = "agent_definitions"
    __table_args__ = (UniqueConstraint("workspace_id", "agent_key", name="uq_agent_ws_key"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    agent_key: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    task_types: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    output_schema_name: Mapped[str] = mapped_column(String(120), nullable=False)
    artifact_type: Mapped[str] = mapped_column(String(64), nullable=False)

    allowed_tools: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    context_profile: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    routing_policy: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)

    max_retries: Mapped[int] = mapped_column(Integer, default=2, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=180, nullable=False)
    max_tokens: Mapped[int] = mapped_column(Integer, default=4096, nullable=False)
    cost_budget_usd: Mapped[Decimal | None] = mapped_column(Numeric(10, 4))

    prompt_version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)
    quality_threshold: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    human_review_policy: Mapped[str] = mapped_column(String(32), default="L1", nullable=False)
    prohibited_actions: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)


class AgentTool(Base, TimestampMixin):
    """Tool Registry entry (blueprint §27.9). Deny by default."""

    __tablename__ = "agent_tools"

    id: Mapped[uuid.UUID] = uuid_pk()
    tool_key: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False)
    risk: Mapped[str] = mapped_column(String(32), nullable=False)  # read | propose_write | human_confirmed_write | restricted
    input_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    output_schema: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    __table_args__ = (
        UniqueConstraint("tool_key", name="uq_tool_key"),
        CheckConstraint(
            "risk IN ('read','propose_write','human_confirmed_write','restricted')",
            name="ck_tool_risk",
        ),
    )


class AgentTask(Base, TimestampMixin):
    """Canonical task record. Every AI operation is one of these."""

    __tablename__ = "agent_tasks"
    __table_args__ = (
        CheckConstraint("status IN ('queued','running','succeeded','failed','cancelled')", name="ck_task_status"),
        Index("ix_agent_tasks_ws_status", "workspace_id", "status", "created_at"),
        Index("ix_agent_tasks_agent", "workspace_id", "agent_key", "created_at"),
        # Declared here so the model and the database agree: this partial unique index
        # was added by hand in a migration, and without it here `alembic check` reports
        # the index as an unexpected removal on every run.
        Index(
            "uq_agent_tasks_workspace_idem",
            "workspace_id",
            "idempotency_key",
            unique=True,
            postgresql_where=text("idempotency_key IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    project_id: Mapped[uuid.UUID | None] = mapped_column(PGUUID(as_uuid=True), nullable=True)
    subject_type: Mapped[str] = mapped_column(String(48), default="none", nullable=False)
    subject_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)

    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_key: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), default="v1", nullable=False)

    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False)
    # Enforced by a partial unique index (see the migration). Without the DB constraint
    # the application-level lookup races: two concurrent callers both miss and both
    # insert, which is how one approval produced two topics.
    idempotency_key: Mapped[str | None] = mapped_column(String(120), index=True)
    input_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    context_refs: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    output_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    artifact_type: Mapped[str | None] = mapped_column(String(64))
    artifact_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)

    model_provider: Mapped[str | None] = mapped_column(String(80))
    model_name: Mapped[str | None] = mapped_column(String(120))
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)

    error_code: Mapped[str | None] = mapped_column(String(80))
    error_message: Mapped[str | None] = mapped_column(Text)
    warnings: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(BigInteger)

    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    cost_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 6))

    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AgentTaskRun(Base):
    __tablename__ = "agent_task_runs"
    __table_args__ = (UniqueConstraint("task_id", "attempt", name="uq_task_attempt"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    task_id: Mapped[uuid.UUID] = fk("agent_tasks.id", ondelete="CASCADE")
    attempt: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    context_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    prompt_text: Mapped[str | None] = mapped_column(Text)
    raw_output: Mapped[str | None] = mapped_column(Text)
    output_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    validation_repair_attempted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(BigInteger)


class AgentEvent(Base):
    """Append-only lifecycle log for tasks."""

    __tablename__ = "agent_events"
    __table_args__ = (Index("ix_agent_events_task", "task_id", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    task_id: Mapped[uuid.UUID] = fk("agent_tasks.id", ondelete="CASCADE")
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AgentToolRun(Base):
    __tablename__ = "agent_tool_runs"
    __table_args__ = (Index("ix_tool_runs_task", "task_id", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    task_id: Mapped[uuid.UUID | None] = fk("agent_tasks.id", nullable=True, ondelete="SET NULL")
    tool_key: Mapped[str] = mapped_column(String(80), nullable=False)
    arguments: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)  # ok | denied | error
    output_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AgentUsageRecord(Base):
    __tablename__ = "agent_usage_records"
    __table_args__ = (
        Index("ix_usage_ws_created", "workspace_id", "created_at"),
        Index("ix_usage_ws_model_created", "workspace_id", "model", "created_at"),
        Index("ix_usage_ws_agent_created", "workspace_id", "agent_key", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    task_id: Mapped[uuid.UUID] = fk("agent_tasks.id", ondelete="CASCADE")
    provider: Mapped[str] = mapped_column(String(80), nullable=False)
    model: Mapped[str] = mapped_column(String(120), nullable=False)
    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)
    fallback_used: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(120))
    # Immutable evidence captured when the call happened. Rates are nullable because
    # "provider did not report usage" and "no price configured" are not zero.
    model_tier: Mapped[str | None] = mapped_column(String(16))
    agent_key: Mapped[str | None] = mapped_column(String(64))
    input_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8))
    output_cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(14, 8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class AgentMemory(Base, TimestampMixin):
    """Scoped, provenance-carrying memory (blueprint §27.10)."""

    __tablename__ = "agent_memories"
    __table_args__ = (
        CheckConstraint(
            "memory_type IN ('working','project','brand','production','growth')",
            name="ck_memory_type",
        ),
        CheckConstraint(
            "approval_status IN ('proposed','approved','rejected','expired')",
            name="ck_memory_status",
        ),
        Index("ix_memories_ws_scope", "workspace_id", "memory_type", "approval_status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    memory_type: Mapped[str] = mapped_column(String(24), nullable=False)
    scope_type: Mapped[str] = mapped_column(String(48), nullable=False)
    scope_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    provenance: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    confidence: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    approval_status: Mapped[str] = mapped_column(String(16), default="proposed", nullable=False)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    source_task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
