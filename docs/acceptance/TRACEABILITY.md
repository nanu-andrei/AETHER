# AETHER Requirements Traceability Matrix

Canonical mapping from all 78 mandatory requirement IDs (`REL-001..032`, `STG-01..20`, `AUX-01..05`, `UI-01..09`, `TOOL-*`) to actual implemented modules and executed test suites.

## Release Gates (`REL-001..032`)

| ID | Implemented Modules | Executed Test Suites | Human Gate |
|---|---|---|---|
| REL-001 | `Launch-AETHER.cmd`, `scripts/setup.ps1`, `scripts/start.ps1`, `scripts/stop.ps1`, `src/aether/cli.py` | `tests/integration/test_m9_recovery_and_startup.py`, `tests/integration/test_api_and_doctor.py` | No |
| REL-002 | `pyproject.toml`, `requirements.lock`, `web/package.json`, `web/package-lock.json`, `scripts/setup.ps1` | `tests/unit/test_config.py`, `tests/integration/test_m10_release_traceability.py` | No |
| REL-003 | `src/aether/workflow/registry.py`, `src/aether/workflow/vertical_slice.py`, `src/aether/agents/tool_registry.py` | `tests/unit/test_registry_parity.py`, `tests/integration/test_m10_release_traceability.py` | No |
| REL-004 | `src/aether/llm/provider.py`, `src/aether/llm/catalog.py`, `src/aether/llm/gateway.py`, `src/aether/agents/factory.py` | `tests/unit/test_llm_guardrails.py`, `tests/live/test_gemini_smoke.py`, `tests/live/test_m1_gateway_live.py` | No |
| REL-005 | `src/aether/academic/identity.py`, `src/aether/academic/download.py`, `src/aether/academic/pipeline.py`, `src/aether/storage/blobs.py` | `tests/unit/test_m2_academic_and_ssrf.py`, `tests/integration/test_m2_discovery_acquisition.py`, `tests/live/test_m2_providers_live.py` | No |
| REL-006 | `src/aether/parsing/docling_adapter.py`, `src/aether/parsing/pymupdf_adapter.py`, `src/aether/parsing/structure.py`, `src/aether/parsing/pipeline.py` | `tests/unit/test_m1_vertical_components.py`, `tests/unit/test_m3_parsing_and_retrieval.py` | No |
| REL-007 | `src/aether/retrieval/dense.py`, `src/aether/retrieval/lexical.py`, `src/aether/retrieval/fusion.py`, `src/aether/retrieval/reranker.py`, `src/aether/retrieval/service.py` | `tests/unit/test_m3_parsing_and_retrieval.py`, `tests/integration/test_m3_rag_benchmark_and_api.py` | No |
| REL-008 | `src/aether/experiments/ingestion.py`, `src/aether/experiments/runner.py`, `src/aether/experiments/recipes/binary_detection.py`, `src/aether/evidence/verification.py` | `tests/unit/test_m4_recipes_and_claims.py`, `tests/integration/test_m4_experiments_and_gates.py` | No |
| REL-009 | `src/aether/evidence/spans.py`, `src/aether/evidence/verification.py`, `src/aether/manuscript/review.py` | `tests/unit/test_m4_recipes_and_claims.py`, `tests/integration/test_m4_experiments_and_gates.py`, `tests/unit/test_m5_manuscript_and_export.py` | No |
| REL-010 | `src/aether/manuscript/export.py`, `src/aether/manuscript/authoring.py`, `src/aether/api/routes/manuscript.py`, `src/aether/api/routes/runs.py` | `tests/unit/test_m5_manuscript_and_export.py`, `tests/integration/test_m5_review_and_export_api.py`, `tests/integration/test_m9_recovery_and_startup.py` | No |
| REL-011 | `src/aether/manuscript/latex.py`, `src/aether/manuscript/bibtex.py`, `src/aether/manuscript/figures.py`, `src/aether/manuscript/export.py` | `tests/unit/test_m5_manuscript_and_export.py`, `tests/integration/test_m5_review_and_export_api.py`, `tests/integration/test_m10_release_traceability.py` | Yes |
| REL-012 | `src/aether/worker/runner.py`, `src/aether/storage/locks.py`, `src/aether/workflow/vertical_slice.py`, `src/aether/storage/repositories.py` | `tests/integration/test_m1_vertical_slice.py`, `tests/integration/test_m9_recovery_and_startup.py` | No |
| REL-013 | `src/aether/api/auth.py`, `src/aether/agents/guard.py`, `src/aether/academic/download.py`, `src/aether/storage/paths.py` | `tests/unit/test_blobs_and_paths.py`, `tests/unit/test_m2_academic_and_ssrf.py`, `tests/integration/test_m9_recovery_and_startup.py` | No |
| REL-014 | `src/aether/api/app.py`, `web/app/page.tsx`, `web/app/workspace/page.tsx`, `web/app/settings/page.tsx` | `web/tests/e2e/m0-shell.spec.ts`, `web/tests/e2e/m8-visual-audit.spec.ts` | No |
| REL-015 | `web/styles/tokens.css`, `web/components/aether-shell.tsx`, `web/components/observatory-hero-field.tsx`, `web/app/page.tsx` | `web/tests/e2e/m8-visual-audit.spec.ts`, `web/tests/unit/shell.test.tsx` | Yes |
| REL-016 | `web/styles/tokens.css`, `web/components/aether-shell.tsx`, `web/components/observatory-hero-field.tsx` | `web/tests/e2e/m0-shell.spec.ts`, `web/tests/e2e/m8-visual-audit.spec.ts` | Yes |
| REL-017 | `scripts/verify-release.ps1`, `src/aether/release/benchmarks.py`, `src/aether/release/verifier.py` | `tests/integration/test_m10_release_traceability.py` | No |
| REL-018 | `web/docs/component-sources.json`, `web/components/observatory-hero-field.tsx`, `scripts/configure-mcp.py` | `web/tests/e2e/m0-shell.spec.ts`, `web/tests/e2e/m8-visual-audit.spec.ts`, `tests/integration/test_m10_release_traceability.py` | No |
| REL-019 | `README.md`, `docs/USER_GUIDE.md`, `scripts/backup.ps1`, `src/aether/services/backup.py` | `tests/integration/test_m10_release_traceability.py` | Yes |
| REL-020 | `src/aether/release/evaluator.py`, `src/aether/release/verifier.py`, `scripts/verify-release.ps1`, `scripts/check-release-ledger.py` | `tests/unit/test_release_evaluator.py`, `tests/integration/test_m10_release_traceability.py` | Yes |
| REL-021 | `src/aether/memory/graph_store.py`, `src/aether/memory/models.py`, `src/aether/memory/projection.py` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m6_memory_and_revisions_api.py` | No |
| REL-022 | `src/aether/memory/revisions.py`, `src/aether/memory/models.py`, `src/aether/services/memory.py` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m6_memory_and_revisions_api.py` | No |
| REL-023 | `src/aether/memory/recall.py`, `skills/research-memory-recall/SKILL.md` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m6_memory_and_revisions_api.py` | No |
| REL-024 | `src/aether/memory/projection.py`, `src/aether/memory/vault.py`, `src/aether/services/memory.py` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m6_memory_and_revisions_api.py` | No |
| REL-025 | `src/aether/memory/evolution.py`, `skills/improvement-learning/SKILL.md`, `src/aether/services/memory.py` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m6_memory_and_revisions_api.py` | Yes |
| REL-026 | `web/app/memory/page.tsx`, `src/aether/api/routes/memory.py`, `src/aether/services/memory.py` | `web/tests/e2e/m6-memory.spec.ts`, `tests/integration/test_m6_memory_and_revisions_api.py` | Yes |
| REL-027 | `src/aether/memory/revisions.py`, `src/aether/services/memory.py`, `src/aether/api/routes/memory.py` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m6_memory_and_revisions_api.py` | No |
| REL-028 | `src/aether/writing_style/ranking.py`, `src/aether/writing_style/selection.py`, `config/style_sources.yaml`, `config/icore2026_snapshot.json` | `tests/unit/test_m7_scriptorium_and_originality.py`, `tests/integration/test_m7_style_and_gates_api.py` | No |
| REL-029 | `src/aether/writing_style/profiles.py`, `src/aether/writing_style/retrieval.py`, `src/aether/writing_style/selection.py` | `tests/unit/test_m7_scriptorium_and_originality.py`, `tests/integration/test_m7_style_and_gates_api.py` | No |
| REL-030 | `src/aether/writing_style/originality.py`, `src/aether/writing_style/review.py`, `src/aether/evidence/verification.py` | `tests/unit/test_m7_scriptorium_and_originality.py`, `tests/integration/test_m7_style_and_gates_api.py` | No |
| REL-031 | `src/aether/writing_style/profiles.py`, `src/aether/memory/evolution.py`, `src/aether/memory/revisions.py` | `tests/unit/test_m7_scriptorium_and_originality.py`, `tests/integration/test_m7_style_and_gates_api.py` | Yes |
| REL-032 | `web/app/library/page.tsx`, `web/app/manuscript/page.tsx`, `web/app/review/page.tsx`, `src/aether/api/routes/style.py` | `web/tests/e2e/m7-scriptorium.spec.ts`, `tests/integration/test_m7_style_and_gates_api.py` | Yes |

