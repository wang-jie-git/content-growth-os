"""External change events and stale marks (ADR-0042, LEPS redline 12).

An external fact changing does not by itself invalidate work. What invalidates work is
work that was built on the old fact. This module records both halves: the change, and
every derived object it leaves needing re-check.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, fk, uuid_pk

CHANGE_TYPES = (
    "brand_profile_approved",
    "brand_facts_updated",
    "platform_rule_updated",
    "reference_account_updated",
)
STALE_OBJECT_TYPES = ("project_strategy", "content")
STALE_STATUSES = ("needs_recheck", "cleared")

class ExternalChangeEvent(Base):
    """One immutable record of an external fact changing.

    Marks point back here so a blocked approval can say *which* change caused it.
    """

    __tablename__ = "external_change_events"
    __table_args__ = (
        CheckConstraint(
            "change_type IN ('brand_profile_approved','brand_facts_updated',"
            "'platform_rule_updated','reference_account_updated')",
            name="ck_external_change_type",
        ),
        Index("ix_external_change_ws_occurred", "workspace_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    change_type: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(48), nullable=False)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    summary: Mapped[str | None] = mapped_column(Text)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

class StaleMark(Base, TimestampMixin):
    """A derived object invalidated by an external change, until a human re-checks it.

    ``cleared`` marks are retained, never deleted, so the invalidation history stays
    auditable and a later reader can see what was once in question.
    """

    __tablename__ = "stale_marks"
    __table_args__ = (
        CheckConstraint("status IN ('needs_recheck','cleared')", name="ck_stale_mark_status"),
        CheckConstraint("object_type IN ('project_strategy','content')", name="ck_stale_mark_object_type"),
        UniqueConstraint("event_id", "object_type", "object_id", name="uq_stale_mark_target"),
        Index("ix_stale_marks_ws_status", "workspace_id", "status"),
        Index("ix_stale_marks_object", "object_type", "object_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    event_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("external_change_events.id", ondelete="CASCADE"), nullable=False, index=True
    )
    object_type: Mapped[str] = mapped_column(String(48), nullable=False)
    object_id: Mapped[uuid.UUID] = mapped_column(nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="needs_recheck", nullable=False)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    cleared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cleared_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    cleared_basis: Mapped[str | None] = mapped_column(Text)
