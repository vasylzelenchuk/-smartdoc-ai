import sqlalchemy as sa

from app.db import make_engine, run_migrations


def columns(engine, table="documents"):
    return {column["name"] for column in sa.inspect(engine).get_columns(table)}


def test_fresh_database_is_migrated_to_head(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    run_migrations(engine)
    assert {"extraction", "issues", "extracted_text", "processed_at"} <= columns(engine)
    with engine.connect() as conn:
        assert conn.scalar(sa.text("SELECT version_num FROM alembic_version")) == "0002"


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
        assert (
            conn.scalar(sa.text("SELECT original_filename FROM documents WHERE id = 1")) == "a.pdf"
        )
    run_migrations(engine)  # idempotent
