"""per-call usage attribution and optional cost evidence

Revision ID: 8f2c1d7a9e40
Revises: 0f1e2d3c4b5a
Create Date: 2026-12-01 19:20:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '8f2c1d7a9e40'
down_revision: str | Sequence[str] | None = '0f1e2d3c4b5a'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Attribute each provider call to its Agent/tier and persist priced cost evidence."""
    op.add_column("agent_usage_records", sa.Column("model_tier", sa.String(length=16), nullable=True))
    op.add_column("agent_usage_records", sa.Column("agent_key", sa.String(length=64), nullable=True))
    op.add_column("agent_usage_records", sa.Column("input_cost_usd", sa.Numeric(14, 8), nullable=True))
    op.add_column("agent_usage_records", sa.Column("output_cost_usd", sa.Numeric(14, 8), nullable=True))
    op.create_index(
        "ix_usage_ws_created",
        "agent_usage_records",
        ["workspace_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_usage_ws_model_created",
        "agent_usage_records",
        ["workspace_id", "model", "created_at"],
        unique=False,
    )
    op.create_index(
        "ix_usage_ws_agent_created",
        "agent_usage_records",
        ["workspace_id", "agent_key", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_usage_ws_agent_created", table_name="agent_usage_records")
    op.drop_index("ix_usage_ws_model_created", table_name="agent_usage_records")
    op.drop_index("ix_usage_ws_created", table_name="agent_usage_records")
    op.drop_column("agent_usage_records", "output_cost_usd")
    op.drop_column("agent_usage_records", "input_cost_usd")
    op.drop_column("agent_usage_records", "agent_key")
    op.drop_column("agent_usage_records", "model_tier")
