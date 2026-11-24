# AETHER Requirements Traceability Matrix

Canonical mapping from all 78 mandatory requirement IDs (`REL-001..032`, `STG-01..20`, `AUX-01..05`, `UI-01..09`, `TOOL-*`) to Milestones `M0..M10` (from `TASKS.md`), target implementation modules, and test suites.

## 1. Release Gates (`REL-001..032`)

| ID | Milestone | Target Implementation Modules | Planned Test Suites & Profiles | Human Gate |
|---|---|---|---|---|
| REL-001 | M0 / M9 | `Launch-AETHER.cmd`, `scripts/setup.ps1`, `scripts/start.ps1`, `src/aether/cli.py` | `tests/integration/test_startup_clean_install.py` (`windows-clean`) | No |
| REL-002 | M0 / M9 | `pyproject.toml`, `requirements.lock`, `web/package.json`, `web/package-lock.json` | `tests/unit/test_dependency_manifest.py`, `pip check`, `npm ci` | No |
| REL-003 | M1..M7 | `skills/`, `src/aether/workflow/registry.py`, `src/aether/agents/tool_registry.py` | `tests/integration/test_registry_parity.py`, `test_workflow_transitions.py` | No |
| REL-004 | M0 / M1 | `src/aether/llm/provider.py`, `src/aether/llm/quota.py`, `src/aether/agents/factory.py` | `tests/unit/test_llm_quota.py`, `test_llm_schema.py`, `tests/live/test_gemini_smoke.py` (`live-free`) | No |
| REL-005 | M2 | `src/aether/academic/{matching,downloader}.py`, `src/aether/storage/blobs.py` | `tests/integration/test_discovery_acquisition.py`, `tests/security/test_downloader_ssrf.py`, `tests/live/test_academic_live.py` | No |
| REL-006 | M1 / M3 | `src/aether/parsing/{docling_parser,pymupdf_fallback,quality}.py` | `tests/integration/test_parsing_provenance.py` | No |
| REL-007 | M1 / M3 | `src/aether/retrieval/{embeddings,fts,qdrant_store,fusion,rerank}.py` | `tests/retrieval/test_gold_benchmark.py`, `test_retrieval_isolation.py` | No |
| REL-008 | M4 | `src/aether/experiments/{recipes,runner}.py`, `src/aether/evidence/novelty.py` | `tests/integration/test_experiments_repro.py` | No |
| REL-009 | M4 / M5 | `src/aether/evidence/{claims,verification}.py`, `src/aether/manuscript/review.py` | `tests/integration/test_claim_verification.py` | No |
| REL-010 | M1 / M5 | `src/aether/manuscript/export.py`, `src/aether/workflow/approvals.py`, `src/aether/api/routes/exports.py` | `tests/integration/test_export_gates.py`, `tests/security/test_export_bypass.py` | No |
| REL-011 | M5 | `src/aether/manuscript/{latex,bibtex,compiler}.py`, `templates/ieee/` | `tests/integration/test_pdf_export.py` | Yes (artifact inspect) |
| REL-012 | M1 / M9 | `src/aether/worker/{runner,locks}.py`, `src/aether/workflow/executor.py`, `src/aether/storage/events.py` | `tests/integration/test_fault_recovery.py` | No |
| REL-013 | M0 / M9 | `src/aether/api/auth.py`, `src/aether/agents/guard.py`, `src/aether/academic/downloader.py`, `src/aether/storage/paths.py` | `tests/security/test_security_boundaries.py`, `test_secret_redaction.py` | No |
| REL-014 | M8 | `web/app/`, `src/aether/api/app.py` | `web/tests/e2e/test_all_routes_production.spec.ts` (`production-ui`) | No |
| REL-015 | M8 | `web/styles/tokens.css`, `web/components/`, `web/app/` | `web/tests/e2e/test_visual_quality.spec.ts` (`production-ui`) | Yes (visual rubric) |
| REL-016 | M8 | `web/styles/tokens.css`, `web/components/effects/` | `web/tests/e2e/test_accessibility_a11y.spec.ts` (`production-ui`) | Yes (keyboard/contrast) |
| REL-017 | M9 / M10 | `scripts/verify-release.ps1`, `src/aether/release/benchmarks.py` | `tests/e2e/test_performance_budgets.py` | No |
| REL-018 | M8 | `web/docs/component-sources.json`, `web/components/effects/`, `scripts/configure-mcp.py` | `web/tests/e2e/test_offline_shell.spec.ts`, `tests/unit/test_component_manifest.py` | No |
| REL-019 | M9 / M10 | `README.md`, `docs/USER_GUIDE.md`, `scripts/backup.ps1`, `src/aether/services/backup.py` | `tests/integration/test_backup_restore.py` | Yes (walkthrough) |
| REL-020 | M10 | `src/aether/release/evaluator.py`, `scripts/verify-release.ps1` | `tests/unit/test_release_evaluator.py`, full `verify-release.ps1` | Yes (final sign-off) |
| REL-021 | M6 | `src/aether/memory/{graph_store,graph_schema,queries}.py` | `tests/integration/test_ladybug_persistence.py` (`windows-clean`) | No |
| REL-022 | M6 | `src/aether/memory/{lineage,revision_plan}.py`, `src/aether/workflow/revision_graph.py` | `tests/integration/test_revision_lineage.py` | No |
| REL-023 | M6 | `src/aether/memory/recall.py`, `skills/research-memory-recall/SKILL.md` | `tests/retrieval/test_memory_recall_golden.py` | No |
| REL-024 | M6 / M9 | `src/aether/memory/{projection,diagnostics}.py` | `tests/integration/test_graph_rebuild.py` | No |
| REL-025 | M6 | `src/aether/memory/{lessons,evaluation,policy_registry}.py` | `tests/integration/test_policy_learning.py`, `tests/security/test_policy_guardrails.py` | Yes (policy approval) |
| REL-026 | M6 / M8 | `web/app/memory/page.tsx`, `web/features/memory/`, `src/aether/api/routes/memory.py` | `web/tests/e2e/test_mnemosyne_ui.spec.ts` (`production-ui`) | Yes (UI inspection) |
| REL-027 | M6 | `src/aether/services/revisions.py`, `src/aether/workflow/revision_graph.py` | `tests/e2e/test_restart_revision_e2e.py` | No |
| REL-028 | M7 | `src/aether/writing_style/{ranking,selection}.py`, `config/style_sources.yaml` | `tests/integration/test_venue_ranking.py`, `tests/live/test_venue_rank_live.py` (`live-free`) | No |
| REL-029 | M7 | `src/aether/writing_style/{profiles,retrieval,validation}.py` | `tests/integration/test_style_corpus_rag.py`, `tests/live/test_style_exemplar_live.py` (`live-free`) | No |
| REL-030 | M7 | `src/aether/writing_style/{similarity,validation}.py`, `src/aether/evidence/verification.py` | `tests/integration/test_originality_fidelity.py` | No |
| REL-031 | M7 | `src/aether/writing_style/profiles.py`, `src/aether/memory/evaluation.py`, `src/aether/workflow/revision_graph.py` | `tests/integration/test_style_revision_learning.py` | Yes (profile/lesson approval) |
| REL-032 | M7 / M8 | `web/features/{papers,evidence,editor,review,memory}/` | `web/tests/e2e/test_scriptorium_ui.spec.ts` (`production-ui`) | Yes (UI inspection) |

