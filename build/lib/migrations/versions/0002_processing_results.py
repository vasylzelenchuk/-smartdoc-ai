"""Add processing result columns (Phase 3).

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

import app.models

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.add_column(sa.Column("extracted_text", sa.Text(), nullable=True))
        batch.add_column(sa.Column("extraction", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("issues", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("processed_at", app.models.UTCDateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        for column in ("processed_at", "issues", "extraction", "extracted_text"):
            batch.drop_column(column)
