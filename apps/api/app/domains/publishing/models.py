"""Assets, publishing records and metrics (blueprint §7.14 / §7.15 / §7.16).

V1 deliberately has **no publishing integration**: a publishing record is a manual
statement of "I posted this, here is the link". Nothing in this module can post.

:class:`PublishRequest` is the one place that *could* post, and it is built so that it
cannot do so dishonestly: a request is born ``proposed`` on the server, only an approver
moves it forward, and execution refuses with ``blocked`` when no connector exists for the
platform. Saying "sent" without a connector would be a fake publish.
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Index, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, fk, uuid_pk

ASSET_TYPES = ("image", "video", "audio", "document", "other")


class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        CheckConstraint("asset_type IN ('image','video','audio','document','other')", name="ck_asset_type"),
        Index("ix_assets_workspace_type", "workspace_id", "asset_type"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    brand_id: Mapped[uuid.UUID | None] = fk("brands.id", nullable=True, ondelete="SET NULL")
    project_id: Mapped[uuid.UUID | None] = fk("content_projects.id", nullable=True, ondelete="CASCADE")
    content_id: Mapped[uuid.UUID | None] = fk("contents.id", nullable=True, ondelete="CASCADE")
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(120))
    size_bytes: Mapped[int | None] = mapped_column(BigInteger)
    asset_type: Mapped[str] = mapped_column(String(40), default="other", nullable=False)
    tags: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    source: Mapped[str | None] = mapped_column(Text)
    usage_rights_notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    # soft delete: the blueprint's DELETE is a soft delete
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PublishingRecord(Base):
    """A human record of a manual publish. Never created by the system itself."""

    __tablename__ = "publishing_records"
    __table_args__ = (Index("ix_publishing_content", "content_id", "published_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    content_id: Mapped[uuid.UUID] = fk("contents.id", ondelete="CASCADE")
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    post_url: Mapped[str | None] = mapped_column(Text)
    account_name: Mapped[str | None] = mapped_column(String(160))
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class PublishRequest(Base):
    """A request to publish one content item, and the record of whether it ever left.

    Status is server-controlled. The client proposes content and nothing else: there is
    no field here a caller could set to reach ``approved`` or ``sent``.
    """

    __tablename__ = "publish_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('proposed','approved','sent','blocked','cancelled','expired')",
            name="ck_publish_request_status",
        ),
        Index("ix_publish_requests_ws_status", "workspace_id", "status"),
        Index("ix_publish_requests_content", "content_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    content_id: Mapped[uuid.UUID] = fk("contents.id", ondelete="CASCADE")
    platform: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="proposed", nullable=False)
    # What exactly was approved. Frozen at propose time so a later edit to the content
    # cannot silently become what gets published under the same approval.
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, nullable=False)
    # Why it was allowed to be proposed: the readiness checks as they stood.
    readiness_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    proposed_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    approved_by: Mapped[uuid.UUID | None] = fk("users.id", nullable=True, ondelete="SET NULL")
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    external_receipt: Mapped[str | None] = mapped_column(Text)
    error_code: Mapped[str | None] = mapped_column(String(60))
    error_message: Mapped[str | None] = mapped_column(Text)
    # An old approval must not become a licence to publish stale content months later.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

class ContentMetric(Base):
    __tablename__ = "content_metrics"
    __table_args__ = (Index("ix_metrics_record_captured", "publishing_record_id", "captured_at"),)

    id: Mapped[uuid.UUID] = uuid_pk()
    workspace_id: Mapped[uuid.UUID] = fk("workspaces.id", ondelete="CASCADE")
    # nullable: account-level platform exports (抖音「作品数据」) aggregate the whole
    # account for a date range and cannot be attributed to one post.
    publishing_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("publishing_records.id", ondelete="CASCADE"), nullable=True
    )
    project_id: Mapped[uuid.UUID | None] = fk("content_projects.id", nullable=True, ondelete="CASCADE")
    platform: Mapped[str] = mapped_column(String(40), default="", nullable=False)
    metric_date: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(32), default="manual", nullable=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    views: Mapped[int | None] = mapped_column(BigInteger)
    impressions: Mapped[int | None] = mapped_column(BigInteger)
    likes: Mapped[int | None] = mapped_column(BigInteger)
    comments: Mapped[int | None] = mapped_column(BigInteger)
    shares: Mapped[int | None] = mapped_column(BigInteger)
    saves: Mapped[int | None] = mapped_column(BigInteger)
    followers_gained: Mapped[int | None] = mapped_column(BigInteger)
    avg_watch_seconds: Mapped[float | None] = mapped_column(Numeric)
    completion_rate: Mapped[float | None] = mapped_column(Numeric)
    profile_visits: Mapped[int | None] = mapped_column(BigInteger)
    leads: Mapped[int | None] = mapped_column(BigInteger)
    conversions: Mapped[int | None] = mapped_column(BigInteger)
    revenue: Mapped[float | None] = mapped_column(Numeric)
    raw_metrics: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