## 2. Pipeline Stages (`STG-01..20`)

| ID | Stage Slug | Milestone | Skill Path | Handler Module | Planned Test Suite |
|---|---|---|---|---|---|
| STG-01 | `workspace-init` | M0 / M1 | `skills/workspace-init/SKILL.md` | `src/aether/workflow/stages/workspace_init.py` | `tests/integration/stages/test_stg01_workspace_init.py` |
| STG-02 | `research-ingestion` | M1 / M4 | `skills/research-ingestion/SKILL.md` | `src/aether/workflow/stages/research_ingestion.py` | `tests/integration/stages/test_stg02_research_ingestion.py` |
| STG-03 | `research-planning` | M1 / M4 | `skills/research-planning/SKILL.md` | `src/aether/workflow/stages/research_planning.py` | `tests/integration/stages/test_stg03_research_planning.py` |
| STG-04 | `search-strategy` | M2 / M7 | `skills/search-strategy/SKILL.md` | `src/aether/workflow/stages/search_strategy.py` | `tests/integration/stages/test_stg04_search_strategy.py` |
| STG-05 | `paper-discovery` | M2 / M7 | `skills/paper-discovery/SKILL.md` | `src/aether/workflow/stages/paper_discovery.py` | `tests/integration/stages/test_stg05_paper_discovery.py` |
| STG-06 | `paper-screening` | M2 / M7 | `skills/paper-screening/SKILL.md` | `src/aether/workflow/stages/paper_screening.py` | `tests/integration/stages/test_stg06_paper_screening.py` |
| STG-07 | `paper-acquisition` | M2 / M7 | `skills/paper-acquisition/SKILL.md` | `src/aether/workflow/stages/paper_acquisition.py` | `tests/integration/stages/test_stg07_paper_acquisition.py` |
| STG-08 | `document-parsing` | M1 / M3 | `skills/document-parsing/SKILL.md` | `src/aether/workflow/stages/document_parsing.py` | `tests/integration/stages/test_stg08_document_parsing.py` |
| STG-09 | `rag-indexing` | M1 / M3 | `skills/rag-indexing/SKILL.md` | `src/aether/workflow/stages/rag_indexing.py` | `tests/integration/stages/test_stg09_rag_indexing.py` |
| STG-10 | `evidence-extraction` | M1 / M3 | `skills/evidence-extraction/SKILL.md` | `src/aether/workflow/stages/evidence_extraction.py` | `tests/integration/stages/test_stg10_evidence_extraction.py` |
| STG-11 | `literature-synthesis` | M4 / M7 | `skills/literature-synthesis/SKILL.md` | `src/aether/workflow/stages/literature_synthesis.py` | `tests/integration/stages/test_stg11_literature_synthesis.py` |
| STG-12 | `experimental-analysis` | M1 / M4 | `skills/experimental-analysis/SKILL.md` | `src/aether/workflow/stages/experimental_analysis.py` | `tests/integration/stages/test_stg12_experimental_analysis.py` |
| STG-13 | `novelty-analysis` | M4 | `skills/novelty-analysis/SKILL.md` | `src/aether/workflow/stages/novelty_analysis.py` | `tests/integration/stages/test_stg13_novelty_analysis.py` |
| STG-14 | `paper-outlining` | M5 / M7 | `skills/paper-outlining/SKILL.md` | `src/aether/workflow/stages/paper_outlining.py` | `tests/integration/stages/test_stg14_paper_outlining.py` |
| STG-15 | `scientific-writing` | M1 / M5 / M7 | `skills/scientific-writing/SKILL.md` | `src/aether/workflow/stages/scientific_writing.py` | `tests/integration/stages/test_stg15_scientific_writing.py` |
| STG-16 | `figure-generation` | M5 | `skills/figure-generation/SKILL.md` | `src/aether/workflow/stages/figure_generation.py` | `tests/integration/stages/test_stg16_figure_generation.py` |
| STG-17 | `peer-review` | M5 / M7 | `skills/peer-review/SKILL.md` | `src/aether/workflow/stages/peer_review.py` | `tests/integration/stages/test_stg17_peer_review.py` |
| STG-18 | `citation-verification` | M1 / M5 / M7 | `skills/citation-verification/SKILL.md` | `src/aether/workflow/stages/citation_verification.py` | `tests/integration/stages/test_stg18_citation_verification.py` |
| STG-19 | `scientific-revision` | M5 / M6 / M7 | `skills/scientific-revision/SKILL.md` | `src/aether/workflow/stages/scientific_revision.py` | `tests/integration/stages/test_stg19_scientific_revision.py` |
| STG-20 | `paper-export` | M1 / M5 / M7 | `skills/paper-export/SKILL.md` | `src/aether/workflow/stages/paper_export.py` | `tests/integration/stages/test_stg20_paper_export.py` |

