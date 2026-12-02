"""add citation feedback

Revision ID: 9c71c227bf86
Revises: c1f6af7c1fc9
Create Date: 2026-12-02 09:30:24.037849

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = '9c71c227bf86'
down_revision: str | Sequence[str] | None = 'c1f6af7c1fc9'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create per-citation human judgement table (ADR-0033)."""
    op.create_table(
        "agent_citation_feedback",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("workspace_id", sa.UUID(), nullable=False),
        sa.Column("task_id", sa.UUID(), nullable=False),
        sa.Column("citation_id", sa.String(length=64), nullable=False),
        sa.Column("citation_title", sa.String(length=240), server_default="", nullable=False),
        sa.Column("source_type", sa.String(length=24), nullable=False),
        sa.Column("agent_key", sa.String(length=64), nullable=False),
        sa.Column("agent_version_id", sa.UUID(), nullable=True),
        sa.Column("decision", sa.String(length=24), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("decision IN ('used','not_used','uncertain')", name="ck_agent_citation_feedback_decision"),
        sa.CheckConstraint("source_type IN ('knowledge','memory')", name="ck_agent_citation_feedback_source_type"),
        sa.ForeignKeyConstraint(["agent_version_id"], ["agent_versions.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["task_id"], ["agent_tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "task_id",
            "citation_id",
            "created_by",
            name="uq_agent_citation_feedback_ws_task_citation_user",
        ),
    )
    op.create_index("ix_agent_citation_feedback_workspace_id", "agent_citation_feedback", ["workspace_id"], unique=False)
    op.create_index("ix_agent_citation_feedback_task_id", "agent_citation_feedback", ["task_id"], unique=False)
    op.create_index("ix_agent_citation_feedback_agent_version_id", "agent_citation_feedback", ["agent_version_id"], unique=False)
    op.create_index("ix_agent_citation_feedback_created_by", "agent_citation_feedback", ["created_by"], unique=False)
    op.create_index("ix_agent_citation_feedback_ws_agent", "agent_citation_feedback", ["workspace_id", "agent_key"], unique=False)
    op.create_index(
        "ix_agent_citation_feedback_ws_citation",
        "agent_citation_feedback",
        ["workspace_id", "citation_id"],
        unique=False,
    )
    op.create_index("ix_agent_citation_feedback_ws_task", "agent_citation_feedback", ["workspace_id", "task_id"], unique=False)


def downgrade() -> None:
    """Drop per-citation human judgement table."""
    op.drop_index("ix_agent_citation_feedback_ws_task", table_name="agent_citation_feedback")
    op.drop_index("ix_agent_citation_feedback_created_by", table_name="agent_citation_feedback")
    op.drop_index("ix_agent_citation_feedback_agent_version_id", table_name="agent_citation_feedback")
    op.drop_index("ix_agent_citation_feedback_task_id", table_name="agent_citation_feedback")
    op.drop_index("ix_agent_citation_feedback_workspace_id", table_name="agent_citation_feedback")
    op.drop_index("ix_agent_citation_feedback_ws_citation", table_name="agent_citation_feedback")
    op.drop_index("ix_agent_citation_feedback_ws_agent", table_name="agent_citation_feedback")
    op.drop_table("agent_citation_feedback")
