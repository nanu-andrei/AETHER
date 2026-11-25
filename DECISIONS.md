# Architecture decisions

- D001: local-first Python 3.12 + FastAPI + static Next.js + one durable worker; no Docker.
- D002: coding via agy Hydrogen; runtime configurable free Gemini API, distinct credentials and quota.
- D003: SQLite canonical; Qdrant and LadybugDB projections; optional Obsidian export.
- D004: LangGraph enforced workflow and scoped Deep Agents; 20 stages, 25 runtime skills.
- D005: factual vs style retrieval isolation; verified ranked exemplars and originality review.
- D006: controlled evaluated learning, approval and rollback; no self-rewriting.
- D007: premium nine-screen UI, development-only MCP, no paid generation.
- D008: strict 32-gate release contract; no blocked gate counted as pass.
- D009 (2026-11-25): Canonical milestone numbering follows `TASKS.md` (`M0..M10`), superseding Ch. 12.3 `M0..M7` for traceability.
- D010 (2026-11-25): Canonical auxiliary skill slug is `improvement-learning` (`AUX-03`, matching Ch. 32 & `kit-manifest.json`), not `iterative-improvement`.
- D011 (2026-11-25): Consolidate all backend modules under `src/aether/` (`config, domain, storage, llm, agents, workflow, academic, parsing, retrieval, evidence, experiments, manuscript, memory, writing_style, release, services, api, worker`).
- D012 (2026-11-25): Implement `UI-09` Mnemosyne as static-export route `/memory/` (`web/app/memory/page.tsx`) using `?project=...` query parameters to satisfy `output: 'export'`.
- D013 (2026-11-25): Keep strict `StageStatus` on `stage_attempts` and `RunStatus` on `runs`; project `waiting_approval`/`waiting_quota` onto UI stage read DTOs only.
- D014 (2026-11-25): Expand `ApprovalKind` to all 9 exact-hash gates (`external_data_scope`, `missing_selected_paper_waiver`, `extraction_quality`, `analysis_plan`, `contribution_statement`, `final_manuscript`, `revision_candidate`, `policy_activation`, `style_profile`) and track `FreshnessStatus` separately.
- D015 (2026-11-25): Maintain `docs/requirements.json` (61 mandatory IDs checked by `verify-kit.py` & `check-release-ledger.py`) alongside `docs/acceptance/requirements.yaml` (78 IDs including `AUX-01..05` and `TOOL-*` families); `src/aether/release/` validates both.
- D016 (2026-11-25): Enforce tool registry parity across Ch. 05, 06, 16, 29, 32, and 38 with explicit separation of LLM-visible `StructuredTool`s vs internal infrastructure tools.
- D017 (2026-11-25): Include `ui_sessions`, `schema_migrations`, `instance_metadata`, and `venue_rankings` in `catalog.sqlite` and Scriptorium tables (`exemplar_records`, `move_observations`, `style_patterns`, `style_profiles`, `style_reviews`, `originality_checks`) in `research.sqlite`.
- D018 (2026-11-25): M1 dense retrieval uses deterministic `LocalHashEmbedder` (384-d L2 unit vectors) with embedded Qdrant + SQLite FTS5 when local `BAAI/bge-m3` weights are absent, preserving swappable `TextEmbedder` protocol for M3 full benchmark.
- D019 (2026-11-25): Configure Zod v4 `z.config({ jitless: true })` in frontend providers and event schemas so strict CSP `script-src` executes without `'unsafe-eval'` or `Function("")` violations.
- D020 (2026-11-25): Keep `GET /api/v1/auth/session` non-error (`200 OK {authenticated: false}`) on unauthenticated checks to avoid startup browser 403 console errors while keeping all workspace/project/capabilities routes strictly gated by `require_session` (403).
- D021 (2026-11-25): Add forward migration `RESEARCH_V2_SQL` (`paper_locations`, `discovery_queries`, and `papers` retraction/override columns) and atomically fold duplicate-DOI discovery rows during `update_paper` ambiguity resolution instead of failing on `UNIQUE(normalized_doi)`.
- D022 (2026-11-25): Render authenticated source PDFs in UI-03 Literature Vault using `pdfjs-dist` `<canvas>` (`isEvalSupported: false`) with local same-origin `/pdf.worker.min.mjs` under CSP `worker-src 'self'`, preserving strict `object-src 'none'` and `X-Frame-Options: DENY` on API responses.
- D023 (2026-11-25): Scope `ChunkRecord.chunk_id` UUIDv5 generation with `:generation_id` cleanly so staged collection rebuilds preserve retired `chunks` rows and `evidence` foreign-key lineage without `UNIQUE(chunk_id)` collisions, while mapping `source_type="literature"` to `('literature', 'pdf')` in `lexical_ids` so both M1 and M2 PDFs index uniformly.
- D024 (2026-11-25): Add forward migration `RESEARCH_V3_SQL` (`staged_claims`, `contributions`) for pre-manuscript claim verification (`STG-10`) and exact-hash contribution approvals (`STG-13`), keeping manuscript-bound `claims` linked cleanly to `section_revisions` when `STG-15` authors sections.

- **D025 (M5 — Optimistic concurrency, automatic hash invalidation & compiler-absence honesty)**: `ProjectRepository.record_section_revision_with_claims` checks `expected_revision_id` atomically when `check_concurrency=True` (raising `ConflictError` `409`), marks prior active `final_manuscript` approvals `'stale'` and active `'open'` `review_issues` `'stale'` inside the same SQLite transaction, and computes `manuscript_hash` across canonical ordered section revisions. Because Windows host lacks `xelatex`/`pdflatex`, `compile_tex_sandboxed` returns `"compiler_unavailable"` cleanly and `export_manuscript_bundle` stages verified `manuscript.md`, `paper.tex`, `references.bib`, `figures/*`, `reports/review_report.json`, and `reproducibility/manifest.json` inside a zip-slip-safe archive excluding raw third-party PDFs without fabricating `paper.pdf` (`tests/unit/test_m5_manuscript_and_export.py`, `tests/integration/test_m5_review_and_export_api.py`).

Append new decisions with date, rationale, options, affected tests and approval where required.
