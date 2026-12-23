"""Add export batches (Phase 5).

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

import app.models

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "export_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", app.models.UTCDateTime(), nullable=False),
        sa.Column("created_by", sa.String(100), nullable=False),
    )
    with op.batch_alter_table("documents") as batch:
        batch.add_column(sa.Column("export_batch_id", sa.Integer(), nullable=True))
        batch.create_foreign_key(
            "fk_documents_export_batch_id", "export_batches", ["export_batch_id"], ["id"]
        )
        batch.create_index("ix_documents_export_batch_id", ["export_batch_id"])


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.drop_index("ix_documents_export_batch_id")
        batch.drop_constraint("fk_documents_export_batch_id", type_="foreignkey")
        batch.drop_column("export_batch_id")
    op.drop_table("export_batches")
