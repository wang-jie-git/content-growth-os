"""Knowledge items (ADR-0005).

Scope is a three-level tree with inheritance: a project query sees
``project ∪ its brand ∪ workspace``. ``workspace`` is where cross-brand sharing lives.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, fk, uuid_pk

SCOPE_TYPES = ("workspace", "brand", "project")
KNOWLEDGE_STATUSES = ("proposed", "approved", "rejected", "archived")
# Blueprint §11.22 knowledge categories.
KNOWLEDGE_CATEGORIES = ("brand", "audience", "creative", "production", "performance")
SOURCE_TYPES = ("insight", "review", "content", "manual")


class KnowledgeItem(Base, TimestampMixin):
    __tablename__ = "knowledge_items"
    __table_args__ = (
        CheckConstraint("scope_type IN ('workspace','brand','project')", name="ck_knowledge_scope"),
        CheckConstraint("status IN ('proposed','approved','rejected','archived')", name="ck_knowledge_status"),
        CheckConstraint(
            "category IN ('brand','audience','creative','production','performance')",
            name="ck_knowledge_category",
        ),
        CheckConstraint("source_type IN ('insight','review','content','manual')", name="ck_knowledge_source"),
        # a scoped item without its id would silently become workspace-wide
        CheckConstraint(
            "(scope_type = 'workspace' AND scope_id IS NULL) OR (scope_type <> 'workspace' AND scope_id IS NOT NULL)",
            name="ck_knowledge_scope_id",
        ),
        Index("ix_knowledge_scope", "workspace_id", "scope_type", "scope_id", "status"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    scope_type: Mapped[str] = mapped_column(String(16), default="workspace", nullable=False)
    scope_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    category: Mapped[str] = mapped_column(String(24), nullable=False)
    title: Mapped[str] = mapped_column(String(240), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # Why it is believed: which insights/reviews/contents produced it.
    source_type: Mapped[str] = mapped_column(String(16), nullable=False)
    source_ids: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    confidence: Mapped[str] = mapped_column(String(16), default="low", nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="proposed", nullable=False)
    owner_user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # ADR-0032: optional deployment-generated vector. JSONB avoids a pgvector hard dependency;
    # absence means lexical retrieval remains available.
    embedding: Mapped[list[float] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(80), nullable=True)
    approved_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    task_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
