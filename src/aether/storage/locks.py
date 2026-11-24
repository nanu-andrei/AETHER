"""Cross-process Windows-compatible OS locks using filelock."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock, Timeout

from aether.domain.errors import ConflictError


@contextmanager
def acquire_process_lock(lock_path: Path, *, timeout_seconds: float = 0.0) -> Iterator[FileLock]:
    """Acquire an OS-level advisory lock that automatically releases on process crash."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock = FileLock(str(lock_path), timeout=timeout_seconds)
    try:
        with lock.acquire(timeout=timeout_seconds):
            yield lock
    except Timeout as exc:
        raise ConflictError(
            f"Lock already held at {lock_path.name}; another active worker/run owns this resource",
            code="lock_held",
        ) from exc
