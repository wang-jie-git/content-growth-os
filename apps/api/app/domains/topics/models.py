"""Topics: the pool that sits between an approved strategy and a written piece.

A topic is traceable by design — every row carries the strategy version and pillar it
came from, so "why does this exist" is always answerable. Scores are *editable*: the
model proposes, the operator overrides, and both are kept.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, fk, uuid_pk

TOPIC_STATUSES = ("idea", "researched", "selected", "converted", "rejected", "archived")
SCORE_DIMENSIONS = ("audience_fit", "strategy_fit", "hook_strength", "originality", "feasibility")


class Topic(Base, TimestampMixin):
    __tablename__ = "topics"
    __table_args__ = (
        CheckConstraint("status IN ('idea','researched','selected','converted','rejected','archived')", name="ck_topic_status"),
        Index("ix_topics_project_status", "project_id", "status"),
        Index("ix_topics_pillar", "pillar_id"),
        UniqueConstraint("project_id", "fingerprint", name="uq_topic_project_fingerprint"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    project_id: Mapped[uuid.UUID] = fk("content_projects.id", ondelete="CASCADE")
    pillar_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content_pillars.id", ondelete="SET NULL"), nullable=True)
    strategy_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("project_strategies.id", ondelete="SET NULL"), nullable=True)

    # --- Blueprint §7.9 field names (ADR-0004: schema follows the blueprint) ---
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    premise: Mapped[str] = mapped_column(Text, default="", nullable=False)
    audience_pain: Mapped[str] = mapped_column(Text, default="", nullable=False)
    content_goal: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    format: Mapped[str] = mapped_column(String(40), default="short_video", nullable=False)
    hook_idea: Mapped[str] = mapped_column(Text, default="", nullable=False)
    key_points: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    evidence_notes: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    cta: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # Blueprint §7.9 field. Populated as a projected view (service.project_score);
    # the additive columns below hold the model proposal, the operator override and
    # the derived total, so neither side can silently overwrite the other.
    score: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    source_refs: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    scores: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    scores_override: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    score_total: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    score_rationale: Mapped[str] = mapped_column(Text, default="", nullable=False)

    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    duplicate_of_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    similarity: Mapped[float | None] = mapped_column(nullable=True)

    status: Mapped[str] = mapped_column(String(24), default="idea", nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    task_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    selected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    converted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)


class TopicBatch(Base):
    """One generation run: keeps provenance of a whole pool in one place."""

    __tablename__ = "topic_batches"
    __table_args__ = (Index("ix_topic_batches_project", "project_id", "created_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    project_id: Mapped[uuid.UUID] = fk("content_projects.id", ondelete="CASCADE")
    plan_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    task_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    requested: Mapped[int] = mapped_column(Integer, default=8, nullable=False)
    created_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duplicates_dropped: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    research_mode: Mapped[str] = mapped_column(String(24), default="none", nullable=False)
    instruction: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
