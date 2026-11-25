"""Deterministic ID, timestamp, canonical JSON, and SHA-256 helpers."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from datetime import UTC, datetime
from typing import Any

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")
AETHER_UUID_NAMESPACE = uuid.UUID("7f3b6a90-8b3d-4c8d-9d33-01a3e7f8e901")
WINDOWS_RESERVED_STEMS: frozenset[str] = frozenset(
    {
        "con", "prn", "aux", "nul",
        *(f"com{i}" for i in range(1, 10)),
        *(f"lpt{i}" for i in range(1, 10)),
    }
)


def utc_now() -> datetime:
    return datetime.now(tz=UTC)


def utc_now_iso() -> str:
    return utc_now().isoformat().replace("+00:00", "Z")


def new_uuid() -> str:
    return str(uuid.uuid4())


def deterministic_uuid(*parts: str) -> str:
    return str(uuid.uuid5(AETHER_UUID_NAMESPACE, "::".join(parts)))


def canonical_json_bytes(value: Any) -> bytes:
    """Serialize JSON canonically (sorted keys, UTF-8, finite floats only)."""
    return json.dumps(
        value,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_json(value: Any) -> str:
    return sha256_bytes(canonical_json_bytes(value))


def validate_slug(slug: str) -> str:
    if not SLUG_RE.fullmatch(slug):
        raise ValueError(
            "Invalid project slug: must be 2-63 lowercase alphanumeric characters or hyphens"
        )
    if slug.lower() in WINDOWS_RESERVED_STEMS:
        raise ValueError(
            f"Invalid project slug '{slug}': Windows reserved device names are not permitted"
        )
    return slug
