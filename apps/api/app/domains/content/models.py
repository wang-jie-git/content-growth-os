"""Content entities: a piece of work and its immutable versions.

Blueprint §7.10/§7.11. ``content_versions`` is append-only — editing creates a new
version, never rewrites an old one, so "what did I approve" is always answerable.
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

CONTENT_TYPES = ("short_video", "carousel", "article", "post", "live_outline", "other")


class Content(Base, TimestampMixin):
    __tablename__ = "contents"
    __table_args__ = (
        CheckConstraint(
            "content_type IN ('short_video','carousel','article','post','live_outline','other')",
            name="ck_content_type",
        ),
        CheckConstraint(
            "status IN ('draft','ready','in_production','production_ready','review','revision_requested',"
            "'approved','scheduled','published','analyzed','archived')",
            name="ck_content_status",
        ),
        Index("ix_contents_ws_project_status", "workspace_id", "project_id", "status"),
        Index("ix_contents_planned_publish", "planned_publish_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    project_id: Mapped[uuid.UUID] = fk("content_projects.id", ondelete="CASCADE")
    topic_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("topics.id", ondelete="SET NULL"), nullable=True)
    pillar_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content_pillars.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    content_type: Mapped[str] = mapped_column(String(40), default="short_video", nullable=False)
    platform: Mapped[str] = mapped_column(String(40), default="shipinhao", nullable=False)
    objective: Mapped[str] = mapped_column(String(80), default="awareness", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)
    planned_publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    planned_shoot_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    publish_url: Mapped[str | None] = mapped_column(Text)
    current_version_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    # Which approved brand DNA version the topic's reasoning came from (ADR-0042).
    source_dna_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Set when this row came from a planner proposal, so re-applying cannot duplicate it.
    source_task_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True, index=True)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContentVersion(Base):
    __tablename__ = "content_versions"
    __table_args__ = (UniqueConstraint("content_id", "version", name="uq_content_version"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    content_id: Mapped[uuid.UUID] = fk("contents.id", ondelete="CASCADE")
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    content_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    plain_text: Mapped[str | None] = mapped_column(Text)
    change_summary: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    task_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
