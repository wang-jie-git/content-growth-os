"""add revision to in-place draft editors (ADR-0042 redline 2, minimal scope)

Revision ID: c7d4e91b6a28
Revises: b3e1a7f92c04
Create Date: 2026-12-17 10:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7d4e91b6a28"
down_revision: str | Sequence[str] | None = "b3e1a7f92c04"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

def upgrade() -> None:
    """Optimistic-concurrency counters for the two rows edited in place.

    Every other write in CGOS appends a new row, so a lost update is impossible there.
    These two — a draft strategy and a draft brand DNA — are the only places where two
    editors on the same screen can silently overwrite each other.
    """
    op.add_column("project_strategies", sa.Column("revision", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("brand_profiles", sa.Column("revision", sa.Integer(), nullable=False, server_default="0"))

def downgrade() -> None:
    op.drop_column("brand_profiles", "revision")
    op.drop_column("project_strategies", "revision")
