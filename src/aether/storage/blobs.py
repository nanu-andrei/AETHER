"""Crash-safe content-addressed blob storage with atomic write-and-replace."""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path
from typing import BinaryIO

from aether.domain.errors import SecurityBoundaryError, StorageError
from aether.domain.ids import SHA256_RE
from aether.storage.paths import safe_resolve_under

_CHUNK_SIZE = 1024 * 1024


def _validate_sha256_digest(digest: str) -> str:
    cleaned = digest.strip().lower()
    if not SHA256_RE.fullmatch(cleaned):
        raise SecurityBoundaryError(
            "Blob digest must be a 64-character lowercase SHA-256 hex string",
            code="invalid_blob_digest",
        )
    return cleaned


def _ensure_no_symlink(path: Path) -> None:
    if path.is_symlink() or path.parent.is_symlink():
        raise SecurityBoundaryError(
            f"Symbolic links are not permitted in blob storage: {path.name}",
            code="symlink_escape_rejected",
        )


def _verify_file_sha256(path: Path, expected_digest: str) -> None:
    _ensure_no_symlink(path)
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_CHUNK_SIZE)
            if not chunk:
                break
            hasher.update(chunk)
    if hasher.hexdigest() != expected_digest:
        raise StorageError(f"Corrupt existing blob at {path.name}", code="corrupt_blob")


def _validated_blob_destination(blob_root: Path, digest: str) -> Path:
    if blob_root.is_symlink():
        raise SecurityBoundaryError("Blob storage root cannot be a symlink", code="symlink_escape_rejected")
    clean = _validate_sha256_digest(digest)
    dst = safe_resolve_under(blob_root, f"{clean[:2]}/{clean}")
    _ensure_no_symlink(dst)
    return dst


def put_blob_bytes(blob_root: Path, data: bytes) -> tuple[str, Path]:
    """Store immutable bytes in content-addressed storage via temp-write + fsync + replace."""
    blob_root.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(data).hexdigest()
    dst = _validated_blob_destination(blob_root, digest)
    folder = dst.parent
    folder.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        _verify_file_sha256(dst, digest)
        return digest, dst

    fd, tmp_name = tempfile.mkstemp(dir=folder, prefix=".pending-")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, dst)
    finally:
        Path(tmp_name).unlink(missing_ok=True)
    return digest, dst


def put_blob_stream(blob_root: Path, stream: BinaryIO, *, max_bytes: int | None = None) -> tuple[str, Path, int]:
    """Stream bytes into a temp file while hashing, enforce optional byte cap, and publish atomically."""
    if blob_root.is_symlink():
        raise SecurityBoundaryError("Blob storage root cannot be a symlink", code="symlink_escape_rejected")
    blob_root.mkdir(parents=True, exist_ok=True)
    hasher = hashlib.sha256()
    total_bytes = 0
    fd, tmp_name = tempfile.mkstemp(dir=blob_root, prefix=".streaming-")
    try:
        with os.fdopen(fd, "wb") as handle:
            while True:
                chunk = stream.read(_CHUNK_SIZE)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if max_bytes is not None and total_bytes > max_bytes:
                    raise StorageError(
                        f"Upload/source exceeds max limit of {max_bytes} bytes",
                        code="blob_too_large",
                    )
                hasher.update(chunk)
                handle.write(chunk)
            handle.flush()
            os.fsync(handle.fileno())

        digest = hasher.hexdigest()
        dst = _validated_blob_destination(blob_root, digest)
        folder = dst.parent
        folder.mkdir(parents=True, exist_ok=True)
        if dst.exists():
            _verify_file_sha256(dst, digest)
            Path(tmp_name).unlink(missing_ok=True)
            return digest, dst, total_bytes
        os.replace(tmp_name, dst)
        return digest, dst, total_bytes
    finally:
        Path(tmp_name).unlink(missing_ok=True)


def verify_blob(blob_root: Path, digest: str) -> Path:
    """Verify that a stored content-addressed blob exists and matches its SHA-256 digest."""
    clean = _validate_sha256_digest(digest)
    dst = _validated_blob_destination(blob_root, clean)
    if not dst.is_file():
        raise StorageError(f"Missing blob {clean}", code="missing_blob")
    _verify_file_sha256(dst, clean)
    return dst
