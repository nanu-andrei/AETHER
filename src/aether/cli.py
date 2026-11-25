"""Typer CLI entrypoint for AETHER."""

from __future__ import annotations

import json
import os
import secrets
import signal
import threading
from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from aether import __version__
from aether.agents.tool_registry import verify_registry_parity
from aether.api.app import create_app
from aether.config.settings import Settings
from aether.domain.errors import AetherError
from aether.domain.statuses import CapabilityState
from aether.services.backup import create_data_backup, restore_data_backup
from aether.services.doctor import run_doctor
from aether.services.manuscript import ManuscriptAppService
from aether.services.memory import MemoryAppService
from aether.services.papers import PaperService
from aether.services.projects import ProjectService
from aether.services.retrieval import RetrievalAppService
from aether.services.runs import RunService
from aether.services.style import StyleAppService
from aether.storage.paths import safe_resolve_under
from aether.worker import WorkerRunner

app = typer.Typer(
    name="aether",
    help="AETHER: Local-first AI-assisted scientific research workbench.",
    no_args_is_help=True,
)
db_app = typer.Typer(help="Database migration utilities.")
projects_app = typer.Typer(help="Manage isolated local research projects.")
benchmark_app = typer.Typer(help="Evaluation benchmarks.")
memory_app = typer.Typer(help="Mnemosyne graph memory diagnostics, rebuilds, and Obsidian vault export.")
revisions_app = typer.Typer(help="Manuscript snapshot ancestry and diff comparison.")
policy_app = typer.Typer(help="Controlled policy evaluation and rollback.")
style_app = typer.Typer(help="AETHER Scriptorium venue ranking, style profiling, originality, and rubric review.")
app.add_typer(db_app, name="db")
app.add_typer(projects_app, name="projects")
app.add_typer(benchmark_app, name="benchmark")
app.add_typer(memory_app, name="memory")
app.add_typer(revisions_app, name="revisions")
app.add_typer(policy_app, name="policy")
app.add_typer(style_app, name="style")

console = Console()


def _repo_root() -> Path:
    return Path.cwd().resolve()


@app.command()
def version() -> None:
    """Show AETHER CLI version."""
    console.print(f"aether {__version__}")


@app.command()
def doctor(
    live: Annotated[
        bool,
        typer.Option(
            "--live",
            help="Perform a small opt-in Gemini Developer API listing + structured-output smoke probe.",
        ),
    ] = False,
    json_output: Annotated[
        bool,
        typer.Option("--json", help="Emit machine-readable JSON."),
    ] = False,
) -> None:
    """Inspect local runtime readiness, embedded engines, and optional Gemini connectivity."""
    settings = Settings()
    report = run_doctor(settings, repo_root=_repo_root(), live=live)

    if json_output:
        typer.echo(json.dumps(report.model_dump(mode="json"), indent=2))
        raise typer.Exit(code=0 if report.local_ready else 1)

    table = Table(title=f"AETHER Doctor (v{report.release_version})")
    table.add_column("Capability", style="cyan")
    table.add_column("State")
    table.add_column("Version")
    table.add_column("Detail")
    for cap in report.capabilities:
        color = {
            CapabilityState.READY: "green",
            CapabilityState.NOT_INSTALLED: "yellow",
            CapabilityState.INCOMPATIBLE: "red",
            CapabilityState.FAILED: "red",
            CapabilityState.DOWNLOADING: "blue",
        }.get(cap.state, "white")
        table.add_row(cap.name, f"[{color}]{cap.state.value}[/{color}]", cap.version or "-", cap.detail)

    console.print(table)
    console.print(f"Instance ID: {report.instance_id}")
    console.print(f"Local ready: {report.local_ready} | Research run eligible: {report.research_run_eligible}")
    console.print(
        f"Provider state: {report.provider_config_state.value} | "
        f"Gemini key present: {report.gemini_key_present} | Model: {report.gemini_model or 'unconfigured'}"
    )
    if report.last_verification_detail:
        console.print(f"Last provider probe: {report.last_verification_detail}")

    if not report.local_ready or (live and report.provider_config_state.value != "verified"):
        raise typer.Exit(code=1)


