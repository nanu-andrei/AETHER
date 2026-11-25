"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Compass, Cpu, FolderPlus, Lock, Play, ShieldCheck, Sparkles } from "lucide-react";
import { ObservatoryHeroField } from "@/components/observatory-hero-field";
import {
  ApiProblemError,
  createProject,
  fetchCapabilities,
  fetchProjects,
  setupSampleProject,
  startProjectRun,
  useSessionUnlocked,
} from "@/lib/api";

export default function LaunchpadPage() {
  const router = useRouter();
  const queryClient = useQueryClient();
  const unlocked = useSessionUnlocked();
  const [wizardOpen, setWizardOpen] = useState<boolean>(false);
  const [slug, setSlug] = useState<string>("wifi-csi-sample");
  const [displayName, setDisplayName] = useState<string>("Wi-Fi CSI Presence Study");
  const [objective, setObjective] = useState<string>(
    "Investigate device-free Wi-Fi CSI human presence detection and calibration limits.",
  );
  const [initSample, setInitSample] = useState<boolean>(true);
  const [autoStart, setAutoStart] = useState<boolean>(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState<boolean>(false);

  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
    enabled: unlocked,
  });

  const capsQuery = useQuery({
    queryKey: ["capabilities"],
    queryFn: fetchCapabilities,
    enabled: unlocked,
  });

  async function handleCreateSubmit(e: React.FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setSubmitError(null);
    try {
      const created = await createProject({
        slug: slug.trim().toLowerCase(),
        display_name: displayName.trim() || slug.trim(),
        objective: objective.trim(),
      });
      let runParam = "";
      if (initSample) {
        await setupSampleProject(created.project_id);
        if (autoStart) {
          const started = await startProjectRun(created.project_id);
          runParam = `&run=${encodeURIComponent(started.run_id)}`;
        }
      }
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
      router.push(`/workspace/?project=${encodeURIComponent(created.project_id)}${runParam}`);
    } catch (err: unknown) {
      setSubmitError(err instanceof ApiProblemError ? err.message : "Project creation failed.");
    } finally {
      setSubmitting(false);
    }
  }

  const projects = projectsQuery.data?.items ?? [];

  return (
    <section data-testid="project-launchpad" className="mx-auto max-w-5xl space-y-6">
      <div className="relative overflow-hidden rounded-2xl border border-[var(--border)] bg-gradient-to-br from-[var(--surface)] via-[var(--surface)] to-[var(--surface-raised)] p-6 sm:p-8 lg:p-10 shadow-[var(--shadow)]">
        <ObservatoryHeroField />
        <div className="relative z-10">
          <div className="flex flex-wrap items-center gap-2.5">
            <p className="font-mono text-xs uppercase tracking-[0.22em] text-[var(--accent)]">
              AETHER · Observatory of Knowledge
            </p>
            <span className="rounded-full border border-[var(--border)] bg-[var(--surface-raised)]/90 px-2.5 py-0.5 font-mono text-[11px] text-[var(--muted)]">
              v0.1.0 · Local-First Windows
            </span>
          </div>
          <h1
            style={{ fontSize: "clamp(2.25rem, 3.8vw, 3.5rem)" }}
            className="mt-4 max-w-3xl font-serif font-medium leading-[1.08] tracking-tight text-[var(--text)]"
          >
            Source-grounded scientific research workbench
          </h1>
          <p className="mt-4 max-w-2xl text-sm sm:text-base leading-relaxed text-[var(--muted)]">
            Deterministic 20-stage orchestration, isolated project evidence stores,
            Scriptorium craft verification, and human-gated publication workflows running
            locally on Windows.
          </p>
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <button
              type="button"
              onClick={() => setWizardOpen((v) => !v)}
              className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2.5 text-sm font-medium text-[var(--accent-fg)] transition-opacity hover:opacity-90"
            >
              <FolderPlus className="h-4 w-4" />
              <span>New project</span>
            </button>
            <Link
              href="/settings/"
              className="inline-flex items-center gap-2 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)]/90 px-4 py-2.5 text-sm font-medium text-[var(--text)] hover:border-[var(--accent)]"
            >
              <Cpu className="h-4 w-4 text-[var(--accent)]" />
              <span>Inspect local capabilities</span>
            </Link>
          </div>

          <div className="mt-8 grid grid-cols-1 gap-3 border-t border-[var(--border)]/80 pt-5 sm:grid-cols-3">
            <div className="rounded-xl border border-[var(--border)]/80 bg-[var(--bg)]/55 p-3.5">
              <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.14em] text-[var(--accent)]">
                <Compass className="h-3.5 w-3.5" />
                <span>9-Screen Observatory</span>
              </div>
              <p className="mt-1.5 text-xs text-[var(--muted)]">
                Evidence Atlas, Experiment Lab, Manuscript Studio, Review Tribunal &amp; Mnemosyne.
              </p>
            </div>
            <div className="rounded-xl border border-[var(--border)]/80 bg-[var(--bg)]/55 p-3.5">
              <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.14em] text-[var(--success)]">
                <ShieldCheck className="h-3.5 w-3.5" />
                <span>Span Provenance</span>
              </div>
              <p className="mt-1.5 text-xs text-[var(--muted)]">
                Verified evidence RAG stays strictly isolated from Scriptorium style guidance.
              </p>
            </div>
            <div className="rounded-xl border border-[var(--border)]/80 bg-[var(--bg)]/55 p-3.5">
              <div className="flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.14em] text-[var(--secondary)]">
                <Sparkles className="h-3.5 w-3.5" />
                <span>Canonical Core</span>
              </div>
              <p className="mt-1.5 text-xs text-[var(--muted)]">
                Local SQLite &amp; embedded Qdrant with opt-in free-tier Gemini synthesis.
              </p>
            </div>
          </div>

          {capsQuery.data && (
            <div className="mt-4 flex flex-wrap items-center gap-4 border-t border-[var(--border)]/60 pt-3 font-mono text-xs text-[var(--muted)]">
              <span>
                Local core:{" "}
                <strong className={capsQuery.data.local_ready ? "text-[var(--success)]" : "text-[var(--danger)]"}>
                  {capsQuery.data.local_ready ? "ready" : "blocked"}
                </strong>
              </span>
              <span>
                Gemini provider:{" "}
                <strong className="text-[var(--text)]">{capsQuery.data.provider_config_state}</strong>
              </span>
              <span>
                External inference:{" "}
                <strong className="text-[var(--text)]">
                  {capsQuery.data.allow_external_llm ? "enabled" : "disabled (local-first)"}
                </strong>
              </span>
            </div>
          )}
        </div>
      </div>

      {wizardOpen && (
        <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
          <h2 className="text-base font-semibold text-[var(--text)]">Create isolated research workspace</h2>
          {!unlocked ? (
            <div className="mt-3 flex items-center gap-2 rounded-lg border border-[var(--warning)]/40 bg-[var(--surface-raised)] p-4 text-sm text-[var(--warning)]">
              <Lock className="h-4 w-4 shrink-0" />
              <span>Unlock your local loopback session via the header button before creating a project.</span>
            </div>
          ) : (
            <form onSubmit={handleCreateSubmit} className="mt-4 space-y-4">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="project-slug" className="block font-mono text-xs text-[var(--muted)]">
                    Project slug
                  </label>
                  <input
                    id="project-slug"
                    type="text"
                    required
                    pattern={"[a-z0-9][a-z0-9\\-]{1,62}[a-z0-9]"}
                    value={slug}
                    onChange={(e) => setSlug(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-2 font-mono text-sm text-[var(--text)] focus:border-[var(--focus)] focus:outline-none"
                  />
                </div>
                <div>
                  <label htmlFor="project-name" className="block font-mono text-xs text-[var(--muted)]">
                    Display name
                  </label>
                  <input
                    id="project-name"
                    type="text"
                    required
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-2 text-sm text-[var(--text)] focus:border-[var(--focus)] focus:outline-none"
                  />
                </div>
              </div>

              <div>
                <label htmlFor="project-objective" className="block font-mono text-xs text-[var(--muted)]">
                  Research objective
                </label>
                <textarea
                  id="project-objective"
                  required
                  minLength={5}
                  rows={2}
                  value={objective}
                  onChange={(e) => setObjective(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-2 text-sm text-[var(--text)] focus:border-[var(--focus)] focus:outline-none"
                />
              </div>

              <div className="rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] p-4 space-y-2">
                <label className="flex items-start gap-2.5 text-sm text-[var(--text)] cursor-pointer">
                  <input
                    type="checkbox"
                    checked={initSample}
                    onChange={(e) => setInitSample(e.target.checked)}
                    className="mt-1"
                  />
                  <span>
                    <strong className="inline-flex items-center gap-1.5">
                      <Sparkles className="h-3.5 w-3.5 text-[var(--accent)]" />
                      Initialize Sample workspace · synthetic research
                    </strong>
                    <span className="block text-xs text-[var(--muted)]">
                      Copies licensed synthetic PDF &amp; CSV fixtures into project storage for offline vertical-slice execution.
                    </span>
                  </span>
                </label>
                {initSample && (
                  <label className="ml-6 flex items-center gap-2 text-xs text-[var(--muted)] cursor-pointer">
                    <input
                      type="checkbox"
                      checked={autoStart}
                      onChange={(e) => setAutoStart(e.target.checked)}
                    />
                    <span>Immediately enqueue initial vertical-slice run</span>
                  </label>
                )}
              </div>

              {submitError && (
                <div role="alert" className="text-sm text-[var(--danger)]">
                  {submitError}
                </div>
              )}

              <div className="flex items-center gap-3">
                <button
                  type="submit"
                  disabled={submitting}
                  className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[var(--accent-fg)] disabled:opacity-50"
                >
                  <Play className="h-4 w-4" />
                  <span>{submitting ? "Creating workspace..." : "Create & open workspace"}</span>
                </button>
              </div>
            </form>
          )}
        </div>
      )}

      <div className="rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold text-[var(--text)]">Recent local projects</h2>
          {unlocked && (
            <span className="font-mono text-xs text-[var(--muted)]">{projects.length} workspace(s)</span>
          )}
        </div>

        {!unlocked ? (
          <p className="mt-2 text-sm text-[var(--muted)]">
            Session is locked. Authenticate via <strong>Unlock session</strong> in the header or create a
            project via CLI (<code className="font-mono">aether init</code>) to inspect persisted runs.
          </p>
        ) : projectsQuery.isLoading ? (
          <p className="mt-3 font-mono text-xs text-[var(--muted)]">Loading persisted projects...</p>
        ) : projects.length === 0 ? (
          <p className="mt-2 text-sm text-[var(--muted)]">
            No local research projects exist yet. Click <strong>New project</strong> above to create one.
          </p>
        ) : (
          <ul className="mt-4 divide-y divide-[var(--border)]">
            {projects.map((proj) => (
              <li key={proj.project_id} className="py-4 flex flex-wrap items-center justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2.5">
                    <span className="text-sm font-semibold text-[var(--text)]">{proj.display_name}</span>
                    <span className="rounded border border-[var(--border)] bg-[var(--surface-raised)] px-2 py-0.5 font-mono text-[11px] text-[var(--muted)]">
                      {proj.slug}
                    </span>
                    {proj.latest_run && (
                      <span className="rounded bg-[var(--surface-raised)] px-2 py-0.5 font-mono text-[11px] text-[var(--accent)]">
                        {proj.latest_run.status.replaceAll("_", " ")}
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-[var(--muted)] line-clamp-2">{proj.objective}</p>
                </div>
                <Link
                  href={`/workspace/?project=${encodeURIComponent(proj.project_id)}${
                    proj.latest_run ? `&run=${encodeURIComponent(proj.latest_run.run_id)}` : ""
                  }`}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)]"
                >
                  <span>Open Mission Control</span>
                  <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
