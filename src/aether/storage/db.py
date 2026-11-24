"""SQLite connection helpers, WAL bootstrap, and versioned transactional migrations."""

from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from aether.domain.errors import StorageError
from aether.domain.ids import utc_now_iso


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str


def _configure_connection(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")


def init_wal(db_path: Path) -> None:
    """Enable WAL journal mode once during database bootstrap."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=5)
    try:
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.commit()
    finally:
        conn.close()


@contextmanager
def db_session(db_path: Path, *, immediate: bool = False) -> Iterator[sqlite3.Connection]:
    """Yield a short-lived, per-operation SQLite connection with FK and busy_timeout enabled."""
    conn = sqlite3.connect(db_path, timeout=5, isolation_level=None if immediate else "DEFERRED")
    _configure_connection(conn)
    try:
        if immediate:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        else:
            with conn:
                yield conn
    finally:
        conn.close()


def apply_migrations(
    db_path: Path,
    migrations: Sequence[Migration],
    *,
    backup_before_upgrade: bool = True,
) -> list[int]:
    """Apply pending migrations transactionally, backing up pre-existing DBs before upgrade."""
    init_wal(db_path)
    ordered = sorted(migrations, key=lambda m: m.version)
    with db_session(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at TEXT NOT NULL
            )
            """
        )
        rows = conn.execute("SELECT version FROM schema_migrations ORDER BY version").fetchall()
        applied_versions = {int(r["version"]) for r in rows}

    max_known = max((m.version for m in ordered), default=0)
    if applied_versions and max(applied_versions) > max_known:
        raise StorageError(
            f"Database {db_path.name} has newer schema version {max(applied_versions)} > {max_known}",
            code="incompatible_schema_version",
        )

    pending = [m for m in ordered if m.version not in applied_versions]
    if not pending:
        return []

    if backup_before_upgrade and applied_versions and db_path.exists():
        backup_path = db_path.with_name(f"{db_path.stem}.pre-v{pending[0].version}.bak{db_path.suffix}")
        if not backup_path.exists():
            shutil.copy2(db_path, backup_path)

    applied_now: list[int] = []
    for migration in pending:
        with db_session(db_path, immediate=True) as conn:
            statements = _split_sql_statements(migration.sql)
            for stmt in statements:
                conn.execute(stmt)
            conn.execute(
                "INSERT INTO schema_migrations(version, name, applied_at) VALUES (?, ?, ?)",
                (migration.version, migration.name, utc_now_iso()),
            )
        applied_now.append(migration.version)
    return applied_now


def _split_sql_statements(sql: str) -> list[str]:
    """Split SQL script cleanly using sqlite3.complete_statement."""
    statements: list[str] = []
    buffer: list[str] = []
    for line in sql.splitlines(keepends=True):
        stripped = line.strip()
        if not buffer and (not stripped or stripped.startswith("--")):
            continue
        buffer.append(line)
        candidate = "".join(buffer)
        if sqlite3.complete_statement(candidate):
            cleaned = candidate.strip()
            if cleaned:
                statements.append(cleaned)
            buffer.clear()
    leftover = "".join(buffer).strip()
    if leftover:
        statements.append(leftover)
    return statements


def current_schema_version(db_path: Path) -> int:
    if not db_path.exists():
        return 0
    with db_session(db_path) as conn:
        exists = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
        ).fetchone()
        if not exists:
            return 0
        row = conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM schema_migrations").fetchone()
        return int(row["v"]) if row else 0