@db_app.command("migrate")
def db_migrate() -> None:
    """Initialize and migrate the global catalog database."""
    settings = Settings()
    svc = ProjectService(settings, repo_root=_repo_root())
    instance_id = svc.ensure_catalog()
    console.print(f"Catalog database ready at {svc.catalog.db_path} (instance {instance_id}).")


@app.command("init")
def init_project(
    slug: Annotated[
        str,
        typer.Argument(help="URL-safe project slug (lowercase alphanumeric and hyphens)."),
    ],
    objective: Annotated[
        str,
        typer.Option("--objective", "-o", help="Research objective statement."),
    ],
    name: Annotated[
        str | None,
        typer.Option("--name", "-n", help="Human-readable project display name."),
    ] = None,
    language: Annotated[
        str,
        typer.Option("--language", help="Primary manuscript language."),
    ] = "en",
    sample: Annotated[
        bool,
        typer.Option("--sample", help="Initialize with synthetic PDF + CSV vertical-slice fixtures."),
    ] = False,
) -> None:
    """Create a new isolated local research project workspace."""
    settings = Settings()
    svc = ProjectService(settings, repo_root=_repo_root())
    summary = svc.create_project(
        slug=slug,
        display_name=name or slug,
        objective=objective,
        language=language,
    )
    if sample:
        RunService(settings, repo_root=_repo_root()).setup_sample_workspace(summary.project_id)
        console.print(f"Initialized sample synthetic fixture inside '{summary.slug}'.")
    console.print(f"Created project '{summary.slug}' ({summary.project_id}).")


@projects_app.command("list")
def projects_list(
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON list.")] = False,
) -> None:
    """List local projects from catalog.sqlite."""
    settings = Settings()
    svc = ProjectService(settings, repo_root=_repo_root())
    items = svc.list_projects()
    if json_output:
        typer.echo(json.dumps([p.model_dump(mode="json") for p in items], indent=2))
        return
    table = Table(title="AETHER Projects")
    table.add_column("Slug")
    table.add_column("Name")
    table.add_column("Project ID")
    table.add_column("Created")
    for p in items:
        table.add_row(p.slug, p.display_name, p.project_id, p.created_at.isoformat())
    console.print(table)


@app.command("verify-registry")
def verify_registry() -> None:
    """Verify exact parity across skills/, STAGE_SPECS, AUXILIARY_SKILL_SPECS, and TOOL_SPECS."""
    summary = verify_registry_parity(_repo_root() / "skills")
    console.print(f"Registry parity OK: {summary}")


def _write_restricted_bootstrap_token(bootstrap_file: Path, token: str) -> None:
    if bootstrap_file.is_symlink() or bootstrap_file.parent.is_symlink():
        raise typer.BadParameter("Refusing to write bootstrap token to a symbolic link or symlink parent.")
    bootstrap_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        target = safe_resolve_under(bootstrap_file.parent, bootstrap_file.name)
    except AetherError as exc:
        raise typer.BadParameter(str(exc)) from exc
    fd = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(token)
    finally:
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass


@app.command()
def serve(
    port: Annotated[
        int | None,
        typer.Option("--port", help="Loopback port (default from settings)."),
    ] = None,
    bootstrap_file: Annotated[
        Path | None,
        typer.Option(
            "--bootstrap-file",
            help="Optional local path where startup bootstrap token is written with restricted permissions.",
        ),
    ] = None,
) -> None:
    """Run the local loopback FastAPI application server."""
    settings = Settings()
    if port is not None:
        settings = settings.model_copy(update={"port": port})
    token = secrets.token_urlsafe(32)
    if bootstrap_file is not None:
        _write_restricted_bootstrap_token(bootstrap_file, token)
    else:
        console.print("AETHER API listening on loopback; provide startup bootstrap token via launcher.")
    fastapi_app = create_app(settings, bootstrap_token=token, repo_root=_repo_root())
    uvicorn.run(fastapi_app, host="127.0.0.1", port=settings.port, log_level="info")


