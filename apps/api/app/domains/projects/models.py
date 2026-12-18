"""Content projects, strategies and pillars.

A project is the unit that turns an approved Brand DNA into a *plan*:
objective → strategy (versioned, approved) → pillars (entities) → topics (Phase 4).
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Date,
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

OBJECTIVES = ("awareness", "engagement", "leads", "sales", "education", "community", "other")
PROJECT_STATUSES = ("planning", "active", "paused", "completed", "archived")
STRATEGY_STATUSES = ("draft", "approved", "superseded")
PLATFORMS = (
    "xiaohongshu",
    "douyin",
    "shipinhao",
    "bilibili",
    "wechat_oa",
    "weibo",
    "tiktok",
    "facebook",
    "youtube",
    "instagram",
    "reddit",
    "linkedin",
    "website",
    "other",
)
MARKETS = ("domestic", "asia", "africa", "latam", "middle_east", "global")
BUYER_TYPES = ("b2b_importer", "distributor", "retailer", "end_consumer", "other")


class ContentProject(Base, TimestampMixin):
    __tablename__ = "content_projects"
    __table_args__ = (
        CheckConstraint("status IN ('planning','active','paused','completed','archived')", name="ck_project_status"),
        CheckConstraint(
            "objective IN ('awareness','engagement','leads','sales','education','community','other')",
            name="ck_project_objective",
        ),
        Index("ix_projects_ws_status", "workspace_id", "status"),
        UniqueConstraint("workspace_id", "name", name="uq_project_ws_name"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    brand_id: Mapped[uuid.UUID] = fk("brands.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    objective: Mapped[str] = mapped_column(String(80), default="awareness", nullable=False)
    primary_platform: Mapped[str] = mapped_column(String(40), default="xiaohongshu", nullable=False)
    market: Mapped[str | None] = mapped_column(String(40))
    locale: Mapped[str | None] = mapped_column(String(20))
    buyer_type: Mapped[str | None] = mapped_column(String(40))
    target_audience: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    cadence: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    success_metrics: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="planning", nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ProjectStrategy(Base):
    """Immutable strategy version. Same single-approved invariant as Brand DNA."""

    __tablename__ = "project_strategies"
    __table_args__ = (
        UniqueConstraint("project_id", "version", name="uq_strategy_project_version"),
        CheckConstraint("status IN ('draft','approved','superseded')", name="ck_strategy_status"),
        Index("ix_strategies_project_status", "project_id", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    project_id: Mapped[uuid.UUID] = fk("content_projects.id", ondelete="CASCADE")
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    strategy_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    checks: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    task_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    plan_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    # Which approved brand DNA version this strategy was reasoned from (ADR-0042).
    source_dna_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Bumped on every in-place draft edit so a stale save cannot silently win.
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContentPillar(Base, TimestampMixin):
    __tablename__ = "content_pillars"
    __table_args__ = (Index("ix_pillars_project", "project_id", "priority"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    project_id: Mapped[uuid.UUID] = fk("content_projects.id", ondelete="CASCADE")
    strategy_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("project_strategies.id", ondelete="SET NULL"), nullable=True)
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    objective: Mapped[str] = mapped_column(String(80), default="awareness", nullable=False)
    objective_code: Mapped[str] = mapped_column(String(24), default="other", nullable=False)
    target_audience: Mapped[str] = mapped_column(Text, default="", nullable=False)
    formats: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
