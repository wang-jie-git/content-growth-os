"""unique idempotency key

Revision ID: 4ba3834b9d8e
Revises: 59ddbff01bbd
Create Date: 2026-11-29 17:41:06.425708

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '4ba3834b9d8e'
down_revision: Union[str, Sequence[str], None] = '59ddbff01bbd'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """One task per idempotency key, enforced by the database.

    The application lookup alone races: two concurrent callers both miss and both
    insert, which is how a single plan approval produced two topic batches.
    """
    # A plain index first (cheap), then the uniqueness guarantee. Partial so that the
    # many tasks without a key (None) do not collide with each other.
    op.create_index("ix_agent_tasks_idempotency_key", "agent_tasks", ["idempotency_key"], unique=False)
    op.create_index(
        "uq_agent_tasks_workspace_idem",
        "agent_tasks",
        ["workspace_id", "idempotency_key"],
        unique=True,
        postgresql_where=sa.text("idempotency_key IS NOT NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("uq_agent_tasks_workspace_idem", table_name="agent_tasks")
    op.drop_index("ix_agent_tasks_idempotency_key", table_name="agent_tasks")
