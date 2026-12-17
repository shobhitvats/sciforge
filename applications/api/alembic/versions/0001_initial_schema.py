"""Initial Stage 1 schema matching docs/architecture/database-design.md.

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-12-16
"""
from __future__ import annotations

from alembic import op

from applications.api import models  # noqa: F401
from applications.api.db import Base

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
