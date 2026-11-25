"""Optional read-only Obsidian Markdown vault projection preserving author Notes/ (Ch. 33)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from aether.domain.ids import utc_now_iso
from aether.storage.db import db_session
from aether.storage.paths import safe_resolve_under
from aether.storage.repositories import ProjectRepository

_SAFE_ID_RE = re.compile(r"[^A-Za-z0-9_-]")


def _safe_filename(prefix: str, item_id: str) -> str:
    clean = _SAFE_ID_RE.sub("_", item_id)[:48] or "item"
    return f"{prefix}_{clean}.md"


def export_obsidian_vault(*, project_root: Path, repo: ProjectRepository) -> dict[str, Any]:
    """Generate Obsidian-compatible Markdown notes with wikilinks + plain links, preserving Notes/."""
    vault_root = safe_resolve_under(project_root, "memory/vault")
    generated_dirs = ("Drafts", "Claims", "Evidence", "Reviews", "Lessons", "Policies")
    for sub in generated_dirs:
        (vault_root / sub).mkdir(parents=True, exist_ok=True)
    # Guarantee author personal notes directories exist and are NEVER touched/deleted
    (vault_root / "Notes").mkdir(parents=True, exist_ok=True)
    (project_root / "memory" / "user_notes").mkdir(parents=True, exist_ok=True)

    written_files: list[str] = []
    now_iso = utc_now_iso()

    def write_note(rel: str, title: str, frontmatter: dict[str, Any], body_lines: list[str]) -> None:
        dest = safe_resolve_under(vault_root, rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        fm_lines = ["---", "generated_by: aether-mnemosyne", "read_only_projection: true", f"exported_at: \"{now_iso}\""]
        for k, v in frontmatter.items():
            fm_lines.append(f"{k}: {json.dumps(v)}")
        fm_lines.append("---")
        content = "\n".join([*fm_lines, "", f"# {title}", "", *body_lines]) + "\n"
        dest.write_text(content, encoding="utf-8")
        written_files.append(f"memory/vault/{rel}")

    sections = repo.list_sections()
    ev_rows = repo.list_evidence(limit=200)
    issues = repo.list_review_issues(include_stale=True)

    with db_session(repo.db_path) as conn:
        claims = [dict(r) for r in conn.execute("SELECT * FROM claims LIMIT 200").fetchall()]
        lessons = [
            dict(r)
            for r in conn.execute(
                "SELECT lv.*, l.task_family, l.category FROM lesson_versions lv JOIN lessons l ON l.lesson_id = lv.lesson_id"
            ).fetchall()
        ]
        policies = [dict(r) for r in conn.execute("SELECT * FROM policy_versions").fetchall()]

    draft_links: list[str] = []
    for s in sections:
        fname = _safe_filename("section", str(s["section_id"]))
        rel = f"Drafts/{fname}"
        write_note(
            rel,
            f"Section: {s['section_id']}",
            {"section_id": s["section_id"], "revision_id": s["current_revision_id"], "status": s["status"]},
            [
                f"- Kind: `{s['kind']}`",
                f"- Current Revision: `{s['current_revision_id']}`",
                f"- Content Hash: `{s['content_hash']}`",
            ],
        )
        draft_links.append(f"- [[Drafts/{fname[:-3]}]] ([Markdown]({rel}))")

    for ev in ev_rows:
        fname = _safe_filename("ev", str(ev["evidence_id"]))
        write_note(
            f"Evidence/{fname}",
            f"Evidence {str(ev['evidence_id'])[:8]}",
            {"evidence_id": ev["evidence_id"], "status": ev["status"], "relation": ev["relation"]},
            [f"> {ev['exact_text']}", "", f"- Source Hash: `{ev['source_hash']}`"],
        )

    for cl in claims:
        fname = _safe_filename("claim", str(cl["claim_id"]))
        write_note(
            f"Claims/{fname}",
            f"Claim {str(cl['claim_id'])[:8]}",
            {"claim_id": cl["claim_id"], "state": cl["verification_state"], "section_id": cl["section_id"]},
            [f"{cl['text']}", "", f"- Revision: [[Drafts/{_safe_filename('section', str(cl['section_id']))[:-3]}]]"],
        )

    for iss in issues:
        fname = _safe_filename("issue", str(iss["issue_id"]))
        write_note(
            f"Reviews/{fname}",
            f"Issue [{iss['severity']}] {iss['category']}",
            {"issue_id": iss["issue_id"], "status": iss["status"], "severity": iss["severity"]},
            [f"- Category: `{iss['category']}`", f"- Section Revision: `{iss['section_revision_id']}`"],
        )

    for les in lessons:
        fname = _safe_filename("lesson", str(les["lesson_version_id"]))
        write_note(
            f"Lessons/{fname}",
            f"Lesson: {les['task_family']} / {les['category']}",
            {"lesson_version_id": les["lesson_version_id"], "status": les["status"], "risk": les["risk"]},
            [f"- Task Family: `{les['task_family']}`", f"- Status: `{les['status']}`"],
        )

    for pol in policies:
        fname = _safe_filename("policy", str(pol["policy_version_id"]))
        write_note(
            f"Policies/{fname}",
            f"Policy {pol['policy_version_id']}",
            {"policy_version_id": pol["policy_version_id"], "state": pol["state"], "policy_hash": pol["policy_hash"]},
            [f"- State: `{pol['state']}`", f"- Policy Hash: `{pol['policy_hash']}`"],
        )

    write_note(
        "index.md",
        f"AETHER Mnemosyne Vault ({repo.project_id[:8]})",
        {"project_id": repo.project_id, "generated_files": len(written_files)},
        [
            "Read-only generated knowledge graph projection. Author notes inside `Notes/` are preserved untouched.",
            "",
            "## Draft Sections",
            *(draft_links or ["- *(none yet)*"]),
        ],
    )

    manifest = {
        "project_id": repo.project_id,
        "vault_root": "memory/vault",
        "file_count": len(written_files),
        "preserved_user_notes_dir": "memory/vault/Notes",
        "exported_at": now_iso,
    }
    safe_resolve_under(vault_root, "vault-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return {**manifest, "files": written_files}