@app.command()
def worker(
    once: Annotated[
        bool,
        typer.Option("--once", help="Claim and execute at most one queued/recoverable job, then exit."),
    ] = False,
    poll_interval: Annotated[
        float,
        typer.Option("--poll-interval", help="Seconds between job queue polls."),
    ] = 0.5,
) -> None:
    """Run the single-owner durable AETHER research worker."""
    settings = Settings()
    runner = WorkerRunner(settings, repo_root=_repo_root())
    if once:
        handled = runner.run_once()
        typer.echo(json.dumps(handled or {"status": "idle"}))
        return
    console.print(f"AETHER durable worker active ({runner.worker_id}) owning {runner.lock_path}.")
    stop_event = threading.Event()

    def _request_stop(_signum: int, _frame: object) -> None:
        stop_event.set()

    for sig_name in ("SIGINT", "SIGTERM"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, _request_stop)
            except (ValueError, OSError):
                pass

    runner.run_forever(stop_event=stop_event, poll_interval=poll_interval)


@app.command("run")
def run_project(
    project: Annotated[str, typer.Argument(help="Project slug or ID.")],
    execute_now: Annotated[
        bool,
        typer.Option("--execute-now", help="Run one worker job inline cleanly under worker.lock."),
    ] = False,
    simulate_quota_hold: Annotated[
        bool,
        typer.Option("--simulate-quota-hold", help="Trigger durable quota hold before STG-10."),
    ] = False,
    mode: Annotated[
        str,
        typer.Option("--mode", help="Workflow mode: full (20 stages) or vertical_slice."),
    ] = "full",
    discover_online: Annotated[
        bool,
        typer.Option("--discover-online", help="Allow live online provider discovery inside STG-05."),
    ] = False,
) -> None:
    """Enqueue (and optionally execute once) a 20-stage or vertical-slice research run."""
    settings = Settings()
    run_svc = RunService(settings, repo_root=_repo_root())
    summary = run_svc.enqueue_run(
        project,
        simulate_quota_hold=simulate_quota_hold,
        pipeline_mode=mode,
        discover_online=discover_online,
    )
    console.print(f"Enqueued run {summary.run_id} (status={summary.status.value}).")
    if execute_now:
        res = WorkerRunner(settings, repo_root=_repo_root()).run_once()
        console.print(json.dumps(res or {"status": "idle"}))


@app.command()
def approve(
    project: Annotated[str, typer.Argument(help="Project slug or ID.")],
    run_id: Annotated[str, typer.Argument(help="Target run ID.")],
    approval_id: Annotated[str, typer.Argument(help="Approval request ID.")],
    expected_hash: Annotated[str, typer.Option("--hash", help="Exact 64-char target_hash to approve.")],
    decision: Annotated[str, typer.Option("--decision", help="approved or rejected.")] = "approved",
    note: Annotated[str | None, typer.Option("--note", help="Optional human rationale.")] = None,
) -> None:
    """Record a human approval/rejection decision against an exact target hash."""
    settings = Settings()
    run_svc = RunService(settings, repo_root=_repo_root())
    rec = run_svc.decide_approval(
        project,
        run_id=run_id,
        approval_id=approval_id,
        decision=decision,
        expected_target_hash=expected_hash,
        note=note,
    )
    console.print(f"Approval {rec.approval_id} decided: {rec.status} (hash={rec.target_hash[:12]}...).")


