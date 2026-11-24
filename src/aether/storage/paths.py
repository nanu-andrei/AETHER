"""Path containment and Windows-safe project directory layout helpers."""

from __future__ import annotations

from pathlib import Path

from aether.domain.errors import SecurityBoundaryError

PROJECT_SUBDIRS: tuple[str, ...] = (
    "original_work",
    "sources",
    "sources/blobs",
    "parsed",
    "vector_store",
    "database",
    "evidence",
    "experiments",
    "reports",
    "drafts",
    "reviews",
    "figures",
    "logs",
    "output",
    "memory",
    "memory/graph",
    "memory/snapshots",
    "memory/evaluations",
    "memory/vault",
    "memory/user_notes",
    "style_profiles",
    "style_evaluations",
)


def safe_resolve_under(base_dir: Path, relative_path: str | Path) -> Path:
    """Resolve relative_path strictly inside base_dir, rejecting escapes and symlinks."""
    raw_str = str(relative_path)
    if "\x00" in raw_str:
        raise SecurityBoundaryError(
            "Null bytes are not permitted in project paths",
            code="path_escape_rejected",
        )
    base_resolved = base_dir.resolve()
    candidate = Path(relative_path)
    if candidate.is_absolute() or bool(candidate.drive) or bool(candidate.root):
        raise SecurityBoundaryError(
            "Absolute or rooted paths are not permitted inside project storage",
            code="path_escape_rejected",
        )
    if any(part == ".." for part in candidate.parts):
        raise SecurityBoundaryError(
            "Parent directory traversal ('..') is not permitted",
            code="path_escape_rejected",
        )

    # Walk existing segments to ensure no intermediate symlink escapes base_resolved.
    probe = base_resolved
    for part in candidate.parts:
        probe = probe / part
        if probe.exists() or probe.is_symlink():
            if probe.is_symlink():
                raise SecurityBoundaryError(
                    "Symbolic links are not permitted in project paths",
                    code="symlink_escape_rejected",
                )
            resolved_probe = probe.resolve()
            if not resolved_probe.is_relative_to(base_resolved):
                raise SecurityBoundaryError(
                    "Resolved path escapes project boundary",
                    code="path_escape_rejected",
                )

    resolved_target = (base_resolved / candidate).resolve()
    if not resolved_target.is_relative_to(base_resolved):
        raise SecurityBoundaryError(
            "Resolved target escapes project root",
            code="path_escape_rejected",
        )
    return resolved_target


def ensure_project_tree(project_root: Path) -> dict[str, Path]:
    """Create canonical isolated subdirectories under an already validated project root."""
    root = project_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {"root": root}
    for rel in PROJECT_SUBDIRS:
        sub = safe_resolve_under(root, rel)
        sub.mkdir(parents=True, exist_ok=True)
        paths[rel] = sub
    return paths
