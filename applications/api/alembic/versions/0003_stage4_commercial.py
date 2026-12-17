"""Stage 4 commercial schema additions: monthly_run_quota on organizations and comments table.

Revision ID: 0003_stage4_commercial
Revises: 0002_stage3_pilot
Create Date: 2026-12-17
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003_stage4_commercial"
down_revision = "0002_stage3_pilot"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    org_cols = {col["name"] for col in inspector.get_columns("organizations")}
    if "monthly_run_quota" not in org_cols:
        with op.batch_alter_table("organizations") as batch_op:
            batch_op.add_column(
                sa.Column("monthly_run_quota", sa.Integer(), nullable=False, server_default="100")
            )

    if "comments" not in inspector.get_table_names():
        op.create_table(
            "comments",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("project_id", sa.String(length=36), nullable=False),
            sa.Column("target_type", sa.String(length=32), nullable=False),
            sa.Column("target_id", sa.String(length=36), nullable=False),
            sa.Column("body_md", sa.Text(), nullable=False),
            sa.Column("author_id", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
            sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_comments_project_id", "comments", ["project_id"], unique=False)
        op.create_index("ix_comments_target_id", "comments", ["target_id"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "comments" in inspector.get_table_names():
        op.drop_index("ix_comments_target_id", table_name="comments")
        op.drop_index("ix_comments_project_id", table_name="comments")
        op.drop_table("comments")

    org_cols = {col["name"] for col in inspector.get_columns("organizations")}
    if "monthly_run_quota" in org_cols:
        with op.batch_alter_table("organizations") as batch_op:
            batch_op.drop_column("monthly_run_quota")
