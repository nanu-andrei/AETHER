"""Typer CLI entrypoint for AETHER."""

from __future__ import annotations

import json
import secrets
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
from aether.domain.statuses import CapabilityState
from aether.services.doctor import run_doctor
from aether.services.projects import ProjectService

app = typer.Typer(
    name="aether",
    help="AETHER: Local-first AI-assisted scientific research workbench.",
    no_args_is_help=True,
)
db_app = typer.Typer(help="Database migration utilities.")
projects_app = typer.Typer(help="Manage isolated local research projects.")
app.add_typer(db_app, name="db")
app.add_typer(projects_app, name="projects")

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
        bootstrap_file.parent.mkdir(parents=True, exist_ok=True)
        bootstrap_file.write_text(token, encoding="utf-8")
    else:
        console.print("AETHER API listening on loopback; provide startup bootstrap token via launcher.")
    fastapi_app = create_app(settings, bootstrap_token=token, repo_root=_repo_root())
    uvicorn.run(fastapi_app, host="127.0.0.1", port=settings.port, log_level="info")


if __name__ == "__main__":
    app()
