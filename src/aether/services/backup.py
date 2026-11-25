"""Safe SQLite-consistent backup and integrity-verified restore for AETHER data directories (REL-019)."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import zipfile
from pathlib import Path

from pydantic import ConfigDict

from aether.config.settings import Settings
from aether.domain.errors import ConflictError, ValidationError
from aether.domain.ids import sha256_bytes, utc_now_iso
from aether.domain.schemas import StrictRecord
from aether.storage.paths import safe_resolve_under


def _safe_archive_member(rel_path: str) -> str:
    clean = rel_path.replace("\\", "/").lstrip("/")
    parts = [p for p in clean.split("/") if p]
    if not parts or any(p in {".", ".."} or ":" in p for p in parts):
        raise ValidationError(f"Unsafe backup archive entry '{rel_path}' rejected", code="unsafe_archive_path")
    return "/".join(parts)


def _sqlite_consistent_copy(src_db: Path, dst_db: Path) -> None:
    dst_db.parent.mkdir(parents=True, exist_ok=True)
    src_conn = sqlite3.connect(str(src_db), timeout=10.0)
    dst_conn = sqlite3.connect(str(dst_db))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()


class BackupResult(StrictRecord):
    model_config = ConfigDict(extra="forbid", frozen=True)

    archive_path: str
    archive_sha256: str
    file_count: int
    project_slugs: tuple[str, ...]
    created_at: str


class RestoreResult(StrictRecord):
    model_config = ConfigDict(extra="forbid", frozen=True)

    target_data_root: str
    restored_files: int
    verified_databases: int
    archive_sha256: str


def create_data_backup(
    settings: Settings,
    *,
    output_zip: Path,
    repo_root: Path | None = None,
) -> BackupResult:
    """Create a zip backup of catalog, project DBs (via sqlite3.backup), and artifacts, excluding runtime locks/secrets."""
    root = (repo_root or Path.cwd()).resolve()
    data_root = settings.resolved_data_root(root)
    if not data_root.is_dir():
        raise ValidationError(f"Data directory '{data_root}' does not exist.", code="missing_data_root")
    if output_zip.is_symlink():
        raise ValidationError("Refusing to write backup archive to a symlink.", code="unsafe_backup_target")

    staged_bytes: dict[str, bytes] = {}
    project_slugs: list[str] = []

    with tempfile.TemporaryDirectory(prefix="aether-backup-") as tmp_dir:
        tmp_root = Path(tmp_dir)
        catalog_db = data_root / "catalog.sqlite"
        if catalog_db.is_file():
            cat_copy = tmp_root / "catalog.sqlite"
            _sqlite_consistent_copy(catalog_db, cat_copy)
            staged_bytes["catalog.sqlite"] = cat_copy.read_bytes()

        for child in sorted(data_root.iterdir()):
            if not child.is_dir() or child.name.startswith(".") or child.is_symlink():
                continue
            project_slugs.append(child.name)
            for item in sorted(child.rglob("*")):
                if item.is_symlink() or not item.is_file():
                    continue
                rel_from_proj = item.relative_to(child).as_posix()
                # Skip transient WAL/SHM sidecars; consistent SQLite snapshot is captured separately.
                if rel_from_proj.endswith((".sqlite-wal", ".sqlite-shm", ".lock")):
                    continue
                arc_rel = _safe_archive_member(f"{child.name}/{rel_from_proj}")
                if rel_from_proj.endswith(".sqlite"):
                    snap = tmp_root / arc_rel
                    _sqlite_consistent_copy(item, snap)
                    staged_bytes[arc_rel] = snap.read_bytes()
                else:
                    staged_bytes[arc_rel] = item.read_bytes()

    created_at = utc_now_iso()
    manifest = {
        "schema_version": 1,
        "created_at": created_at,
        "project_slugs": sorted(project_slugs),
        "files": {name: sha256_bytes(blob) for name, blob in sorted(staged_bytes.items())},
    }
    manifest_bytes = json.dumps(manifest, indent=2, sort_keys=True).encode("utf-8")

    output_zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_zip, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        for arc_rel in sorted(staged_bytes):
            zinfo = zipfile.ZipInfo(filename=arc_rel, date_time=(2026, 1, 1, 0, 0, 0))
            zinfo.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(zinfo, staged_bytes[arc_rel])
        minfo = zipfile.ZipInfo(filename="backup-manifest.json", date_time=(2026, 1, 1, 0, 0, 0))
        minfo.compress_type = zipfile.ZIP_DEFLATED
        zf.writestr(minfo, manifest_bytes)

    archive_sha = sha256_bytes(output_zip.read_bytes())
    return BackupResult(
        archive_path=str(output_zip.resolve()),
        archive_sha256=archive_sha,
        file_count=len(staged_bytes),
        project_slugs=tuple(sorted(project_slugs)),
        created_at=created_at,
    )


def restore_data_backup(
    archive_path: Path,
    *,
    target_data_root: Path,
    allow_overwrite: bool = False,
) -> RestoreResult:
    """Verify backup manifest + SHA-256 digests and restore cleanly into target_data_root with SQLite integrity check."""
    if not archive_path.is_file():
        raise ValidationError(f"Backup archive '{archive_path}' does not exist.", code="missing_backup_archive")
    archive_sha = sha256_bytes(archive_path.read_bytes())

    target_root = target_data_root.resolve()
    if target_root.exists() and any(target_root.iterdir()) and not allow_overwrite:
        raise ConflictError(
            f"Target restore directory '{target_root}' is non-empty; use explicit clean target or allow_overwrite=True.",
            code="restore_target_non_empty",
        )

    extracted: dict[str, bytes] = {}
    with zipfile.ZipFile(archive_path, mode="r") as zf:
        names = zf.namelist()
        if "backup-manifest.json" not in names:
            raise ValidationError("Backup archive missing backup-manifest.json", code="invalid_backup_archive")
        manifest = json.loads(zf.read("backup-manifest.json").decode("utf-8"))
        expected_files = manifest.get("files")
        if not isinstance(expected_files, dict):
            raise ValidationError("Invalid backup-manifest.json file table", code="invalid_backup_archive")

        for raw_name in names:
            if raw_name == "backup-manifest.json":
                continue
            safe_name = _safe_archive_member(raw_name)
            payload = zf.read(raw_name)
            expected_sha = expected_files.get(safe_name)
            if not isinstance(expected_sha, str) or sha256_bytes(payload) != expected_sha:
                raise ValidationError(
                    f"Backup integrity digest mismatch for '{safe_name}'",
                    code="backup_digest_mismatch",
                )
            extracted[safe_name] = payload

        if set(extracted.keys()) != set(expected_files.keys()):
            raise ValidationError("Backup archive member set differs from manifest", code="invalid_backup_archive")

    target_root.mkdir(parents=True, exist_ok=True)
    verified_dbs = 0
    for rel, payload in sorted(extracted.items()):
        dest = safe_resolve_under(target_root, rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
        if rel.endswith(".sqlite"):
            conn = sqlite3.connect(str(dest))
            try:
                chk = conn.execute("PRAGMA integrity_check").fetchone()
                if not chk or str(chk[0]).lower() != "ok":
                    raise ValidationError(f"Restored database '{rel}' failed SQLite integrity_check", code="corrupt_backup_db")
                verified_dbs += 1
            finally:
                conn.close()

    return RestoreResult(
        target_data_root=str(target_root),
        restored_files=len(extracted),
        verified_databases=verified_dbs,
        archive_sha256=archive_sha,
    )
