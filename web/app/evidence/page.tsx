"use client";

import React, { Suspense, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  Database,
  Layers,
  Lock,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import {
  ApiProblemError,
  fetchChunkContext,
  fetchProjects,
  fetchRetrievalStatus,
  rebuildRetrievalIndex,
  searchProjectRetrieval,
  useSessionUnlocked,
  type RetrievalHitSummary,
  type RetrievalSearchResponse,
} from "@/lib/api";

function EvidenceAtlasInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const unlocked = useSessionUnlocked();

  const urlProjectId = searchParams.get("project");
  const projectsQuery = useQuery({
    queryKey: ["projects"],
    queryFn: fetchProjects,
    enabled: unlocked,
  });

  const projects = projectsQuery.data?.items ?? [];
  const activeProjectId = urlProjectId || projects[0]?.project_id || null;

  const [lane, setLane] = useState<"literature" | "original_work">("literature");
  const [mode, setMode] = useState<"hybrid_rerank" | "hybrid" | "dense_only" | "lexical_only">("hybrid_rerank");
  const [queryText, setQueryText] = useState<string>("");
  const [searchResult, setSearchResult] = useState<RetrievalSearchResponse | null>(null);
  const [selectedChunkId, setSelectedChunkId] = useState<string | null>(null);
  const [busy, setBusy] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const statusQuery = useQuery({
    queryKey: ["retrieval-status", activeProjectId],
    queryFn: () => fetchRetrievalStatus(activeProjectId!),
    enabled: Boolean(activeProjectId && unlocked),
  });

  const activeCollection = useMemo(() => {
    const targetName = lane === "original_work" ? "original_research" : "literature_chunks";
    return statusQuery.data?.collections.find((c) => c.collection_name === targetName) ?? null;
  }, [statusQuery.data, lane]);

  const activeHit: RetrievalHitSummary | null = useMemo(() => {
    const hits = searchResult?.hits ?? [];
    if (!hits.length) return null;
    if (selectedChunkId) {
      const found = hits.find((h) => h.chunk_id === selectedChunkId);
      if (found) return found;
    }
    return hits[0] ?? null;
  }, [searchResult, selectedChunkId]);

  const contextQuery = useQuery({
    queryKey: ["chunk-context", activeProjectId, activeHit?.chunk_id],
    queryFn: () => fetchChunkContext(activeProjectId!, activeHit!.chunk_id, 1),
    enabled: Boolean(activeProjectId && activeHit?.chunk_id && unlocked),
  });

  async function handleRebuild() {
    if (!activeProjectId) return;
    setBusy(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const res = await rebuildRetrievalIndex(activeProjectId, { lane });
      setStatusMessage(
        res.chunk_count > 0
          ? `Promoted staged index generation ${res.generation_id.slice(0, 8)}... (${res.chunk_count} chunks across ${res.source_count} sources).`
          : `No registered sources found in ${lane} lane yet.`,
      );
      await queryClient.invalidateQueries({ queryKey: ["retrieval-status", activeProjectId] });
    } catch (err: unknown) {
      setErrorMessage(err instanceof ApiProblemError ? err.message : "Index rebuild failed.");
    } finally {
      setBusy(false);
    }
  }

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    if (!activeProjectId || !queryText.trim()) return;
    setBusy(true);
    setErrorMessage(null);
    setStatusMessage(null);
    try {
      const res = await searchProjectRetrieval(activeProjectId, {
        query: queryText.trim(),
        lane,
        mode,
        top_k: 10,
      });
      setSearchResult(res);
      setSelectedChunkId(res.hits[0]?.chunk_id ?? null);
    } catch (err: unknown) {
      setErrorMessage(err instanceof ApiProblemError ? err.message : "Retrieval query failed.");
    } finally {
      setBusy(false);
    }
  }

  if (!unlocked) {
    return (
      <section data-testid="evidence-atlas" className="mx-auto max-w-4xl rounded-xl border border-[var(--border)] bg-[var(--surface)] p-8">
        <div className="flex items-center gap-3 text-[var(--warning)]">
          <Lock className="h-5 w-5" />
          <h1 className="text-xl font-semibold text-[var(--text)]">Unlock local session to query Evidence Atlas</h1>
        </div>
        <p className="mt-2 text-sm text-[var(--muted)]">
          Use <strong>Unlock session</strong> with your local bootstrap token to inspect project-isolated hybrid RAG collections and exact spans.
        </p>
      </section>
    );
  }

  return (
    <section data-testid="evidence-atlas" className="mx-auto max-w-6xl space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-6">
        <div>
          <p className="font-mono text-xs uppercase tracking-[0.18em] text-[var(--accent)]">
            UI-04 · Evidence Atlas
          </p>
          <h1 className="mt-1 text-2xl font-semibold text-[var(--text)]">
            Hybrid RAG &amp; Exact Source Provenance
          </h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            Isolated factual collections (dense Qdrant + FTS5 lexical + RRF + cross-term reranker) strictly separated from Scriptorium style memory.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label htmlFor="evidence-project-select" className="font-mono text-xs text-[var(--muted)]">
            Project
          </label>
          <select
            id="evidence-project-select"
            value={activeProjectId ?? ""}
            onChange={(e) => {
              setSearchResult(null);
              router.push(`/evidence/?project=${encodeURIComponent(e.target.value)}`);
            }}
            className="rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-1.5 text-sm text-[var(--text)]"
          >
            {projects.length === 0 ? <option value="">No projects yet</option> : null}
            {projects.map((p) => (
              <option key={p.project_id} value={p.project_id}>
                {p.display_name} ({p.slug})
              </option>
            ))}
          </select>
        </div>
      </header>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] px-5 py-3.5 text-xs">
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-1 rounded-lg border border-[var(--border)] bg-[var(--bg)] p-1">
            <button
              type="button"
              onClick={() => {
                setLane("literature");
                setSearchResult(null);
              }}
              className={`rounded px-2.5 py-1 font-medium ${
                lane === "literature" ? "bg-[var(--accent)] text-[var(--accent-fg)]" : "text-[var(--muted)]"
              }`}
            >
              Factual Literature
            </button>
            <button
              type="button"
              onClick={() => {
                setLane("original_work");
                setSearchResult(null);
              }}
              className={`rounded px-2.5 py-1 font-medium ${
                lane === "original_work" ? "bg-[var(--accent)] text-[var(--accent-fg)]" : "text-[var(--muted)]"
              }`}
            >
              Original Research
            </button>
          </div>

          <span className="inline-flex items-center gap-1.5 font-mono text-[var(--muted)]">
            <Database className="h-3.5 w-3.5 text-[var(--accent)]" />
            {activeCollection?.state === "active"
              ? `Gen ${activeCollection.active_generation_id?.slice(0, 8)} · ${activeCollection.eligible_chunk_count}/${activeCollection.chunk_count} eligible chunks · ${activeCollection.model_revision}`
              : "Unindexed collection"}
          </span>
        </div>

        <button
          type="button"
          disabled={!activeProjectId || busy}
          onClick={handleRebuild}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 font-medium text-[var(--text)] hover:border-[var(--accent)] disabled:opacity-50"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          <span>Parse &amp; Rebuild Index</span>
        </button>
      </div>

      <form
        onSubmit={handleSearch}
        className="grid gap-3 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 md:grid-cols-[1fr_200px_auto]"
      >
        <div>
          <label htmlFor="evidence-query-input" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--muted)]">
            Evidence query
          </label>
          <input
            id="evidence-query-input"
            value={queryText}
            onChange={(e) => setQueryText(e.target.value)}
            placeholder="e.g., normalized subcarrier variance static RF drift"
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm text-[var(--text)]"
          />
        </div>
        <div>
          <label htmlFor="retrieval-mode-select" className="block font-mono text-[11px] uppercase tracking-wider text-[var(--muted)]">
            Retrieval strategy
          </label>
          <select
            id="retrieval-mode-select"
            value={mode}
            onChange={(e) => setMode(e.target.value as typeof mode)}
            className="mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--bg)] px-3 py-2 text-sm text-[var(--text)]"
          >
            <option value="hybrid_rerank">Hybrid RRF + Rerank</option>
            <option value="hybrid">Hybrid RRF only</option>
            <option value="dense_only">Dense vector only</option>
            <option value="lexical_only">FTS5 lexical only</option>
          </select>
        </div>
        <div className="flex items-end">
          <button
            type="submit"
            disabled={!activeProjectId || busy || !queryText.trim()}
            className="inline-flex items-center gap-2 rounded-lg bg-[var(--accent)] px-4 py-2 text-sm font-medium text-[var(--accent-fg)] disabled:opacity-50"
          >
            <Search className="h-4 w-4" />
            <span>Search Evidence</span>
          </button>
        </div>
      </form>

      {statusMessage ? (
        <div data-testid="retrieval-status-banner" className="rounded-lg border border-[var(--success)]/40 bg-[var(--success)]/10 px-4 py-2.5 text-sm text-[var(--success)]">
          {statusMessage}
        </div>
      ) : null}
      {errorMessage ? (
        <div role="alert" className="rounded-lg border border-[var(--danger)]/50 bg-[var(--danger)]/10 px-4 py-2.5 text-sm text-[var(--danger)]">
          {errorMessage}
        </div>
      ) : null}

      {searchResult?.insufficient_evidence ? (
        <div
          data-testid="insufficient-evidence-banner"
          className="flex items-start gap-2.5 rounded-xl border border-[var(--warning)]/50 bg-[var(--warning)]/10 p-4 text-sm text-[var(--warning)]"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <div>
            <p className="font-semibold">Insufficient evidence for this query</p>
            <p className="mt-0.5 text-xs text-[var(--text)]">
              No verified eligible passages met lexical/rerank grounding criteria ({searchResult.latency_ms} ms). Expand literature or refine technical terms.
            </p>
          </div>
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-[1.1fr_1fr]">
        <div data-testid="retrieval-hit-list" className="space-y-3">
          {!searchResult ? (
            <div className="rounded-xl border border-dashed border-[var(--border)] bg-[var(--surface)] p-8 text-center text-sm text-[var(--muted)]">
              Run a query or rebuild the index to inspect dense, lexical, RRF, and reranked evidence candidates.
            </div>
          ) : searchResult.hits.length === 0 ? null : (
            searchResult.hits.map((hit, idx) => {
              const selected = activeHit?.chunk_id === hit.chunk_id;
              return (
                <button
                  key={hit.chunk_id}
                  type="button"
                  onClick={() => setSelectedChunkId(hit.chunk_id)}
                  className={`w-full rounded-xl border p-4 text-left transition-colors ${
                    selected
                      ? "border-[var(--accent)] bg-[var(--surface-raised)]"
                      : "border-[var(--border)] bg-[var(--surface)] hover:border-[var(--accent)]/60"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
                    <span className="text-[var(--accent)]">
                      #{idx + 1} · {hit.section_path.join(" > ") || "Document"} · p.{hit.page_index + 1}
                    </span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {hit.rerank_score !== null && hit.rerank_score !== undefined ? (
                        <span className="rounded border border-[var(--success)]/40 bg-[var(--success)]/10 px-1.5 py-0.5 text-[var(--success)]">
                          rerank {hit.rerank_score.toFixed(2)}
                        </span>
                      ) : null}
                      <span className="rounded border border-[var(--border)] px-1.5 py-0.5 text-[var(--muted)]">
                        RRF #{hit.rrf_rank}
                      </span>
                      <span className="rounded border border-[var(--border)] px-1.5 py-0.5 text-[var(--muted)]">
                        D:{hit.dense_rank ?? "-"} / L:{hit.lexical_rank ?? "-"}
                      </span>
                    </div>
                  </div>
                  <p className="mt-2 text-sm leading-relaxed text-[var(--text)]">{hit.text}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-3 font-mono text-[10px] text-[var(--muted)]">
                    <span>span [{hit.block_start}:{hit.block_end})</span>
                    <span>sha {hit.source_hash.slice(0, 12)}...</span>
                    <span>{hit.element_kind}</span>
                  </div>
                </button>
              );
            })
          )}
        </div>

        <aside
          data-testid="evidence-context-inspector"
          className="h-fit rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5 space-y-4"
        >
          {!activeHit ? (
            <div className="flex items-center gap-2 text-sm text-[var(--muted)]">
              <Sparkles className="h-4 w-4" />
              <span>Select any retrieved passage to inspect exact block spans and parent context.</span>
            </div>
          ) : (
            <>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-mono text-[11px] uppercase tracking-wider text-[var(--accent)]">
                    Exact Locator Provenance
                  </p>
                  <h2 className="mt-1 text-base font-semibold text-[var(--text)]">
                    Page {activeHit.page_index + 1} · {activeHit.section_path.join(" > ") || "Document"}
                  </h2>
                </div>
                {activeHit.eligible_for_evidence ? (
                  <span className="inline-flex items-center gap-1 rounded border border-[var(--success)]/50 bg-[var(--success)]/10 px-2 py-0.5 text-[11px] text-[var(--success)]">
                    <ShieldCheck className="h-3.5 w-3.5" /> Eligible
                  </span>
                ) : null}
              </div>

              <div className="rounded-lg border border-[var(--border)] bg-[var(--bg)] p-3 font-mono text-[11px] space-y-1 text-[var(--muted)]">
                <div>Source ID: <span className="text-[var(--text)]">{activeHit.source_id}</span></div>
                <div>Block ID: <span className="text-[var(--text)]">{activeHit.block_id}</span></div>
                <div>Offsets: <span className="text-[var(--text)]">[{activeHit.block_start}, {activeHit.block_end})</span> ({activeHit.coordinate_system})</div>
              </div>

              <div className="space-y-2">
                <div className="flex items-center gap-1.5 font-mono text-[11px] uppercase tracking-wider text-[var(--muted)]">
                  <Layers className="h-3.5 w-3.5 text-[var(--accent)]" />
                  <span>Adjacent &amp; Parent Section Context ({contextQuery.data?.items.length ?? 0})</span>
                </div>
                {(contextQuery.data?.items ?? []).map((ctxHit) => (
                  <div
                    key={ctxHit.chunk_id}
                    className={`rounded-lg border p-3 text-xs leading-relaxed ${
                      ctxHit.chunk_id === activeHit.chunk_id
                        ? "border-[var(--accent)] bg-[var(--bg)] text-[var(--text)]"
                        : "border-[var(--border)] bg-[var(--bg)]/60 text-[var(--muted)]"
                    }`}
                  >
                    <div className="mb-1 font-mono text-[10px] text-[var(--accent)]">
                      p.{ctxHit.page_index + 1} · [{ctxHit.block_start}:{ctxHit.block_end})
                    </div>
                    <p>{ctxHit.text}</p>
                  </div>
                ))}
              </div>

              {activeProjectId ? (
                <Link
                  href={`/library/?project=${encodeURIComponent(activeProjectId)}`}
                  className="inline-flex items-center rounded-lg border border-[var(--border)] bg-[var(--surface-raised)] px-3 py-1.5 text-xs font-medium text-[var(--text)] hover:border-[var(--accent)]"
                >
                  Open source in Literature Vault
                </Link>
              ) : null}
            </>
          )}
        </aside>
      </div>
    </section>
  );
}

export default function EvidencePage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-6xl rounded-xl border border-[var(--border)] bg-[var(--surface)] p-8 font-mono text-sm text-[var(--muted)]">
          Loading Evidence Atlas...
        </div>
      }
    >
      <EvidenceAtlasInner />
    </Suspense>
  );
}
