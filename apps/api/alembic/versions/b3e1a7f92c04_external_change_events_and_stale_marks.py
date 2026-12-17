"""external change events and stale marks (ADR-0042 redline 12)

Revision ID: b3e1a7f92c04
Revises: 079adf50cdc8
Create Date: 2026-12-17 09:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "b3e1a7f92c04"
down_revision: str | Sequence[str] | None = "079adf50cdc8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    """Record external fact changes and the objects they invalidate.

    Also persists the brand DNA version each derived artifact was built from, without
    which a change cannot be traced to the objects that reference it.
    """
    op.create_table(
        "external_change_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        # What kind of external fact changed. Kept as a free string plus a check
        # constraint so new sources can be added by migration without code churn.
        sa.Column("change_type", sa.String(length=48), nullable=False),
        sa.Column("entity_type", sa.String(length=48), nullable=False),
        sa.Column("entity_id", sa.UUID(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("actor_user_id", sa.UUID(), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "change_type IN ('brand_profile_approved','brand_facts_updated',"
            "'platform_rule_updated','reference_account_updated')",
            name="ck_external_change_type",
        ),
    )
    op.create_index(
        "ix_external_change_ws_occurred",
        "external_change_events",
        ["workspace_id", "occurred_at"],
        unique=False,
    )

    op.create_table(
        "stale_marks",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("event_id", sa.UUID(), nullable=False),
        sa.Column("object_type", sa.String(length=48), nullable=False),
        sa.Column("object_id", sa.UUID(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        # Clearing is a human action that must leave its basis behind (redline 12).
        # Old marks are never deleted, so the invalidation chain stays auditable.
        sa.Column("cleared_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cleared_by", sa.UUID(), nullable=True),
        sa.Column("cleared_basis", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["event_id"], ["external_change_events.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["cleared_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("status IN ('needs_recheck','cleared')", name="ck_stale_mark_status"),
        sa.CheckConstraint(
            "object_type IN ('project_strategy','content')", name="ck_stale_mark_object_type"
        ),
        # One mark per (event, object): cascading twice must not duplicate.
        sa.UniqueConstraint("event_id", "object_type", "object_id", name="uq_stale_mark_target"),
    )
    op.create_index("ix_stale_marks_ws_status", "stale_marks", ["workspace_id", "status"], unique=False)
    op.create_index("ix_stale_marks_object", "stale_marks", ["object_type", "object_id"], unique=False)

    op.add_column("project_strategies", sa.Column("source_dna_version", sa.Integer(), nullable=True))
    op.add_column("contents", sa.Column("source_dna_version", sa.Integer(), nullable=True))

def downgrade() -> None:
    op.drop_column("contents", "source_dna_version")
    op.drop_column("project_strategies", "source_dna_version")
    op.drop_index("ix_stale_marks_object", table_name="stale_marks")
    op.drop_index("ix_stale_marks_ws_status", table_name="stale_marks")
    op.drop_table("stale_marks")
    op.drop_index("ix_external_change_ws_occurred", table_name="external_change_events")
    op.drop_table("external_change_events")