@app.command()
def discover(
    project: Annotated[str, typer.Argument(help="Project slug or ID.")],
    query: Annotated[
        list[str] | None,
        typer.Option("--query", "-q", help="Academic search query (repeatable)."),
    ] = None,
    limit: Annotated[int, typer.Option("--limit", help="Max hits per provider.")] = 8,
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Run multi-provider discovery, selected-paper resolution, and screening."""
    settings = Settings()
    svc = PaperService(settings, repo_root=_repo_root())
    res = svc.discover_papers(project, queries=query, limit_per_provider=limit)
    if json_output:
        typer.echo(json.dumps(res.model_dump(mode="json"), indent=2))
        return
    console.print(
        f"Discovered/updated {res.discovered_count} papers "
        f"(selected exact={res.resolved_selected_count}, ambiguous={res.ambiguous_selected_count}, "
        f"unresolved={res.unresolved_selected_count})."
    )
    for w in res.warnings:
        console.print(f"[yellow]Warning:[/yellow] {w}")


@app.command()
def acquire(
    project: Annotated[str, typer.Argument(help="Project slug or ID.")],
    paper_id: Annotated[str, typer.Argument(help="Target paper ID in Literature Vault.")],
    url: Annotated[str | None, typer.Option("--url", help="Explicit HTTPS OA PDF URL.")] = None,
    local_pdf: Annotated[Path | None, typer.Option("--local-pdf", help="Attach a local PDF file.")] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Acquire an approved paper's PDF lawfully via OA URL or local user-supplied PDF."""
    settings = Settings()
    svc = PaperService(settings, repo_root=_repo_root())
    if local_pdf is not None:
        with local_pdf.open("rb") as handle:
            src = svc.attach_local_pdf(project, paper_id, filename=local_pdf.name, stream=handle)
        if json_output:
            typer.echo(json.dumps(src.model_dump(mode="json"), indent=2))
        else:
            console.print(f"Attached local PDF source {src.source_id} (sha256={src.sha256[:12]}...).")
        return
    res = svc.acquire_paper(project, paper_id, explicit_url=url)
    if json_output:
        typer.echo(json.dumps(res.model_dump(mode="json"), indent=2))
    else:
        console.print(f"Acquire status={res.status} | waiver_required={res.requires_waiver} | {res.detail}")


@benchmark_app.command("rag")
def benchmark_rag(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    gold: Annotated[Path, typer.Option("--gold", help="Path to gold.jsonl question file.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Evaluate dense-only, lexical-only, hybrid RRF, and hybrid+rerank retrieval over a gold set."""
    settings = Settings()
    svc = RetrievalAppService(settings, repo_root=_repo_root())
    report = svc.run_benchmark(project, gold_path=gold)
    if json_output:
        typer.echo(json.dumps(report.model_dump(mode="json"), indent=2))
        return
    table = Table(title=f"RAG Benchmark ({report.total_questions} questions)")
    table.add_column("Mode", style="cyan")
    table.add_column("Recall@5")
    table.add_column("Recall@10")
    table.add_column("MRR@10")
    table.add_column("nDCG@10")
    table.add_column("NegReject")
    table.add_column("Locators")
    table.add_column("p50 ms")
    for row in report.comparisons:
        table.add_row(
            row.mode,
            f"{row.recall_at_5:.3f}",
            f"{row.recall_at_10:.3f}",
            f"{row.mrr_at_10:.3f}",
            f"{row.ndcg_at_10:.3f}",
            f"{row.negative_rejection_rate:.3f}",
            f"{row.locator_integrity_rate:.3f}",
            f"{row.p50_ms:.2f}",
        )
    console.print(table)


@app.command("verify")
def verify_manuscript(
    project: Annotated[str, typer.Argument(help="Project slug or ID.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Run independent 6-perspective scientific review and compute manuscript approval readiness."""
    settings = Settings()
    svc = ManuscriptAppService(settings, repo_root=_repo_root())
    report = svc.run_review(project)
    if json_output:
        typer.echo(json.dumps(report.model_dump(mode="json"), indent=2))
    else:
        console.print(
            f"Manuscript hash: {report.manuscript_hash} | "
            f"Open blocking issues: {report.open_blocking_count} | "
            f"Ready for final approval: {report.ready_for_final_approval}"
        )
    if report.open_blocking_count > 0:
        raise typer.Exit(code=1)


@app.command("export")
def export_manuscript(
    project: Annotated[str, typer.Argument(help="Project slug or ID.")],
    title: Annotated[str, typer.Option("--title", help="Manuscript title.")] = "AETHER Research Manuscript",
    mode: Annotated[str, typer.Option("--mode", help="Export mode: draft or verified.")] = "verified",
    no_pdf: Annotated[bool, typer.Option("--no-pdf", help="Skip LaTeX PDF compilation step.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Export sanitized Markdown, LaTeX, BibTeX, figures, and reproducibility manifest bundle."""
    if mode not in {"draft", "verified"}:
        raise typer.BadParameter("mode must be 'draft' or 'verified'")
    settings = Settings()
    svc = ManuscriptAppService(settings, repo_root=_repo_root())
    res = svc.export_bundle(
        project,
        title=title,
        mode=mode,  # type: ignore[arg-type]
        compile_pdf=not no_pdf,
    )
    if json_output:
        typer.echo(json.dumps(res.model_dump(mode="json"), indent=2))
        return
    console.print(
        f"Exported {res.mode} bundle ({res.bundle_artifact_id}) -> {res.output_dir_relative} "
        f"| files={res.file_count} | compiler={res.compiler_status}"
    )


@memory_app.command("status")
def memory_status(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Inspect Mnemosyne graph projection generation, outbox lag, and backend engine."""
    res = MemoryAppService(Settings(), repo_root=_repo_root()).get_status(project)
    if json_output:
        typer.echo(json.dumps(res.model_dump(mode="json"), indent=2))
        return
    console.print(
        f"Graph {res.generation_id} | backend={res.backend_kind} | nodes={res.node_count} | "
        f"edges={res.edge_count} | highwater_seq={res.highwater_seq}"
    )


@memory_app.command("rebuild")
def memory_rebuild(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Rebuild Mnemosyne derived graph generation from canonical SQLite state."""
    res = MemoryAppService(Settings(), repo_root=_repo_root()).get_status(project, force_rebuild=True)
    if json_output:
        typer.echo(json.dumps(res.model_dump(mode="json"), indent=2))
        return
    console.print(f"Rebuilt graph generation {res.generation_id}: {res.node_count} nodes, {res.edge_count} edges.")


@memory_app.command("export-obsidian")
def memory_export_obsidian(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Export read-only Obsidian Markdown projection preserving author Notes/."""
    res = MemoryAppService(Settings(), repo_root=_repo_root()).export_vault(project)
    if json_output:
        typer.echo(json.dumps(res.model_dump(mode="json"), indent=2))
        return
    console.print(f"Exported {res.file_count} Markdown notes to {res.vault_root} (preserved {res.preserved_user_notes_dir}).")


@revisions_app.command("list")
def revisions_list(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """List immutable manuscript snapshots and branches."""
    ov = MemoryAppService(Settings(), repo_root=_repo_root()).get_overview(project)
    if json_output:
        typer.echo(json.dumps({"snapshots": ov.snapshots, "branches": ov.branches}, indent=2))
        return
    for s in ov.snapshots:
        console.print(f"{s['snapshot_id']} | hash={str(s['snapshot_hash'])[:12]} | branch={s['branch_id']}")


@revisions_app.command("compare")
def revisions_compare(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    old_id: Annotated[str, typer.Option("--old", help="Older snapshot ID.")],
    new_id: Annotated[str, typer.Option("--new", help="Newer snapshot ID.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Compare two manuscript snapshots deterministically."""
    diff = MemoryAppService(Settings(), repo_root=_repo_root()).compare_snapshots(
        project, old_snapshot_id=old_id, new_snapshot_id=new_id
    )
    if json_output:
        typer.echo(json.dumps(diff, indent=2))
        return
    console.print(f"Changed sections: {diff['changed_sections']} | Unchanged: {diff['unchanged_sections']}")


@policy_app.command("evaluate")
def policy_evaluate(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    candidate: Annotated[str, typer.Option("--candidate", help="Candidate policy_version_id.")],
    baseline: Annotated[str | None, typer.Option("--baseline", help="Baseline policy_version_id.")] = None,
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Evaluate candidate PolicyVersion against frozen holdout metrics without self-activation."""
    res = MemoryAppService(Settings(), repo_root=_repo_root()).evaluate_policy(
        project, candidate_policy_id=candidate, baseline_policy_id=baseline
    )
    if json_output:
        typer.echo(json.dumps(res, indent=2))
        return
    console.print(f"Evaluation {res['evaluation_id']}: verdict={res['verdict']} | state={res['policy_state']}")


@policy_app.command("rollback")
def policy_rollback(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    target: Annotated[str, typer.Option("--target", help="Target safe policy_version_id.")],
    reason: Annotated[str, typer.Option("--reason", help="Audit reason for rollback.")] = "Human-triggered safe policy rollback",
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Auditably roll back active policy and pause runs pinned to revoked policy."""
    res = MemoryAppService(Settings(), repo_root=_repo_root()).rollback_policy(
        project, target_policy_id=target, reason=reason
    )
    if json_output:
        typer.echo(json.dumps(res, indent=2))
        return
    console.print(f"Rolled back policy to {res['active_policy_id']} (revoked {res['revoked_policy_id']}).")


@style_app.command("rank-verify")
def style_rank_verify(
    venue: Annotated[str, typer.Option("--venue", help="Conference acronym or title.")],
    track: Annotated[str, typer.Option("--track", help="Publication track label.")] = "main_track",
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Verify official ICORE2026 conference rank and main-track eligibility."""
    res = StyleAppService(Settings(), repo_root=_repo_root()).verify_venue(venue_name=venue, track_label=track)
    if json_output:
        typer.echo(json.dumps(res, indent=2))
        return
    console.print(f"Rank={res['rank']} | eligible={res['eligible_tier']} | {res['detail']}")


@style_app.command("build-profile")
def style_build_profile(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Build abstracted StylePatterns and WritingProfile proposal from eligible exemplars."""
    res = StyleAppService(Settings(), repo_root=_repo_root()).build_profile(project)
    if json_output:
        typer.echo(json.dumps(res, indent=2))
        return
    console.print(
        f"Profile {res['profile_version_id']} | calibration={res['calibration_state']} | "
        f"patterns={res['pattern_count']} | approval={res['approval_id']}"
    )


@style_app.command("originality")
def style_originality(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Run local n-gram originality screening against permitted corpus sources."""
    res = StyleAppService(Settings(), repo_root=_repo_root()).run_originality(project)
    if json_output:
        typer.echo(json.dumps(res, indent=2))
        return
    console.print(f"Originality status={res['status']} | matches={len(res['matches'])}")


@app.command("backup")
def backup_command(
    output: Annotated[Path, typer.Option("--output", help="Destination zip path for verified data backup.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Create a consistent SQLite + artifact backup zip excluding transient locks and credentials."""
    res = create_data_backup(Settings(), output_zip=output, repo_root=_repo_root())
    if json_output:
        typer.echo(res.model_dump_json(indent=2))
        return
    console.print(f"Backup written to {res.archive_path} ({res.file_count} files, sha256={res.archive_sha256[:12]})")


@app.command("restore")
def restore_command(
    archive: Annotated[Path, typer.Option("--archive", help="Path to AETHER backup zip archive.")],
    target_dir: Annotated[Path, typer.Option("--target-dir", help="Clean destination directory for restored data.")],
    overwrite: Annotated[bool, typer.Option("--overwrite", help="Allow restoring into a non-empty target directory.")] = False,
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Verify SHA-256 backup manifest + SQLite integrity and restore into target directory."""
    res = restore_data_backup(archive, target_data_root=target_dir, allow_overwrite=overwrite)
    if json_output:
        typer.echo(res.model_dump_json(indent=2))
        return
    console.print(
        f"Restored {res.restored_files} files ({res.verified_databases} SQLite DBs verified) into {res.target_data_root}"
    )


@style_app.command("review")
def style_review(
    project: Annotated[str, typer.Option("--project", help="Project slug or ID.")],
    json_output: Annotated[bool, typer.Option("--json", help="Emit JSON output.")] = False,
) -> None:
    """Run 7-category weighted publication style & originality review."""
    res = StyleAppService(Settings(), repo_root=_repo_root()).run_style_review(project)
    if json_output:
        typer.echo(json.dumps(res, indent=2))
        return
    console.print(
        f"Score={res['rubric_total_score']}/100 | hard_failure={res['hard_failure']} | "
        f"originality={res['originality_status']}"
    )


if __name__ == "__main__":
    app()