## 3. Auxiliary Runtime Skills (`AUX-01..05`)

| ID | Skill Slug | Milestone | Skill Path | Mandatory Integration Points (Ch. 32 / Ch. 38) | Planned Modules & Tests |
|---|---|---|---|---|---|
| AUX-01 | `research-memory-recall` | M6 | `skills/research-memory-recall/SKILL.md` | Pre-run init, `STG-03`, `06`, `10`, `11`, `13`, `14`, `15`, `17`, `18`, `19`, revision start | `src/aether/memory/{recall,queries}.py`; `tests/integration/skills/test_aux01_memory_recall.py` |
| AUX-02 | `revision-planning` | M6 | `skills/revision-planning/SKILL.md` | Revision subgraph entry before `STG-19` or targeted stage reruns | `src/aether/memory/{revision_plan,lineage}.py`; `tests/integration/skills/test_aux02_revision_planning.py` |
| AUX-03 | `improvement-learning` | M6 | `skills/improvement-learning/SKILL.md` | Post-`STG-20` / post-revision retrospective & explicit policy evaluation | `src/aether/memory/{lessons,evaluation,policy_registry}.py`; `tests/integration/skills/test_aux03_improvement_learning.py` |
| AUX-04 | `publication-style-analysis` | M7 | `skills/publication-style-analysis/SKILL.md` | `STG-04..09` exemplar pipeline, `STG-11` independent style subgraph, pre-`STG-14` profile gate | `src/aether/writing_style/{ranking,selection,profiles}.py`; `tests/integration/skills/test_aux04_publication_style_analysis.py` |
| AUX-05 | `academic-style-review` | M7 | `skills/academic-style-review/SKILL.md` | `STG-17` independent style reviewer, `STG-18` originality gate, `STG-19` style revision, pre-`STG-20` hash check | `src/aether/writing_style/{validation,similarity}.py`; `tests/integration/skills/test_aux05_academic_style_review.py` |