## Pipeline Stages (`STG-01..20`)

| ID | Implemented Modules | Executed Test Suites | Human Gate |
|---|---|---|---|
| STG-01 | `skills/workspace-init/SKILL.md`, `src/aether/workflow/registry.py`, `src/aether/services/projects.py` | `tests/unit/test_registry_parity.py`, `tests/integration/test_m10_release_traceability.py` | No |
| STG-02 | `skills/research-ingestion/SKILL.md`, `src/aether/experiments/ingestion.py`, `src/aether/workflow/vertical_slice.py` | `tests/unit/test_m4_recipes_and_claims.py`, `tests/integration/test_m4_experiments_and_gates.py` | No |
| STG-03 | `skills/research-planning/SKILL.md`, `src/aether/workflow/registry.py`, `src/aether/workflow/vertical_slice.py` | `tests/unit/test_registry_parity.py`, `tests/integration/test_m10_release_traceability.py` | No |
| STG-04 | `skills/search-strategy/SKILL.md`, `src/aether/academic/pipeline.py`, `src/aether/workflow/registry.py` | `tests/unit/test_m2_academic_and_ssrf.py`, `tests/integration/test_m2_discovery_acquisition.py` | No |
| STG-05 | `skills/paper-discovery/SKILL.md`, `src/aether/academic/clients.py`, `src/aether/academic/identity.py`, `src/aether/academic/pipeline.py` | `tests/unit/test_m2_academic_and_ssrf.py`, `tests/integration/test_m2_discovery_acquisition.py` | No |
| STG-06 | `skills/paper-screening/SKILL.md`, `src/aether/academic/pipeline.py`, `src/aether/writing_style/selection.py` | `tests/integration/test_m2_discovery_acquisition.py`, `tests/unit/test_m7_scriptorium_and_originality.py` | No |
| STG-07 | `skills/paper-acquisition/SKILL.md`, `src/aether/academic/download.py`, `src/aether/services/papers.py` | `tests/unit/test_m2_academic_and_ssrf.py`, `tests/integration/test_m2_discovery_acquisition.py` | No |
| STG-08 | `skills/document-parsing/SKILL.md`, `src/aether/parsing/pipeline.py`, `src/aether/parsing/structure.py`, `src/aether/parsing/docling_adapter.py` | `tests/unit/test_m1_vertical_components.py`, `tests/unit/test_m3_parsing_and_retrieval.py` | No |
| STG-09 | `skills/rag-indexing/SKILL.md`, `src/aether/retrieval/chunker.py`, `src/aether/retrieval/service.py` | `tests/unit/test_m3_parsing_and_retrieval.py`, `tests/integration/test_m3_rag_benchmark_and_api.py` | No |
| STG-10 | `skills/evidence-extraction/SKILL.md`, `src/aether/evidence/spans.py`, `src/aether/evidence/verification.py`, `src/aether/workflow/vertical_slice.py` | `tests/unit/test_m1_vertical_components.py`, `tests/integration/test_m1_vertical_slice.py` | No |
| STG-11 | `skills/literature-synthesis/SKILL.md`, `src/aether/evidence/verification.py`, `src/aether/writing_style/profiles.py` | `tests/unit/test_m4_recipes_and_claims.py`, `tests/integration/test_m4_experiments_and_gates.py` | No |
| STG-12 | `skills/experimental-analysis/SKILL.md`, `src/aether/experiments/runner.py`, `src/aether/experiments/recipes/binary_detection.py` | `tests/unit/test_m4_recipes_and_claims.py`, `tests/integration/test_m4_experiments_and_gates.py` | No |
| STG-13 | `skills/novelty-analysis/SKILL.md`, `src/aether/evidence/verification.py`, `src/aether/services/experiments.py` | `tests/unit/test_m4_recipes_and_claims.py`, `tests/integration/test_m4_experiments_and_gates.py` | Yes |
| STG-14 | `skills/paper-outlining/SKILL.md`, `src/aether/manuscript/schema.py`, `src/aether/writing_style/profiles.py` | `tests/unit/test_m5_manuscript_and_export.py`, `tests/integration/test_m10_release_traceability.py` | No |
| STG-15 | `skills/scientific-writing/SKILL.md`, `src/aether/manuscript/authoring.py`, `src/aether/manuscript/renderer.py`, `src/aether/writing_style/retrieval.py` | `tests/unit/test_m5_manuscript_and_export.py`, `tests/integration/test_m5_review_and_export_api.py` | No |
| STG-16 | `skills/figure-generation/SKILL.md`, `src/aether/manuscript/figures.py`, `src/aether/manuscript/bibtex.py` | `tests/unit/test_m5_manuscript_and_export.py`, `tests/integration/test_m5_review_and_export_api.py` | No |
| STG-17 | `skills/peer-review/SKILL.md`, `src/aether/manuscript/review.py`, `src/aether/writing_style/review.py` | `tests/unit/test_m5_manuscript_and_export.py`, `tests/unit/test_m7_scriptorium_and_originality.py` | No |
| STG-18 | `skills/citation-verification/SKILL.md`, `src/aether/evidence/verification.py`, `src/aether/writing_style/originality.py` | `tests/unit/test_m5_manuscript_and_export.py`, `tests/unit/test_m7_scriptorium_and_originality.py` | No |
| STG-19 | `skills/scientific-revision/SKILL.md`, `src/aether/memory/recall.py`, `src/aether/memory/revisions.py`, `src/aether/services/memory.py` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m6_memory_and_revisions_api.py` | Yes |
| STG-20 | `skills/paper-export/SKILL.md`, `src/aether/manuscript/export.py`, `src/aether/manuscript/latex.py`, `src/aether/services/manuscript.py` | `tests/unit/test_m5_manuscript_and_export.py`, `tests/integration/test_m5_review_and_export_api.py` | No |

## Auxiliary Skills (`AUX-01..05`)

| ID | Implemented Modules | Executed Test Suites | Human Gate |
|---|---|---|---|
| AUX-01 | `skills/research-memory-recall/SKILL.md`, `src/aether/memory/recall.py`, `src/aether/memory/graph_store.py` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m10_release_traceability.py` | No |
| AUX-02 | `skills/revision-planning/SKILL.md`, `src/aether/memory/revisions.py`, `src/aether/services/memory.py` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m6_memory_and_revisions_api.py` | No |
| AUX-03 | `skills/improvement-learning/SKILL.md`, `src/aether/memory/evolution.py`, `src/aether/services/memory.py` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m6_memory_and_revisions_api.py` | Yes |
| AUX-04 | `skills/publication-style-analysis/SKILL.md`, `src/aether/writing_style/ranking.py`, `src/aether/writing_style/selection.py`, `src/aether/writing_style/profiles.py` | `tests/unit/test_m7_scriptorium_and_originality.py`, `tests/integration/test_m7_style_and_gates_api.py` | Yes |
| AUX-05 | `skills/academic-style-review/SKILL.md`, `src/aether/writing_style/originality.py`, `src/aether/writing_style/review.py`, `src/aether/writing_style/retrieval.py` | `tests/unit/test_m7_scriptorium_and_originality.py`, `tests/integration/test_m7_style_and_gates_api.py` | No |

