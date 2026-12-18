"""add project market/locale/buyer_type for domestic and foreign-trade operations (ADR-0043)

Revision ID: 0a7f3c2d9e41
Revises: d0e5c2bdd9f7
Create Date: 2026-12-18 09:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0a7f3c2d9e41"
down_revision: str | Sequence[str] | None = "d0e5c2bdd9f7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("content_projects", sa.Column("market", sa.String(length=40), nullable=True))
    op.add_column("content_projects", sa.Column("locale", sa.String(length=20), nullable=True))
    op.add_column("content_projects", sa.Column("buyer_type", sa.String(length=40), nullable=True))


def downgrade() -> None:
    op.drop_column("content_projects", "buyer_type")
    op.drop_column("content_projects", "locale")
    op.drop_column("content_projects", "market")