## 4. UI Screens (`UI-01..09`)

| ID | Screen | Static Route | Milestone | Planned Frontend Modules | Planned Tests |
|---|---|---|---|---|---|
| UI-01 | Project Launchpad | `/` | M0 / M1 / M8 | `web/app/page.tsx`, `web/features/project/` | `web/tests/unit/launchpad.test.tsx`, `web/tests/e2e/test_ui01_launchpad.spec.ts` |
| UI-02 | Mission Control | `/workspace/` | M1 / M8 | `web/app/workspace/page.tsx`, `web/features/workflow/` | `web/tests/unit/workspace.test.tsx`, `web/tests/e2e/test_ui02_mission_control.spec.ts` |
| UI-03 | Literature Vault | `/library/` | M2 / M7 / M8 | `web/app/library/page.tsx`, `web/features/papers/` | `web/tests/unit/library.test.tsx`, `web/tests/e2e/test_ui03_library.spec.ts` |
| UI-04 | Evidence Atlas | `/evidence/` | M3 / M7 / M8 | `web/app/evidence/page.tsx`, `web/features/evidence/` | `web/tests/unit/evidence.test.tsx`, `web/tests/e2e/test_ui04_evidence.spec.ts` |
| UI-05 | Experiment Laboratory | `/experiments/` | M4 / M8 | `web/app/experiments/page.tsx`, `web/features/experiments/` | `web/tests/unit/experiments.test.tsx`, `web/tests/e2e/test_ui05_experiments.spec.ts` |
| UI-06 | Manuscript Studio | `/manuscript/` | M5 / M6 / M7 / M8 | `web/app/manuscript/page.tsx`, `web/features/editor/` | `web/tests/unit/manuscript.test.tsx`, `web/tests/e2e/test_ui06_manuscript.spec.ts` |
| UI-07 | Review Tribunal | `/review/` | M5 / M7 / M8 | `web/app/review/page.tsx`, `web/features/review/` | `web/tests/unit/review.test.tsx`, `web/tests/e2e/test_ui07_review.spec.ts` |
| UI-08 | System Control | `/settings/` | M0 / M8 | `web/app/settings/page.tsx`, `web/features/settings/` | `web/tests/unit/settings.test.tsx`, `web/tests/e2e/test_ui08_settings.spec.ts` |
| UI-09 | Mnemosyne | `/memory/` | M6 / M7 / M8 | `web/app/memory/page.tsx`, `web/features/memory/` | `web/tests/unit/memory.test.tsx`, `web/tests/e2e/test_mnemosyne_ui.spec.ts` |

## 5. Tool Families (`TOOL-*`)

