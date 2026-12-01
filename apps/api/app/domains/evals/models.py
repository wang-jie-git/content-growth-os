"""Immutable Agent version snapshots and reproducible offline evaluation runs (V1.1 Phase 1).

These tables are deliberately separate from ``reviews`` (one human/AI decision about a
content version). An evaluation measures an Agent configuration against a fixed suite;
it never approves content and never changes content state.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, fk, uuid_pk

EVALUATION_STATUSES = ("running", "succeeded", "failed")


class AgentVersion(Base, TimestampMixin):
    """An immutable fingerprint of the exact Agent contract used by an evaluation."""

    __tablename__ = "agent_versions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "fingerprint", name="uq_agent_version_ws_fingerprint"),
        CheckConstraint(
            "prompt_sha256 ~ '^[0-9a-f]{64}$' AND output_schema_sha256 ~ '^[0-9a-f]{64}$' "
            "AND config_sha256 ~ '^[0-9a-f]{64}$' AND fingerprint ~ '^[0-9a-f]{64}$'",
            name="ck_agent_version_sha256",
        ),
        Index("ix_agent_versions_ws_agent", "workspace_id", "agent_key", "task_type", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    agent_key: Mapped[str] = mapped_column(String(64), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    version_label: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    prompt_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    output_schema_name: Mapped[str] = mapped_column(String(160), nullable=False)
    output_schema_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    config_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="registry", nullable=False)
    # Full public contract snapshot (no secret or provider credentials).
    config_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")


class AgentEvaluation(Base, TimestampMixin):
    """One run of a fixed suite against one immutable ``agent_versions`` snapshot."""

    __tablename__ = "agent_evaluations"
    __table_args__ = (
        CheckConstraint("status IN ('running','succeeded','failed')", name="ck_agent_evaluation_status"),
        CheckConstraint("runner = 'offline_mock' AND provider = 'mock'", name="ck_agent_evaluation_offline_only"),
        CheckConstraint(
            "case_count >= 0 AND passed_count >= 0 AND failed_count >= 0 "
            "AND passed_count + failed_count <= case_count",
            name="ck_agent_evaluation_counts",
        ),
        CheckConstraint("suite_sha256 ~ '^[0-9a-f]{64}$'", name="ck_agent_evaluation_suite_sha256"),
        Index("ix_agent_evaluations_ws_created", "workspace_id", "created_at"),
        Index("ix_agent_evaluations_ws_agent", "workspace_id", "agent_key", "task_type", "created_at"),
        UniqueConstraint("workspace_id", "run_key", name="uq_agent_evaluation_ws_run_key"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    agent_version_id: Mapped[uuid.UUID] = fk("agent_versions.id", ondelete="RESTRICT")
    agent_key: Mapped[str] = mapped_column(String(64), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    suite_key: Mapped[str] = mapped_column(String(80), nullable=False)
    suite_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    rubric_version: Mapped[str] = mapped_column(String(32), nullable=False)
    runner: Mapped[str] = mapped_column(String(48), nullable=False)
    provider: Mapped[str] = mapped_column(String(48), nullable=False)
    model: Mapped[str] = mapped_column(String(96), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="running", nullable=False)
    run_key: Mapped[str] = mapped_column(String(64), nullable=False)
    case_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    passed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    average_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    case_results: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
