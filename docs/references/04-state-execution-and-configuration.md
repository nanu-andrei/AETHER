# AETHER v4.1 reference / chapter 04

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 4. State, execution and configuration

Use Pydantic models for artifacts and a serializable LangGraph state. Store references, not PDFs or large model contexts, in graph state.

```python
# Conceptual state contract; adapt to the installed LangGraph version.
class ResearchState(TypedDict):
    project_id: str
    run_id: str
    stage: str
    status: str  # pending/running/completed/paused/failed
    artifact_ids: dict[str, str]
    stage_attempts: dict[str, int]
    revision_counts: dict[str, int]
    open_issue_ids: list[str]
    approval_ids: list[str]
    config_hash: str
    last_error: str | None
```

Each stage has typed inputs and outputs, input hashes, validation, a bounded retry policy and an artifact manifest. Persist stage status and artifact records transactionally; write files atomically using temporary files and rename. Use stable IDs and idempotent upserts. Reconcile a crash between file writes and database commits. Invalidate downstream artifacts on changed source data, configuration, skill version or accepted evidence; do not silently reuse stale results. Use an exclusive project-run lock. Keep one stable LangGraph `thread_id` per run and resume from its checkpoint, including explicit interrupt/approval handling. Store final status even when a stage fails.

Suggested `project.yaml` (all numerical defaults tunable, not measured performance):

```yaml
project:
  id: wifi-csi-research
  language: en
research:
  objective: Investigate human presence detection using commodity-router Wi-Fi CSI.
  original_work: ./original_work
  selected_papers: []  # objects with title, doi, url or local_path
  keywords: [Wi-Fi CSI, device-free sensing, stationary occupancy]
discovery:
  enabled: true
  max_candidates: 100
  max_auto_selected: 30
  citation_expansion_depth: 1
  open_access_only: true
  require_selected_paper_resolution: true
rag:
  dense_model: BAAI/bge-m3
  reranker_model: BAAI/bge-reranker-v2-m3
  chunk_tokens: 700
  overlap_tokens: 100
  parent_context_tokens: 2000
  dense_candidates: 30
  sparse_candidates: 30
  rerank_candidates: 30
  top_k: 10
  max_retrieval_attempts: 3
llm:
  model: ${GEMINI_MODEL}
  max_concurrency: 1
  max_attempts: 3
  max_tool_calls_per_agent: 20
  allow_paid_fallback: false
manuscript:
  format: ieee
  target_pages: 8
validation:
  max_revision_attempts_per_section: 3
  require_verified_citations: true
  require_verified_results: true
  require_human_approval: true
execution:
  checkpointing: true
  cache_enabled: true
```

Resolve project-relative paths safely. Expand configuration environment placeholders explicitly; do not assume YAML does this. Keep credentials outside project artifacts and logs. Configure request/token/day limits for the actual Gemini model/project, not hardcoded assumed free-tier limits. All agent and structured-output calls must share the limiter. Respect `Retry-After`, apply bounded exponential backoff with jitter on transient failures, and pause on exhausted daily quota rather than loop or rotate keys. Cache by model, inputs, schema, skill version and tool/data versions. Resume after quota recovery via CLI. Validate that the selected Gemini model supports required tools/structured outputs; if incompatible, fail clearly or use an explicitly configured compatible free model. Local-first does not mean offline: model prompts can contain excerpts or unpublished work. Check applicable provider terms and permit only approved data to be sent.