| Family ID | Milestone | Exact Tool Names (Ch. 05, 06, 16, 29, 32, 38) | Primary Module Ownership | Planned Tests |
|---|---|---|---|---|
| `TOOL-DISCOVERY` | M2 | `generate_search_queries`, `read_search_log`, `search_openalex`, `search_semantic_scholar`, `search_arxiv`, `search_crossref`, `resolve_doi`, `find_paper_by_title`, `get_paper_references`, `get_citing_papers`, `get_paper_metadata`, `deduplicate_papers`, `check_retraction_status`, `save_screening_decision`, `search_papers`, `resolve_paper` | `src/aether/academic/` | `tests/integration/tools/test_tool_discovery.py` |
| `TOOL-ACQUISITION` | M2 | `find_open_access_pdf`, `download_pdf`, `download_html`, `extract_pdf_links`, `browser_search`, `validate_pdf`, `calculate_file_hash`, `register_document`, `acquire_paper` | `src/aether/academic/`, `src/aether/storage/` | `tests/integration/tools/test_tool_acquisition.py`, `tests/security/test_downloader_ssrf.py` |
| `TOOL-PARSING` | M1 / M3 | `parse_pdf`, `extract_sections`, `extract_tables`, `extract_figures`, `extract_equations`, `extract_references`, `ocr_page`, `validate_extraction`, `parse_document` | `src/aether/parsing/` | `tests/integration/tools/test_tool_parsing.py` |
| `TOOL-RAG` | M1 / M3 | `chunk_document`, `generate_embeddings`, `generate_sparse_vectors`, `index_document`, `validate_index`, `hybrid_search`, `rerank_results`, `retrieve_context`, `semantic_search`, `keyword_search`, `search_paper` | `src/aether/parsing/`, `src/aether/retrieval/` | `tests/integration/tools/test_tool_rag.py`, `tests/retrieval/test_gold_benchmark.py` |
| `TOOL-EVIDENCE` | M1 / M3 / M4 | `get_source_page`, `find_supporting_evidence`, `find_conflicting_evidence`, `register_claim`, `read_evidence`, `save_literature_report`, `search_original_work` | `src/aether/evidence/` | `tests/integration/tools/test_tool_evidence.py` |
| `TOOL-EXPERIMENTS` | M1 / M4 | `scan_research_directory`, `read_source_code`, `read_dataset`, `read_experiment_logs`, `read_research_inventory`, `calculate_statistics`, `calculate_metrics`, `detect_outliers`, `compare_experiments`, `run_approved_analysis`, `read_experiment_results` | `src/aether/experiments/` | `tests/integration/tools/test_tool_experiments.py`, `tests/security/test_no_arbitrary_exec.py` |
| `TOOL-WRITING` | M1 / M5 | `read_guidelines`, `save_outline`, `write_section`, `read_section`, `update_section`, `register_citation`, `generate_plot`, `generate_table` | `src/aether/manuscript/` | `tests/integration/tools/test_tool_writing.py` |
| `TOOL-VERIFICATION` | M1 / M5 | `check_section_consistency`, `record_review_issue`, `verify_claim`, `verify_reference`, `verify_numerical_result`, `check_unsupported_claims` | `src/aether/manuscript/`, `src/aether/evidence/` | `tests/integration/tools/test_tool_verification.py` |
| `TOOL-EXPORT` | M1 / M5 | `generate_bibtex`, `generate_latex`, `compile_pdf` | `src/aether/manuscript/` | `tests/integration/tools/test_tool_export.py` |
| `TOOL-MEMORY` | M6 | `get_memory_context`, `search_research_memory`, `find_prior_revisions`, `traverse_claim_lineage`, `get_applicable_lessons`, `find_recurring_issues`, `get_revision_diff`, `trace_revision_impact`, `propose_revision_plan`, `propose_lesson`, `propose_policy_candidate`, `compare_policy_evaluation`, `request_memory_review` | `src/aether/memory/` | `tests/integration/tools/test_tool_memory.py` |
| `TOOL-STYLE` | M7 | `search_ranked_exemplars`, `verify_venue_rank`, `verify_publication_track`, `get_exemplar_metrics`, `record_move_observation`, `propose_style_profile`, `get_writing_profile`, `get_section_style_patterns`, `check_originality`, `record_style_review` | `src/aether/writing_style/` | `tests/integration/tools/test_tool_style.py` |
| `TOOL-INFRA` | M0 / M1 | `init_workspace`, `validate_config`, `save_research_plan`, `register_artifact`, `save_checkpoint`, `load_checkpoint`, `get_pipeline_status`, `validate_output`, `record_error`, `request_human_review` | `src/aether/config/`, `src/aether/storage/`, `src/aether/workflow/`, `src/aether/agents/` | `tests/integration/tools/test_tool_infra.py`, `tests/security/test_tool_scope.py` |
