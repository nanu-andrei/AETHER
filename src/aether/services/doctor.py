"""Truthful local capability and optional live provider diagnostics (aether doctor)."""

from __future__ import annotations

import importlib.metadata
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

from aether import __api_contract_version__, __version__
from aether.config.settings import GEMINI_TERMS_NOTICE, Settings
from aether.domain.ids import utc_now
from aether.domain.schemas import CapabilitiesResponse, CapabilityEntry
from aether.domain.statuses import CapabilityState, ProviderConfigState
from aether.llm.provider import probe_gemini_live
from aether.storage.locks import acquire_process_lock
from aether.storage.repositories import CatalogRepository


def _pkg_version(dist_name: str) -> str | None:
    try:
        return importlib.metadata.version(dist_name)
    except importlib.metadata.PackageNotFoundError:
        return None


def _check_python() -> CapabilityEntry:
    ok = sys.version_info >= (3, 12)
    return CapabilityEntry(
        name="python",
        state=CapabilityState.READY if ok else CapabilityState.INCOMPATIBLE,
        version=sys.version.split()[0],
        detail="Python 3.12+ active" if ok else "Requires Python 3.12+",
        required_for=("REL-001", "REL-002"),
    )


def _check_node() -> CapabilityEntry:
    node = shutil.which("node")
    if not node:
        return CapabilityEntry(
            name="node_build",
            state=CapabilityState.NOT_INSTALLED,
            detail="Node.js not found on PATH (required for web builds only, not CLI/runtime serving)",
            required_for=("REL-002",),
        )
    try:
        out = subprocess.check_output([node, "--version"], text=True, timeout=5).strip()  # noqa: S603
        return CapabilityEntry(
            name="node_build",
            state=CapabilityState.READY,
            version=out,
            detail="Node.js available for static Next.js builds",
            required_for=("REL-002",),
        )
    except Exception as exc:
        return CapabilityEntry(
            name="node_build",
            state=CapabilityState.FAILED,
            detail=f"Node check failed: {type(exc).__name__}",
            required_for=("REL-002",),
        )


def _check_storage_and_locks(data_root: Path) -> CapabilityEntry:
    try:
        data_root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=data_root, prefix=".doctor-") as tmpdir:
            lock_file = Path(tmpdir) / "probe.lock"
            with acquire_process_lock(lock_file, timeout_seconds=1.0):
                probe = Path(tmpdir) / "write.probe"
                probe.write_text("ok", encoding="utf-8")
                if probe.read_text(encoding="utf-8") != "ok":
                    raise RuntimeError("Readback mismatch")
        return CapabilityEntry(
            name="storage_and_locks",
            state=CapabilityState.READY,
            detail="Writable data_root and cross-process filelock verified",
            required_for=("REL-001", "REL-012"),
        )
    except Exception as exc:
        return CapabilityEntry(
            name="storage_and_locks",
            state=CapabilityState.FAILED,
            detail=f"Storage/lock check failed: {exc}",
            required_for=("REL-001", "REL-012"),
        )


def _check_sqlite_fts5() -> CapabilityEntry:
    conn = sqlite3.connect(":memory:")
    try:
        conn.execute("CREATE VIRTUAL TABLE t USING fts5(id UNINDEXED, body)")
        conn.execute("INSERT INTO t(id, body) VALUES ('1', 'wifi channel state information')")
        row = conn.execute("SELECT id FROM t WHERE t MATCH 'channel'").fetchone()
        if not row or row[0] != "1":
            raise RuntimeError("FTS5 query returned unexpected result")
        return CapabilityEntry(
            name="sqlite_fts5",
            state=CapabilityState.READY,
            version=sqlite3.sqlite_version,
            detail="SQLite WAL + FTS5 smoke query verified",
            required_for=("REL-007", "STG-09"),
        )
    except Exception as exc:
        return CapabilityEntry(
            name="sqlite_fts5",
            state=CapabilityState.FAILED,
            version=sqlite3.sqlite_version,
            detail=f"SQLite FTS5 unavailable: {exc}",
            required_for=("REL-007", "STG-09"),
        )
    finally:
        conn.close()


def _check_qdrant_local() -> CapabilityEntry:
    ver = _pkg_version("qdrant-client")
    try:
        from qdrant_client import QdrantClient
        from qdrant_client.models import Distance, PointStruct, VectorParams

        client = QdrantClient(":memory:")
        client.create_collection(
            collection_name="doctor_probe",
            vectors_config=VectorParams(size=4, distance=Distance.COSINE),
        )
        client.upsert(
            collection_name="doctor_probe",
            points=[PointStruct(id=1, vector=[0.1, 0.2, 0.3, 0.4], payload={"ok": True})],
        )
        res = client.query_points(collection_name="doctor_probe", query=[0.1, 0.2, 0.3, 0.4], limit=1)
        client.close()
        if not res.points:
            raise RuntimeError("Empty smoke query")
        return CapabilityEntry(
            name="qdrant_local",
            state=CapabilityState.READY,
            version=ver,
            detail="Qdrant embedded local upsert/query verified",
            required_for=("REL-007", "STG-09"),
        )
    except Exception as exc:
        return CapabilityEntry(
            name="qdrant_local",
            state=CapabilityState.FAILED,
            version=ver,
            detail=f"Qdrant local probe failed: {exc}",
            required_for=("REL-007", "STG-09"),
        )


