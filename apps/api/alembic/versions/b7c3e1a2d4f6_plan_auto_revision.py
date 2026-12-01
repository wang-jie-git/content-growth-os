"""opt-in plan-level automatic revision approval

Revision ID: b7c3e1a2d4f6
Revises: 8f2c1d7a9e40
Create Date: 2026-12-01 22:10:00.000000

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = 'b7c3e1a2d4f6'
down_revision: str | Sequence[str] | None = '8f2c1d7a9e40'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('agent_task_plans', sa.Column('auto_revision_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('agent_task_plans', sa.Column('auto_revision_estimate', sa.Numeric(14, 2), nullable=True))


def downgrade() -> None:
    op.drop_column('agent_task_plans', 'auto_revision_estimate')
    op.drop_column('agent_task_plans', 'auto_revision_at')
