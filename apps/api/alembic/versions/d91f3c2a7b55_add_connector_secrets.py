"""add connector secrets (ADR-0042 redline 7: credentials never in settings)

Revision ID: d91f3c2a7b55
Revises: c7d4e91b6a28
Create Date: 2026-12-17 11:05:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d91f3c2a7b55"
down_revision: str | Sequence[str] | None = "c7d4e91b6a28"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    """Encrypted per-connector API keys.

    ``Workspace.settings`` is plain JSONB and must never hold a secret (ADR-0036), so the
    key lives here and only here. Non-secret configuration (enable flag, base URL, saved
    location) stays in settings where the guard already reads it.
    """
    op.create_table(
        "connector_secrets",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("connector_key", sa.String(length=48), nullable=False),
        sa.Column("encrypted_api_key", sa.Text(), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("updated_by", sa.UUID(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("workspace_id", "connector_key", name="uq_connector_secret_target"),
    )

def downgrade() -> None:
    op.drop_table("connector_secrets")