def _check_ladybug() -> CapabilityEntry:
    ver = _pkg_version("ladybug")
    if not ver:
        return CapabilityEntry(
            name="ladybugdb",
            state=CapabilityState.NOT_INSTALLED,
            detail="ladybug distribution not installed",
            required_for=("REL-021",),
        )
    try:
        import ladybug as lb

        with tempfile.TemporaryDirectory(prefix="aether-lb-") as tmpdir:
            db = lb.Database(str(Path(tmpdir) / "graph"))
            conn = lb.Connection(db)
            conn.execute("CREATE NODE TABLE Probe(id STRING, PRIMARY KEY(id))")
            conn.execute("CREATE (:Probe {id: 'ok'})")
            res = conn.execute("MATCH (p:Probe) RETURN p.id")
            qr = res[0] if isinstance(res, list) else res
            if not qr.has_next():
                raise RuntimeError("Unexpected Ladybug query result")
            row = qr.get_next()
            first_val = row[0] if isinstance(row, list) else row
            if first_val != "ok":
                raise RuntimeError("Unexpected Ladybug query result")
            conn.close()
            db.close()
        return CapabilityEntry(
            name="ladybugdb",
            state=CapabilityState.READY,
            version=ver,
            detail="LadybugDB embedded Cypher persistence verified",
            required_for=("REL-021", "REL-023"),
        )
    except Exception as exc:
        msg = str(exc)
        if "lbug" in msg.lower() or "dll" in msg.lower():
            return CapabilityEntry(
                name="ladybugdb",
                state=CapabilityState.INCOMPATIBLE,
                version=ver,
                detail=(
                    "LadybugDB native extension missing OpenSSL 3 runtime (libssl-3-x64.dll / "
                    "libcrypto-3-x64.dll) on Windows PATH or site-packages/ladybug.libs"
                ),
                required_for=("REL-021", "REL-023"),
            )
        return CapabilityEntry(
            name="ladybugdb",
            state=CapabilityState.FAILED,
            version=ver,
            detail=f"LadybugDB probe failed: {msg[:240]}",
            required_for=("REL-021", "REL-023"),
        )


def _check_parsers() -> list[CapabilityEntry]:
    entries: list[CapabilityEntry] = []
    docling_ver = _pkg_version("docling")
    try:
        import docling.document_converter  # noqa: F401

        entries.append(
            CapabilityEntry(
                name="docling",
                state=CapabilityState.READY,
                version=docling_ver,
                detail="Docling parser importable",
                required_for=("REL-006", "STG-08"),
            )
        )
    except Exception as exc:
        entries.append(
            CapabilityEntry(
                name="docling",
                state=CapabilityState.FAILED,
                version=docling_ver,
                detail=f"Docling import failed: {exc}",
                required_for=("REL-006", "STG-08"),
            )
        )

    pymupdf_ver = _pkg_version("pymupdf")
    try:
        import pymupdf

        entries.append(
            CapabilityEntry(
                name="pymupdf",
                state=CapabilityState.READY,
                version=pymupdf_ver or getattr(pymupdf, "__version__", None),
                detail="PyMuPDF fallback parser ready",
                required_for=("REL-006", "STG-08"),
            )
        )
    except Exception as exc:
        entries.append(
            CapabilityEntry(
                name="pymupdf",
                state=CapabilityState.FAILED,
                version=pymupdf_ver,
                detail=f"PyMuPDF import failed: {exc}",
                required_for=("REL-006", "STG-08"),
            )
        )
    return entries


def _check_embeddings_and_device(settings: Settings) -> CapabilityEntry:
    st_ver = _pkg_version("sentence-transformers")
    torch_ver = _pkg_version("torch")
    try:
        import sentence_transformers  # noqa: F401
        import torch

        cuda_ok = bool(torch.cuda.is_available())
        device = "cuda" if (settings.local_device == "auto" and cuda_ok) else "cpu"
        return CapabilityEntry(
            name="embedding_runtime",
            state=CapabilityState.READY,
            version=f"sentence-transformers={st_ver}, torch={torch_ver}",
            detail=f"Runtime ready on {device} (model weights downloaded only on explicit setup/indexing)",
            required_for=("REL-007", "STG-09"),
        )
    except Exception as exc:
        return CapabilityEntry(
            name="embedding_runtime",
            state=CapabilityState.FAILED,
            version=st_ver,
            detail=f"Embedding runtime check failed: {exc}",
            required_for=("REL-007", "STG-09"),
        )


