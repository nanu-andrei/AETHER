# AETHER v4.1 reference / chapter 20

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 20. Local application service, API and real-time transport

### 20.1 Processes and contracts

Run `aether worker` and `aether serve` as two local processes; `aether dev` may supervise both plus the Next.js development server. Do not run a pipeline in a FastAPI request, BackgroundTasks, an SSE generator, or a browser tab. The catalog holds a durable job queue. The worker claims a job with an atomic conditional update, heartbeats a renewable lease, and checks cancellation before each bounded operation. On lease expiry recover via checkpoints and idempotent stage fingerprints. Do not start a second worker while the first still owns the Qdrant files; take a cross-process OS lock and require recovery of stale ownership. A paused run frees the worker slot. Interactive retrieval jobs can execute between bounded stage operations; expose queue position if busy. Browser disconnects never cancel jobs. All changes must go through application services shared by CLI and API.

| Method / route (under `/api/v1`) | Behavior |
|---|---|
| GET `/health`, `/capabilities` | Version, DB health, worker status, provider configuration availability; never secrets |
| GET/POST `/projects` | List/create project; validate slug and input scope |
| GET/PATCH `/projects/{id}` | Read/version config; reject conflicting version and invalidate affected artifacts |
| POST `/projects/{id}/inputs` | Bounded multipart upload; stream, hash, validate, register; no arbitrary paths from browser |
| GET `/projects/{id}/papers` | Paginated papers, access/version/selection/parse statuses, filter/sort |
| PATCH `/projects/{id}/papers/{paper_id}` | User selection decisions, pinned papers, reason; optimistic concurrency |
| GET `/projects/{id}/sources/{source_id}` | Metadata and available page mappings |
| GET `/projects/{id}/sources/{source_id}/pdf` | Authorized immutable PDF, byte ranges, correct media type, no filesystem path exposed |
| POST `/projects/{id}/searches` | Submit scoped retrieval job; return 202 and search ID |
| GET `/projects/{id}/searches/{search_id}` | Pending/result/error, evidence IDs, ranking diagnostics |
| GET `/projects/{id}/evidence` | Paginated and filtered evidence records |
| GET `/projects/{id}/evidence/{evidence_id}` | Exact span, page, relation, source version/hash and validation status |
| GET `/projects/{id}/experiments` | Experiment and result manifests, units, recipe hashes and limitations |
| POST `/projects/{id}/runs` | Create run and enqueue atomically; return 202 + run ID; idempotency key |
| GET `/projects/{id}/runs/{run_id}` | Authoritative snapshot with `last_event_seq` |
| POST `/projects/{id}/runs/{run_id}/pause` | Request safe pause; show pending until checkpoint |
| POST `/projects/{id}/runs/{run_id}/resume` | Validate eligibility; queue continuation with same thread ID |
| POST `/projects/{id}/runs/{run_id}/cancel` | Durable cancel request; stop at safe boundary; do not delete source/drafts |
| GET `/projects/{id}/runs/{run_id}/events` | SSE replay and live stream; event sequence is monotonic |
| GET `/projects/{id}/runs/{run_id}/reviews` | Findings grouped by severity, section and current revision |
| GET/POST `/projects/{id}/runs/{run_id}/approvals` | List or decide pending exact-hash approval; stale approval gets 409 |
| GET `/projects/{id}/sections` | Current section revisions, validation and completeness |
| PUT `/projects/{id}/sections/{section_id}` | Validated AST edit + expected revision; return new revision or 409 |
| GET `/projects/{id}/exports` | Existing export artifacts and validation state |
| POST `/projects/{id}/exports` | Enqueue draft or verified export; reject verified request if gates fail |
| GET `/projects/{id}/artifacts/{artifact_id}/download` | Resolve by registered ID, enforce ownership and safe disposition |

All routes validate UUIDs and project ownership; never accept absolute paths or user-selected SQL. Paginate large collections; return typed DTOs. Use `application/problem+json` with `code`, `detail`, `request_id`, `retryable`, optional safe field errors; never expose tracebacks or raw provider responses. Use 409 for edit/approval conflicts, 422 for invalid data, 429 for local throttles, 503 for unavailable capabilities. A separate mutation-request ID/idempotency key prevents duplicate runs on UI retries. Validate each operation server-side irrespective of frontend state.

Bind to loopback. Use a random local session bootstrap token generated on startup, exchanged for an HttpOnly SameSite=Strict session cookie, validate origin and CSRF for mutations, use host allowlist and no permissive CORS. Do not place token in URL history or logs. Dev proxy must preserve auth and exact allowed origin; production same-origin. No remote LAN deployment by default. Use restrictive CSP (test Monaco/PDF.js worker requirements), no remote scripts/analytics/fonts by default. Serve PDFs through controlled IDs with safe content headers, no embedded document scripts. Render user/provider text as text or sanitized Markdown, not raw HTML. Store no Gemini key in Next.js environment or client JS.

### 20.2 SSE event contract and replay

