"""Stage 3 pilot schema additions: compute_target_id on workflow_runs and plugin_reviews table.

Revision ID: 0002_stage3_pilot
Revises: 0001_initial_schema
Create Date: 2026-12-17
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_stage3_pilot"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    run_cols = {col["name"] for col in inspector.get_columns("workflow_runs")}
    if "compute_target_id" not in run_cols:
        with op.batch_alter_table("workflow_runs") as batch_op:
            batch_op.add_column(sa.Column("compute_target_id", sa.String(length=36), nullable=True))
            batch_op.create_foreign_key(
                "fk_workflow_runs_compute_target_id",
                "compute_targets",
                ["compute_target_id"],
                ["id"],
                ondelete="SET NULL",
            )

    if "plugin_reviews" not in inspector.get_table_names():
        op.create_table(
            "plugin_reviews",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("plugin_key", sa.String(length=120), nullable=False),
            sa.Column("plugin_version", sa.String(length=40), nullable=False),
            sa.Column("reviewer_name", sa.String(length=200), nullable=False),
            sa.Column("reviewer_affiliation", sa.String(length=200), nullable=False),
            sa.Column("reviewer_orcid", sa.String(length=64), nullable=False),
            sa.Column("decision", sa.String(length=32), nullable=False),
            sa.Column("recommended_level", sa.Integer(), nullable=False),
            sa.Column("notes_md", sa.Text(), nullable=False),
            sa.Column("evidence_report_sha256", sa.String(length=64), nullable=False),
            sa.Column("recorded_by", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["recorded_by"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("ix_plugin_reviews_plugin_key", "plugin_reviews", ["plugin_key"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    if "plugin_reviews" in inspector.get_table_names():
        op.drop_index("ix_plugin_reviews_plugin_key", table_name="plugin_reviews")
        op.drop_table("plugin_reviews")

    run_cols = {col["name"] for col in inspector.get_columns("workflow_runs")}
    if "compute_target_id" in run_cols:
        with op.batch_alter_table("workflow_runs") as batch_op:
            batch_op.drop_column("compute_target_id")