## UI Screens (`UI-01..09`)

| ID | Implemented Modules | Executed Test Suites | Human Gate |
|---|---|---|---|
| UI-01 | `web/app/page.tsx`, `web/components/aether-shell.tsx`, `web/components/observatory-hero-field.tsx` | `web/tests/e2e/m0-shell.spec.ts`, `web/tests/e2e/m8-visual-audit.spec.ts` | Yes |
| UI-02 | `web/app/workspace/page.tsx`, `web/components/workflow-canvas.tsx`, `web/components/aether-shell.tsx`, `src/aether/api/routes/runs.py` | `web/tests/e2e/m1-vertical-slice.spec.ts`, `web/tests/e2e/m8-visual-audit.spec.ts` | Yes |
| UI-03 | `web/app/library/page.tsx`, `web/components/pdf-preview-canvas.tsx`, `src/aether/api/routes/papers.py` | `web/tests/e2e/m2-library.spec.ts`, `web/tests/e2e/m7-scriptorium.spec.ts` | Yes |
| UI-04 | `web/app/evidence/page.tsx`, `src/aether/api/routes/retrieval.py` | `web/tests/e2e/m3-evidence.spec.ts`, `web/tests/e2e/m8-visual-audit.spec.ts` | Yes |
| UI-05 | `web/app/experiments/page.tsx`, `src/aether/api/routes/experiments.py` | `web/tests/e2e/m4-experiments.spec.ts`, `web/tests/e2e/m8-visual-audit.spec.ts` | Yes |
| UI-06 | `web/app/manuscript/page.tsx`, `src/aether/api/routes/manuscript.py`, `src/aether/api/routes/style.py` | `web/tests/e2e/m5-manuscript-review.spec.ts`, `web/tests/e2e/m7-scriptorium.spec.ts` | Yes |
| UI-07 | `web/app/review/page.tsx`, `src/aether/api/routes/manuscript.py`, `src/aether/api/routes/style.py` | `web/tests/e2e/m5-manuscript-review.spec.ts`, `web/tests/e2e/m7-scriptorium.spec.ts` | Yes |
| UI-08 | `web/app/settings/page.tsx`, `src/aether/api/routes/health.py` | `web/tests/e2e/m0-shell.spec.ts`, `web/tests/e2e/m8-visual-audit.spec.ts` | Yes |
| UI-09 | `web/app/memory/page.tsx`, `src/aether/api/routes/memory.py` | `web/tests/e2e/m6-memory.spec.ts`, `web/tests/e2e/m8-visual-audit.spec.ts` | Yes |