Events represent durable state changes and bounded tool activity, not hidden chain-of-thought. Use stable event types `run.created`, `run.status`, `stage.started`, `stage.progress`, `stage.completed`, `stage.failed`, `tool.started`, `tool.completed`, `paper.updated`, `retrieval.completed`, `claim.updated`, `review.issue`, `approval.required`, `approval.decided`, `artifact.created`, `quota.wait`, `worker.heartbeat`, `run.completed`. Publish only sanitized tool names, IDs, counts, safe summaries, timing and status. Persist the event in the same transaction as its domain update. Use integer sequence IDs, UTC timestamp, project/run/stage IDs and versioned payload; never stream private prompts, secrets, model reasoning or raw private data. Progress is real counts or indeterminate; never fake percent. Snapshot contains last committed event cursor and stage counts. Event replay is at-least-once; client deduplicates by sequence and refreshes snapshot on gaps, unknown event type or retention truncation. Heartbeat comments every 15 seconds; reconnect and backoff. Stop event stream when run terminal and no new events, or leave it available for later revision events if explicitly specified; use the same behavior across tests.

```python
# src/aether/api/events.py — FastAPI StreamingResponse pattern; repo/auth are application adapters
import asyncio
import json
import time
from fastapi import APIRouter, Request, Header, Query
from fastapi.responses import StreamingResponse

router = APIRouter()

@router.get('/projects/{project_id}/runs/{run_id}/events')
async def run_events(project_id: str, run_id: str, request: Request,
                     after: int = Query(0, ge=0), last_event_id: str | None = Header(None)):
    await authorize_run(request, project_id, run_id)  # implement project/session scope
    cursor = max(after, parse_cursor(last_event_id))  # validate integer or return 400
    async def stream():
        nonlocal cursor
        heartbeat = time.monotonic()
        while not await request.is_disconnected():
            # open/close SQLite connection inside synchronous adapter; no cross-thread conn
            events = await asyncio.to_thread(repo.list_events, project_id, run_id, cursor, 100)
            for evt in events:
                cursor = evt.seq
                payload = json.dumps(evt.model_dump(mode='json'), ensure_ascii=False)
                yield f'id: {evt.seq}\nevent: update\ndata: {payload}\n\n'
            if events:
                heartbeat = time.monotonic()
                continue
            if time.monotonic() - heartbeat >= 15:
                yield ': heartbeat\n\n'
                heartbeat = time.monotonic()
            await asyncio.sleep(0.5)
    return StreamingResponse(stream(), media_type='text/event-stream', headers={
        'Cache-Control': 'no-cache, no-transform', 'X-Accel-Buffering': 'no'
    })
```

Add retention detection, connection caps, per-client cleanup and terminal semantics; `authorize_run`, `parse_cursor` and `repo` are deliberately named application adapters, not supplied by FastAPI. Use an OpenAPI-generated TS DTO client; generate an explicit JSON schema/discriminated union for events too, and validate with Zod or equivalent at runtime. TanStack Query owns server state, Zustand owns only client UI state (panel sizes, view preferences, selections). Avoid duplicating entire research data in Zustand.

```tsx
// web/lib/use-run-events.ts — reconnect, deduplication, snapshot recovery pattern
'use client';
import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { RunEventSchema } from './event-schema';

export function useRunEvents(projectId: string, runId: string, initialSeq: number) {
  const qc = useQueryClient();
  useEffect(() => {
    const key = ['run', projectId, runId];
    let cursor = initialSeq;
    const root = `/api/v1/projects/${encodeURIComponent(projectId)}/runs/${encodeURIComponent(runId)}`;
    const source = new EventSource(`${root}/events?after=${cursor}`);
    const refresh = () => void qc.invalidateQueries({ queryKey: key });
    const handler = (raw: MessageEvent<string>) => {
      try {
        const event = RunEventSchema.parse(JSON.parse(raw.data));
        if (event.run_id !== runId || event.seq <= cursor) return;
        // A global SQLite sequence can skip other runs: do not assume seq+1 continuity.
        cursor = event.seq;
        refresh(); // production: coalesce invalidations and patch typed projections
        // Also invalidate affected paper/evidence/review keys via event-specific mapping.
      } catch { refresh(); }
    };
    source.addEventListener('update', handler as EventListener);
    source.onopen = refresh;
    source.onerror = refresh; // native EventSource reconnects with Last-Event-ID
    return () => { source.removeEventListener('update', handler as EventListener); source.close(); };
  }, [projectId, runId, initialSeq, qc]);
}
```

Use `initialSeq` from an initial snapshot per subscription, not a changing prop that tears down the stream on every event. Expose connected/reconnecting/offline state, handle expired auth, and periodically reconcile with snapshot. Use a bounded activity log and virtualized table; no unbounded browser memory. A reconnect must not animate already completed stages as new. State changes from CLI must appear in the UI. Use `AbortController` for cancellable client GETs; server jobs use explicit cancel actions.
