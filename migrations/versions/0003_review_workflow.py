"""Add review workflow: current field values, optimistic locking, audit events (Phase 4).

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

import app.models

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch:
        batch.add_column(sa.Column("fields", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("version", sa.Integer(), nullable=False, server_default="1"))

    # Existing processed documents: current values start as the extracted values.
    documents = sa.table(
        "documents",
        sa.column("id", sa.Integer),
        sa.column("extraction", sa.JSON),
        sa.column("fields", sa.JSON),
    )
    connection = op.get_bind()
    for doc_id, extraction in connection.execute(sa.select(documents.c.id, documents.c.extraction)):
        if extraction and extraction.get("fields"):
            connection.execute(
                documents.update()
                .where(documents.c.id == doc_id)
                .values(fields=extraction["fields"])
            )

    op.create_table(
        "audit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("at", app.models.UTCDateTime(), nullable=False),
        sa.Column("actor", sa.String(100), nullable=False),
        sa.Column("action", sa.String(32), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
    )
    op.create_index("ix_audit_events_document_id", "audit_events", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_events_document_id", table_name="audit_events")
    op.drop_table("audit_events")
    with op.batch_alter_table("documents") as batch:
        batch.drop_column("version")
        batch.drop_column("fields")
