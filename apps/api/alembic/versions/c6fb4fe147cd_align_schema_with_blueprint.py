"""align schema with blueprint

Phase 4/5 schemas had drifted from BLUEPRINT-V1.0.md §7.5 / §7.9. This migration
restores the blueprint field names and carries existing data across.

Revision ID: c6fb4fe147cd
Revises: 597d01b53159
Create Date: 2026-11-29 14:19:43.172157
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "c6fb4fe147cd"
down_revision: Union[str, Sequence[str], None] = "597d01b53159"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ---- brand_profiles: restore the blueprint's approved BOOLEAN ----
    op.add_column("brand_profiles", sa.Column("approved", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.execute("UPDATE brand_profiles SET approved = (status = 'approved')")
    op.alter_column("brand_profiles", "approved", server_default=None)

    # ---- topics: add blueprint columns (nullable first, so data can move) ----
    for name, coltype in (
        ("premise", sa.Text()),
        ("audience_pain", sa.Text()),
        ("content_goal", sa.String(length=80)),
        ("hook_idea", sa.Text()),
        ("cta", sa.Text()),
    ):
        op.add_column("topics", sa.Column(name, coltype, nullable=True))
    for name in ("key_points", "evidence_notes", "score", "source_refs"):
        op.add_column("topics", sa.Column(name, postgresql.JSONB(astext_type=sa.Text()), nullable=True))

    # ---- carry the data across (旧列 -> 新列) ----
    op.execute("UPDATE topics SET premise = COALESCE(angle, '')")
    # audience_pain is new in the blueprint schema; there is no legacy column to copy,
    # so it starts empty and is filled by the planner on the next generation.
    op.execute("UPDATE topics SET audience_pain = ''")
    op.execute("UPDATE topics SET hook_idea = COALESCE(hook, '')")
    op.execute("UPDATE topics SET content_goal = COALESCE(objective, '')")
    op.execute("UPDATE topics SET key_points = COALESCE(talking_points, '[]'::jsonb)")
    op.execute("UPDATE topics SET evidence_notes = COALESCE(evidence, '[]'::jsonb)")
    op.execute("UPDATE topics SET cta = ''")
    op.execute("UPDATE topics SET source_refs = '[]'::jsonb")
    op.execute(
        """
        UPDATE topics SET score = jsonb_build_object(
            'dimensions', COALESCE(scores, '{}'::jsonb),
            'proposed', COALESCE(scores, '{}'::jsonb),
            'overridden', COALESCE(scores_override, '{}'::jsonb),
            'total', COALESCE(score_total, 0),
            'explanation', COALESCE(score_rationale, '')
        )
        """
    )

    # ---- tighten to NOT NULL now that every row is filled ----
    for name, coltype in (
        ("premise", sa.Text()),
        ("audience_pain", sa.Text()),
        ("content_goal", sa.String(length=80)),
        ("hook_idea", sa.Text()),
        ("cta", sa.Text()),
    ):
        op.alter_column("topics", name, nullable=False, server_default=sa.text("''"))
        op.alter_column("topics", name, server_default=None)
    for name, default in (
        ("key_points", "'[]'::jsonb"),
        ("evidence_notes", "'[]'::jsonb"),
        ("score", "'{}'::jsonb"),
        ("source_refs", "'[]'::jsonb"),
    ):
        op.alter_column("topics", name, nullable=False, server_default=sa.text(default))
        op.alter_column("topics", name, server_default=None)

    op.alter_column("topics", "title", existing_type=sa.VARCHAR(length=240), type_=sa.String(length=300), existing_nullable=False)
    op.alter_column("topics", "format", existing_type=sa.VARCHAR(length=48), type_=sa.String(length=40), existing_nullable=False)

    # ---- drop the drifted names LAST, after their data has been copied ----
    for old in ("objective", "hook", "talking_points", "evidence", "angle"):
        op.drop_column("topics", old)


def downgrade() -> None:
    op.add_column("topics", sa.Column("angle", sa.TEXT(), autoincrement=False, nullable=True))
    op.add_column("topics", sa.Column("evidence", postgresql.JSONB(astext_type=sa.Text()), autoincrement=False, nullable=True))
    op.add_column("topics", sa.Column("talking_points", postgresql.JSONB(astext_type=sa.Text()), autoincrement=False, nullable=True))
    op.add_column("topics", sa.Column("hook", sa.TEXT(), autoincrement=False, nullable=True))
    op.add_column("topics", sa.Column("objective", sa.VARCHAR(length=48), autoincrement=False, nullable=True))

    op.execute("UPDATE topics SET angle = premise")
    op.execute("UPDATE topics SET hook = hook_idea")
    op.execute("UPDATE topics SET objective = content_goal")
    op.execute("UPDATE topics SET talking_points = key_points")
    op.execute("UPDATE topics SET evidence = evidence_notes")

    for name in ("angle", "evidence", "talking_points", "hook", "objective"):
        op.alter_column("topics", name, nullable=False)

    op.alter_column("topics", "format", existing_type=sa.String(length=40), type_=sa.VARCHAR(length=48), existing_nullable=False)
    op.alter_column("topics", "title", existing_type=sa.String(length=300), type_=sa.VARCHAR(length=240), existing_nullable=False)
    for name in ("source_refs", "score", "cta", "evidence_notes", "key_points", "hook_idea", "content_goal", "audience_pain", "premise"):
        op.drop_column("topics", name)
    op.drop_column("brand_profiles", "approved")
