"""Insights and reviews (blueprint §7.19 / §7.20).

There is deliberately **no experiment table**: blueprint §7 does not define one, so the
experiment lives inside ``insights.recommendations`` until the blueprint defines a home
for it. Inventing one here would repeat the drift corrected in ADR-0004.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, fk, uuid_pk

INSIGHT_STATUSES = ("new", "accepted", "dismissed", "applied")


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("review_type IN ('brand','quality','factuality','safety','user')", name="ck_review_type"),
        CheckConstraint("decision IN ('approved','needs_revision','rejected')", name="ck_review_decision"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    content_id: Mapped[uuid.UUID] = fk("contents.id", ondelete="CASCADE")
    version_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content_versions.id", ondelete="SET NULL"), nullable=True)
    reviewer_user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    review_type: Mapped[str] = mapped_column(String(32), nullable=False)
    score: Mapped[float | None] = mapped_column(Numeric)
    findings: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class Insight(Base, TimestampMixin):
    __tablename__ = "insights"
    __table_args__ = (CheckConstraint("status IN ('new','accepted','dismissed','applied')", name="ck_insight_status"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    project_id: Mapped[uuid.UUID | None] = fk("content_projects.id", nullable=True, ondelete="CASCADE")
    content_id: Mapped[uuid.UUID | None] = fk("contents.id", nullable=True, ondelete="CASCADE")
    insight_type: Mapped[str] = mapped_column(String(48), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    # The blueprint splits these three on purpose: facts must be observable,
    # hypotheses must be falsifiable, recommendations must be actionable.
    facts: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    hypotheses: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    recommendations: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    confidence: Mapped[str] = mapped_column(String(16), default="low", nullable=False)
    source_metrics_ids: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="new", nullable=False)
    task_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
