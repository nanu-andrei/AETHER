"""Tests for content-addressed blob integrity, path containment, and OS file locks."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from aether.domain.errors import ConflictError, SecurityBoundaryError, StorageError
from aether.storage import (
    acquire_process_lock,
    put_blob_bytes,
    put_blob_stream,
    safe_resolve_under,
    verify_blob,
)


def test_blob_store_dedupe_stream_cap_and_corruption(tmp_path: Path) -> None:
    blobs = tmp_path / "blobs"
    digest, path = put_blob_bytes(blobs, b"hello aether")
    assert verify_blob(blobs, digest) == path

    digest2, path2, nbytes = put_blob_stream(blobs, io.BytesIO(b"hello aether"), max_bytes=1024)
    assert digest2 == digest and path2 == path and nbytes == 12

    with pytest.raises(StorageError, match="exceeds max limit"):
        put_blob_stream(blobs, io.BytesIO(b"0123456789"), max_bytes=4)

    path.write_bytes(b"corrupted")
    with pytest.raises(StorageError, match="Corrupt existing blob"):
        verify_blob(blobs, digest)


def test_safe_resolve_under_blocks_traversal_and_absolute_paths(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    proj.mkdir()
    ok = safe_resolve_under(proj, "sources/paper.pdf")
    assert ok == (proj / "sources" / "paper.pdf").resolve()

    with pytest.raises(SecurityBoundaryError):
        safe_resolve_under(proj, "../escape.txt")

    with pytest.raises(SecurityBoundaryError):
        safe_resolve_under(proj, str(tmp_path / "abs.txt"))

    with pytest.raises(SecurityBoundaryError):
        safe_resolve_under(proj, "C:drive-relative.txt")

    with pytest.raises(SecurityBoundaryError):
        safe_resolve_under(proj, "bad\x00name.txt")

    with pytest.raises(SecurityBoundaryError, match="64-character"):
        verify_blob(tmp_path / "blobs", "../../etc/passwd")


def test_process_lock_prevents_concurrent_owner(tmp_path: Path) -> None:
    lock_file = tmp_path / "worker.lock"
    with acquire_process_lock(lock_file, timeout_seconds=0.0):
        with pytest.raises(ConflictError, match="Lock already held"):
            with acquire_process_lock(lock_file, timeout_seconds=0.0):
                pass
