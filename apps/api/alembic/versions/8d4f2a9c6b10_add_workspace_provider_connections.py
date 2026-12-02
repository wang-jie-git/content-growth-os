"""add workspace provider connections

Revision ID: 8d4f2a9c6b10
Revises: 9c71c227bf86
Create Date: 2026-12-02 13:10:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8d4f2a9c6b10"
down_revision: str | Sequence[str] | None = "9c71c227bf86"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create encrypted workspace-owned provider connection table (ADR-0036)."""
    op.create_table(
        "workspace_provider_connections",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("base_url", sa.String(length=512), nullable=False),
        sa.Column("encrypted_api_key", sa.Text(), nullable=False),
        sa.Column("default_model", sa.String(length=120), nullable=False),
        sa.Column("fast_model", sa.String(length=120), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("updated_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("provider = 'openai_compatible'", name="ck_workspace_provider_connection_provider"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", name="uq_workspace_provider_connection_workspace"),
    )
    op.create_index(
        "ix_workspace_provider_connections_ws_enabled",
        "workspace_provider_connections",
        ["workspace_id", "enabled"],
        unique=False,
    )
    op.create_index(
        "ix_workspace_provider_connections_workspace_id",
        "workspace_provider_connections",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_workspace_provider_connections_created_by",
        "workspace_provider_connections",
        ["created_by"],
        unique=False,
    )
    op.create_index(
        "ix_workspace_provider_connections_updated_by",
        "workspace_provider_connections",
        ["updated_by"],
        unique=False,
    )


def downgrade() -> None:
    """Drop workspace provider connection table."""
    op.drop_index("ix_workspace_provider_connections_updated_by", table_name="workspace_provider_connections")
    op.drop_index("ix_workspace_provider_connections_created_by", table_name="workspace_provider_connections")
    op.drop_index("ix_workspace_provider_connections_workspace_id", table_name="workspace_provider_connections")
    op.drop_index("ix_workspace_provider_connections_ws_enabled", table_name="workspace_provider_connections")
    op.drop_table("workspace_provider_connections")