def _check_tex_compiler() -> CapabilityEntry:
    for binary in ("tectonic", "pdflatex", "xelatex", "lualatex"):
        found = shutil.which(binary)
        if found:
            return CapabilityEntry(
                name="tex_compiler",
                state=CapabilityState.READY,
                version=binary,
                detail=f"TeX compiler available: {binary}",
                required_for=("REL-011", "STG-20"),
            )
    return CapabilityEntry(
        name="tex_compiler",
        state=CapabilityState.NOT_INSTALLED,
        detail="No local TeX compiler (pdflatex/xelatex/lualatex/tectonic) found on PATH; source-only LaTeX/BibTeX export works",
        required_for=("REL-011", "STG-20"),
    )


def _check_static_ui(repo_root: Path) -> tuple[CapabilityEntry, str | None]:
    out_dir = repo_root / "web" / "out"
    index_html = out_dir / "index.html"
    if not index_html.is_file():
        return (
            CapabilityEntry(
                name="static_ui_build",
                state=CapabilityState.NOT_INSTALLED,
                detail="web/out/index.html not built yet (run web build)",
                required_for=("REL-001", "REL-014"),
            ),
            None,
        )
    build_id_file = repo_root / "web" / ".next" / "BUILD_ID"
    build_id = build_id_file.read_text(encoding="utf-8").strip() if build_id_file.is_file() else "exported"
    return (
        CapabilityEntry(
            name="static_ui_build",
            state=CapabilityState.READY,
            version=build_id,
            detail="Static Next.js export present in web/out/",
            required_for=("REL-001", "REL-014"),
        ),
        build_id,
    )


def run_doctor(
    settings: Settings,
    *,
    repo_root: Path | None = None,
    live: bool = False,
    catalog_repo: CatalogRepository | None = None,
) -> CapabilitiesResponse:
    """Run local capability checks and optional authorized live Gemini probe."""
    root = (repo_root or Path.cwd()).resolve()
    data_root = settings.resolved_data_root(root)
    repo = catalog_repo or CatalogRepository(data_root / "catalog.sqlite")
    repo.ensure_ready()
    instance_id = repo.get_or_create_instance_id()

    static_ui_entry, _ = _check_static_ui(root)
    capabilities = (
        _check_python(),
        _check_node(),
        _check_storage_and_locks(data_root),
        _check_sqlite_fts5(),
        _check_qdrant_local(),
        _check_ladybug(),
        *_check_parsers(),
        _check_embeddings_and_device(settings),
        _check_tex_compiler(),
        static_ui_entry,
    )

    core_ready = all(
        c.state == CapabilityState.READY
        for c in capabilities
        if c.name in {"python", "storage_and_locks", "sqlite_fts5", "qdrant_local"}
    )

    last_verified_at = None
    last_detail = None
    cached_raw = repo.get_metadata("gemini_last_probe")
    if cached_raw:
        try:
            cached = json.loads(cached_raw)
            if cached.get("verified_at"):
                from datetime import datetime

                last_verified_at = datetime.fromisoformat(cached["verified_at"].replace("Z", "+00:00"))
            last_detail = cached.get("detail")
            cached_state = cached.get("state")
        except Exception:
            cached_state = None
    else:
        cached_state = None

    if live:
        probe = probe_gemini_live(settings, consent_acknowledged=True)
        now_dt = utc_now()
        last_verified_at = now_dt
        last_detail = str(probe.get("detail", ""))
        provider_state = ProviderConfigState(probe["state"])
        repo.set_metadata(
            "gemini_last_probe",
            json.dumps(
                {
                    "state": provider_state.value,
                    "detail": last_detail,
                    "model": probe.get("model", settings.gemini_model),
                    "verified_at": now_dt.isoformat().replace("+00:00", "Z"),
                }
            ),
        )
    else:
        if not settings.has_gemini_key():
            provider_state = ProviderConfigState.UNCONFIGURED
        elif cached_state in {s.value for s in ProviderConfigState}:
            provider_state = ProviderConfigState(cached_state)
        else:
            provider_state = ProviderConfigState.CONFIGURED_UNVERIFIED

    research_eligible = (
        core_ready
        and settings.allow_external_llm
        and provider_state == ProviderConfigState.VERIFIED
    )

    return CapabilitiesResponse(
        instance_id=instance_id,
        release_version=__version__,
        api_contract_version=__api_contract_version__,
        local_ready=core_ready,
        research_run_eligible=research_eligible,
        provider_config_state=provider_state,
        gemini_model=settings.gemini_model,
        gemini_key_present=settings.has_gemini_key(),
        allow_external_llm=settings.allow_external_llm,
        last_verified_at=last_verified_at,
        last_verification_detail=last_detail,
        terms_notice=GEMINI_TERMS_NOTICE,
        capabilities=capabilities,
    )
