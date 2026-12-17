"""add contents.source_task_id for proposal idempotency

Revision ID: e07a5c3d9a11
Revises: d91f3c2a7b55
Create Date: 2026-12-17 11:40:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e07a5c3d9a11"
down_revision: str | Sequence[str] | None = "d91f3c2a7b55"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    """Remember which planner proposal produced a content row.

    Applying the same proposal item twice must not create a second draft. Matching on the
    task id is exact; matching on the title would collide on real repeats ("同款再拍一期").
    """
    op.add_column("contents", sa.Column("source_task_id", sa.UUID(), nullable=True))
    op.create_index("ix_contents_source_task", "contents", ["source_task_id"], unique=False)

def downgrade() -> None:
    op.drop_index("ix_contents_source_task", table_name="contents")
    op.drop_column("contents", "source_task_id")
