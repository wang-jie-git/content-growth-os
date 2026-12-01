"""Orchestration persistence: plan graph, nodes, approvals (blueprint §27.6).

A plan is a bounded task graph. Each node is executed as a real ``agent_tasks`` row
(canonical task model, ADR-0002); the node row only adds graph semantics
(dependency, order, which artifact it consumed).
"""

from __future__ import annotations

import decimal
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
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
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, fk, uuid_pk

PLAN_STATUSES = ("planning", "awaiting_approval", "running", "paused", "succeeded", "failed", "cancelled")
NODE_STATUSES = ("pending", "queued", "running", "succeeded", "failed", "skipped", "cancelled", "waiting_human")


class AgentWorkflowVersion(Base, TimestampMixin):
    """Immutable snapshot of a server-registered workflow topology (ADR-0011)."""

    __tablename__ = "agent_workflow_versions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "workflow_key", "version", name="uq_workflow_ws_key_version"),
        CheckConstraint("version > 0", name="ck_workflow_version_positive"),
        Index("ix_workflow_versions_ws_key", "workspace_id", "workflow_key", "version"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    workflow_key: Mapped[str] = mapped_column(String(48), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    steps_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    revision_policy_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    source: Mapped[str] = mapped_column(String(24), default="builtin", nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")


class AgentTaskPlan(Base, TimestampMixin):
    __tablename__ = "agent_task_plans"
    __table_args__ = (
        CheckConstraint(
            "status IN ('planning','awaiting_approval','running','paused','succeeded','failed','cancelled')",
            name="ck_plan_status",
        ),
        Index("ix_plans_ws_status", "workspace_id", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    project_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    workflow_key: Mapped[str] = mapped_column(String(48), nullable=False)
    workflow_template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_workflow_versions.id", ondelete="SET NULL"), nullable=True
    )
    workflow_template_sha256: Mapped[str | None] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    plan_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="planning", nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    conflicts: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    warnings: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # heartbeat: a running plan must never hang forever because a completion hook was
    # lost (process restart). A reconciler re-drives stale plans.
    last_progress_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Opt-in, plan-level proof that the user approved *this exact* audited draft for
    # one automatic revision round at plan approval time. The node marker alone is
    # not sufficient: an auto-approved node must never execute without this stamp.
    auto_revision_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Worst-case token estimate for the pre-approved round, pinned before the audit
    # runs. Approval is bound to this number; no later budget headroom can widen it.
    auto_revision_estimate: Mapped[decimal.Decimal | None] = mapped_column(Numeric(14, 2))


class AgentTaskNode(Base, TimestampMixin):
    __tablename__ = "agent_task_nodes"
    __table_args__ = (
        UniqueConstraint("plan_id", "key", name="uq_node_plan_key"),
        CheckConstraint(
            "status IN ('pending','queued','running','succeeded','failed','skipped','cancelled','waiting_human')",
            name="ck_node_status",
        ),
        Index("ix_nodes_plan_order", "plan_id", "sort_order"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    plan_id: Mapped[uuid.UUID] = fk("agent_task_plans.id", ondelete="CASCADE")
    key: Mapped[str] = mapped_column(String(48), nullable=False)
    label: Mapped[str] = mapped_column(String(160), nullable=False)
    agent_key: Mapped[str] = mapped_column(String(64), nullable=False)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False)
    depends_on: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    task_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    output_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)
    skipped_reason: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentApprovalRequest(Base):
    """Human gate. ``required`` gates block downstream nodes until decided."""

    __tablename__ = "agent_approval_requests"
    __table_args__ = (
        CheckConstraint("status IN ('pending','approved','rejected')", name="ck_approval_status"),
        Index("ix_approvals_ws_status", "workspace_id", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_task_plans.id", ondelete="CASCADE"), nullable=True)
    node_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_task_nodes.id", ondelete="CASCADE"), nullable=True)
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_tasks.id", ondelete="SET NULL"), nullable=True)
    approval_type: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    detail: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    required: Mapped[bool] = mapped_column(default=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="pending", nullable=False)
    requested_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    decided_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
