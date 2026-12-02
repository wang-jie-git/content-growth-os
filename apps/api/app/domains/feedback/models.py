"""Persisted human feedback for completed AI tasks (ADR-0010).

A row is intentionally not a content review and not an evaluation result. It records
what a person thought about one task output, tied to the actual task/version so later
analysis can explain differences without pretending the feedback trained the Agent.
"""

from __future__ import annotations

import uuid

from sqlalchemy import CheckConstraint, Index, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, fk, uuid_pk

FEEDBACK_RATINGS = ("useful", "not_useful")
FEEDBACK_OUTCOMES = ("accepted", "rejected", "edited", "reported", "none")
CITATION_DECISIONS = ("used", "not_used", "uncertain")
CITATION_SOURCE_TYPES = ("knowledge", "memory")


class AgentFeedback(Base, TimestampMixin):
    __tablename__ = "agent_feedback"
    __table_args__ = (
        UniqueConstraint("workspace_id", "task_id", "created_by", name="uq_agent_feedback_ws_task_user"),
        CheckConstraint("rating IN ('useful','not_useful')", name="ck_agent_feedback_rating"),
        CheckConstraint(
            "outcome IN ('accepted','rejected','edited','reported','none')",
            name="ck_agent_feedback_outcome",
        ),
        Index("ix_agent_feedback_ws_created", "workspace_id", "created_at"),
        Index("ix_agent_feedback_ws_version", "workspace_id", "agent_version_id"),
        Index("ix_agent_feedback_ws_agent", "workspace_id", "agent_key"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    task_id: Mapped[uuid.UUID] = fk("agent_tasks.id", ondelete="CASCADE")
    agent_key: Mapped[str] = mapped_column(String(64), nullable=False)
    # Resolved by the server from the task execution record. Null means the task has no
    # immutable version snapshot; such feedback is counted separately, never backfilled.
    agent_version_id: Mapped[uuid.UUID | None] = fk("agent_versions.id", nullable=True, ondelete="RESTRICT")
    rating: Mapped[str] = mapped_column(String(24), nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), default="none", nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = fk("users.id", nullable=False, ondelete="CASCADE")


class AgentCitationFeedback(Base, TimestampMixin):
    """Operator judgement that a shown citation was actually used (ADR-0033).

    This is not causal attribution and is never produced by the model. It records a
    human decision about one citation in one completed task, attributed to the Agent
    version that actually ran when that information is available.
    """

    __tablename__ = "agent_citation_feedback"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "task_id",
            "citation_id",
            "created_by",
            name="uq_agent_citation_feedback_ws_task_citation_user",
        ),
        CheckConstraint(
            "decision IN ('used','not_used','uncertain')",
            name="ck_agent_citation_feedback_decision",
        ),
        CheckConstraint(
            "source_type IN ('knowledge','memory')",
            name="ck_agent_citation_feedback_source_type",
        ),
        Index("ix_agent_citation_feedback_ws_agent", "workspace_id", "agent_key"),
        Index("ix_agent_citation_feedback_ws_citation", "workspace_id", "citation_id"),
        Index("ix_agent_citation_feedback_ws_task", "workspace_id", "task_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    task_id: Mapped[uuid.UUID] = fk("agent_tasks.id", ondelete="CASCADE")
    citation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    citation_title: Mapped[str] = mapped_column(String(240), default="", nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    agent_key: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_version_id: Mapped[uuid.UUID | None] = fk("agent_versions.id", nullable=True, ondelete="RESTRICT")
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID] = fk("users.id", nullable=False, ondelete="CASCADE")
