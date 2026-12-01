"""revision loop node metadata

Revision ID: 0f1e2d3c4b5a
Revises: 3d320673298e
Create Date: 2026-12-01 17:36:27.369527

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '0f1e2d3c4b5a'
down_revision: Union[str, Sequence[str], None] = '3d320673298e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Attach bounded loop bookkeeping to plan nodes."""
    op.add_column(
        "agent_task_nodes",
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("agent_task_nodes", "metadata_json")
