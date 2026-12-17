"""Brand Center persistence: brands, versioned brand profiles, interview state."""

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

BRAND_STATUSES = ("active", "archived")
PROFILE_STATUSES = ("draft", "approved", "superseded")


class Brand(Base, TimestampMixin):
    __tablename__ = "brands"
    __table_args__ = (
        CheckConstraint("status IN ('active','archived')", name="ck_brand_status"),
        Index("ix_brands_ws_status", "workspace_id", "status"),
        UniqueConstraint("workspace_id", "name", name="uq_brand_ws_name"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    industry: Mapped[str | None] = mapped_column(String(120))
    website: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    # Human-entered brand facts (Basics / Audience / Products / Proof / Constraints…).
    # AI never writes here directly — only via a profile version the user approves.
    facts: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BrandProfile(Base):
    """Immutable snapshot of brand DNA. Approving one supersedes the previous approved one."""

    __tablename__ = "brand_profiles"
    __table_args__ = (
        UniqueConstraint("brand_id", "version", name="uq_profile_brand_version"),
        CheckConstraint("status IN ('draft','approved','superseded')", name="ck_profile_status"),
        Index("ix_profiles_brand_status", "brand_id", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    brand_id: Mapped[uuid.UUID] = fk("brands.id", ondelete="CASCADE")
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    profile_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    completeness: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    # Blueprint §7.5 declares ``approved BOOLEAN``. We keep that column as the
    # authoritative flag (ADR-0004) and derive ``status`` from it for display and for
    # the single-approved invariant (``superseded`` is an additive state, not a
    # replacement for the blueprint field).
    approved: Mapped[bool] = mapped_column(default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)  # manual | ai | restored
    task_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    restored_from_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    # Bumped on every in-place draft edit so a stale save cannot silently win.
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class BrandInterview(Base, TimestampMixin):
    """Stepwise interview state. Skippable; never blocks profile generation."""

    __tablename__ = "brand_interviews"

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    brand_id: Mapped[uuid.UUID] = fk("brands.id", ondelete="CASCADE")
    status: Mapped[str] = mapped_column(String(24), default="active", nullable=False)
    questions: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    answers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, nullable=False)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


__all__ = ["Brand", "BrandInterview", "BrandProfile"]
