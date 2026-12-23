import sqlalchemy as sa

from app.db import make_engine, run_migrations


def columns(engine, table="documents"):
    return {column["name"] for column in sa.inspect(engine).get_columns(table)}


def test_fresh_database_is_migrated_to_head(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    run_migrations(engine)
    expected = {"extraction", "issues", "extracted_text", "processed_at", "fields", "version"}
    assert expected <= columns(engine)
    assert "actor" in columns(engine, "audit_events")
    assert "export_batch_id" in columns(engine)
    assert "created_by" in columns(engine, "export_batches")
    with engine.connect() as conn:
        assert conn.scalar(sa.text("SELECT version_num FROM alembic_version")) == "0004"


PHASE2_SCHEMA = """
CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    original_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(64) NOT NULL UNIQUE,
    content_type VARCHAR(64) NOT NULL,
    size_bytes INTEGER NOT NULL,
    sha256 VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL,
    uploaded_at DATETIME NOT NULL
)"""


def test_phase2_database_without_alembic_is_upgraded_keeping_data(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as conn:  # schema as created by Phase 2 (create_all)
        conn.execute(sa.text(PHASE2_SCHEMA))
        conn.execute(
            sa.text(
                "INSERT INTO documents VALUES (1, 'a.pdf', 'x.pdf', 'application/pdf', 10, 'abc',"
                " 'UPLOADED', '2026-12-23 09:00:00')"
            )
        )
    run_migrations(engine)
    assert "extraction" in columns(engine)
    with engine.connect() as conn:
        row = conn.execute(sa.text("SELECT original_filename, version FROM documents")).one()
        assert tuple(row) == ("a.pdf", 1)
    run_migrations(engine)  # idempotent


def test_0003_backfills_current_fields_from_extraction(tmp_path):
    from alembic import command

    from app.db import alembic_config

    engine = make_engine(f"sqlite:///{tmp_path / 'b.db'}")
    config = alembic_config()
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "0002")
        conn.execute(
            sa.text(
                "INSERT INTO documents (id, original_filename, stored_filename, content_type,"
                " size_bytes, sha256, status, uploaded_at, extraction) VALUES (1, 'a.pdf',"
                " 'x.pdf', 'application/pdf', 1, 'h', 'READY_FOR_REVIEW', '2026-12-23 09:00:00',"
                " :extraction)"
            ),
            {"extraction": '{"method": "m", "fields": {"invoice_number": "A-1"}, "sources": {}}'},
        )
        command.upgrade(config, "0003")
        fields = conn.scalar(sa.text("SELECT fields FROM documents WHERE id = 1"))
    assert '"invoice_number": "A-1"' in fields
