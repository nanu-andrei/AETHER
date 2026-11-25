"""Tests for SQLite WAL, foreign keys, migrations, FTS5, and atomic job leases."""

from __future__ import annotations

from pathlib import Path

from aether.domain.ids import new_uuid, utc_now_iso
from aether.storage import (
    CatalogRepository,
    Migration,
    ProjectRepository,
    apply_migrations,
    current_schema_version,
    db_session,
)
from aether.storage.migrations import CATALOG_MIGRATIONS


def test_catalog_and_research_migrations_wal_fk_and_fts5(tmp_path: Path) -> None:
    cat_path = tmp_path / "catalog.sqlite"
    cat = CatalogRepository(cat_path)
    applied = cat.ensure_ready()
    assert applied == [1]
    assert cat.ensure_ready() == []
    assert current_schema_version(cat_path) == 1

    proj = cat.create_project(
        project_id="proj-1",
        slug="wifi-csi",
        root=str(tmp_path / "wifi-csi"),
        display_name="Wi-Fi CSI",
    )
    assert proj["slug"] == "wifi-csi"

    res_path = tmp_path / "wifi-csi" / "database" / "research.sqlite"
    repo = ProjectRepository(res_path, project_id="proj-1")
    assert repo.ensure_ready() == [1, 2, 3]
    assert current_schema_version(res_path) == 3

    with db_session(res_path) as conn:
        fk = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        jm = conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert fk == 1
        assert str(jm).lower() == "wal"
        tables = {
            str(r[0])
            for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        assert {"paper_locations", "discovery_queries", "staged_claims", "contributions"}.issubset(tables)

        # FTS5 smoke check
        conn.execute(
            "INSERT INTO chunks_fts(chunk_id, text, section) VALUES (?, ?, ?)",
            ("c1", "Stationary human presence via subcarrier phase variance", "Methods"),
        )
        hit = conn.execute("SELECT chunk_id FROM chunks_fts WHERE chunks_fts MATCH 'subcarrier'").fetchone()
        assert hit is not None and hit["chunk_id"] == "c1"


def test_migration_backup_before_upgrade(tmp_path: Path) -> None:
    db_path = tmp_path / "catalog.sqlite"
    apply_migrations(db_path, CATALOG_MIGRATIONS)
    v2 = (
        *CATALOG_MIGRATIONS,
        Migration(version=2, name="add_note_col", sql="ALTER TABLE projects ADD COLUMN notes TEXT;"),
    )
    applied = apply_migrations(db_path, v2, backup_before_upgrade=True)
    assert applied == [2]
    assert (tmp_path / "catalog.pre-v2.bak.sqlite").is_file()


def test_atomic_job_claim_and_idempotency(tmp_path: Path) -> None:
    cat = CatalogRepository(tmp_path / "catalog.sqlite")
    cat.ensure_ready()
    cat.create_project(project_id="p1", slug="p1", root=str(tmp_path / "p1"), display_name="P1")
    j1 = cat.enqueue_job(project_id="p1", kind="pipeline_run", payload={"a": 1}, idempotency_key="k1")
    j2 = cat.enqueue_job(project_id="p1", kind="pipeline_run", payload={"a": 1}, idempotency_key="k1")
    assert j1["job_id"] == j2["job_id"]

    claimed = cat.claim_next_job(worker_id="w1", lease_seconds=30)
    assert claimed is not None and claimed["job_id"] == j1["job_id"]
    assert cat.claim_next_job(worker_id="w2", lease_seconds=30) is None
    assert cat.heartbeat_job(job_id=j1["job_id"], worker_id="w1", lease_seconds=30) is True
    assert cat.heartbeat_job(job_id=j1["job_id"], worker_id="w2", lease_seconds=30) is False


def test_event_dedupe_key_prevents_duplicates(tmp_path: Path) -> None:
    repo = ProjectRepository(tmp_path / "research.sqlite", project_id="p1")
    repo.ensure_ready()
    run_id = new_uuid()
    with db_session(repo.db_path, immediate=True) as conn:
        conn.execute(
            """
            INSERT INTO runs(run_id, thread_id, project_id, config_hash, workflow_version, status, created_at, updated_at)
            VALUES (?, ?, 'p1', 'h', '1.0', 'queued', ?, ?)
            """,
            (run_id, run_id, utc_now_iso(), utc_now_iso()),
        )
    e1 = repo.append_event(run_id=run_id, event_type="run.created", payload={"k": 1}, dedupe_key="d1")
    e2 = repo.append_event(run_id=run_id, event_type="run.created", payload={"k": 1}, dedupe_key="d1")
    assert e1.seq == e2.seq
    assert len(repo.list_events(run_id)) == 1