## Tool Families (`TOOL-*`)

| ID | Implemented Modules | Executed Test Suites | Human Gate |
|---|---|---|---|
| TOOL-DISCOVERY | `src/aether/academic/clients.py`, `src/aether/academic/identity.py`, `src/aether/academic/pipeline.py` | `tests/unit/test_m2_academic_and_ssrf.py`, `tests/integration/test_m2_discovery_acquisition.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-ACQUISITION | `src/aether/academic/download.py`, `src/aether/storage/blobs.py`, `src/aether/services/papers.py` | `tests/unit/test_m2_academic_and_ssrf.py`, `tests/integration/test_m2_discovery_acquisition.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-PARSING | `src/aether/parsing/docling_adapter.py`, `src/aether/parsing/pymupdf_adapter.py`, `src/aether/parsing/structure.py`, `src/aether/parsing/pipeline.py` | `tests/unit/test_m1_vertical_components.py`, `tests/unit/test_m3_parsing_and_retrieval.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-RAG | `src/aether/retrieval/chunker.py`, `src/aether/retrieval/dense.py`, `src/aether/retrieval/lexical.py`, `src/aether/retrieval/fusion.py`, `src/aether/retrieval/reranker.py`, `src/aether/retrieval/service.py` | `tests/unit/test_m3_parsing_and_retrieval.py`, `tests/integration/test_m3_rag_benchmark_and_api.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-EVIDENCE | `src/aether/evidence/spans.py`, `src/aether/evidence/verification.py` | `tests/unit/test_m1_vertical_components.py`, `tests/unit/test_m4_recipes_and_claims.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-EXPERIMENTS | `src/aether/experiments/ingestion.py`, `src/aether/experiments/runner.py`, `src/aether/experiments/recipes/binary_detection.py`, `src/aether/experiments/recipes/compare_groups.py` | `tests/unit/test_m4_recipes_and_claims.py`, `tests/integration/test_m4_experiments_and_gates.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-WRITING | `src/aether/manuscript/authoring.py`, `src/aether/manuscript/renderer.py`, `src/aether/manuscript/figures.py`, `src/aether/manuscript/schema.py` | `tests/unit/test_m5_manuscript_and_export.py`, `tests/integration/test_m5_review_and_export_api.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-VERIFICATION | `src/aether/manuscript/review.py`, `src/aether/evidence/verification.py` | `tests/unit/test_m4_recipes_and_claims.py`, `tests/unit/test_m5_manuscript_and_export.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-EXPORT | `src/aether/manuscript/bibtex.py`, `src/aether/manuscript/latex.py`, `src/aether/manuscript/export.py` | `tests/unit/test_m5_manuscript_and_export.py`, `tests/integration/test_m5_review_and_export_api.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-MEMORY | `src/aether/memory/recall.py`, `src/aether/memory/revisions.py`, `src/aether/memory/evolution.py`, `src/aether/memory/projection.py`, `src/aether/memory/graph_store.py` | `tests/unit/test_m6_memory_and_evolution.py`, `tests/integration/test_m6_memory_and_revisions_api.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-STYLE | `src/aether/writing_style/ranking.py`, `src/aether/writing_style/selection.py`, `src/aether/writing_style/profiles.py`, `src/aether/writing_style/retrieval.py`, `src/aether/writing_style/originality.py`, `src/aether/writing_style/review.py` | `tests/unit/test_m7_scriptorium_and_originality.py`, `tests/integration/test_m7_style_and_gates_api.py`, `tests/integration/test_m10_release_traceability.py` | No |
| TOOL-INFRA | `src/aether/config/settings.py`, `src/aether/storage/repositories.py`, `src/aether/workflow/vertical_slice.py`, `src/aether/agents/tool_registry.py`, `src/aether/services/backup.py` | `tests/unit/test_registry_parity.py`, `tests/integration/test_m9_recovery_and_startup.py`, `tests/integration/test_m10_release_traceability.py` | No |
