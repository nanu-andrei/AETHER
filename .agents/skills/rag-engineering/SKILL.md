---
name: rag-engineering
description: Implement scientific acquisition, parsing, hybrid RAG, reranking and exact source provenance.
---

# Rag Engineering

Read root `AGENTS.md` first and current ledgers. Use `docs/AGY_ADAPTER.md` for client setup.

## Load these references on demand
- `docs/references/06-tool-registry-and-contracts.md`
- `docs/references/07-hybrid-evidence-grounded-rag.md`
- `docs/references/13-persistence-state-and-artifact-model.md`
- `docs/references/17-academic-discovery-acquisition-and-parsing-implementation.md`
- `docs/references/18-production-style-hybrid-rag-and-evidence-retrieval.md`
- `docs/references/22-testing-evaluation-observability-and-performance.md`
- `docs/references/36-aether-scriptorium-learn-from-published-b-a-a-papers-manda.md`
- `docs/references/37-rhetorical-profiling-style-rag-and-graph-assisted-writing.md`

## Procedure
Resolve exact selected papers, enforce rights and URL safety. Preserve source hashes and page spans; validate parsing quality. Build hierarchical chunks, pinned local embeddings and sparse retrieval with deterministic RRF, rerank and contextual expansion. Keep style/factual roles isolated and project-filtered. Refuse weak evidence, retrieve counterevidence and record query traces. Evaluate labeled retrieval questions independently of generation; measure Recall@10 and precision, debug missing gold chunks via parser/index/filter/score analysis. Test rebuild, CPU fallback and low-memory behavior.

## Outputs and acceptance
Reproducible index, source-located evidence, measured benchmark and negative isolation tests.

Record actual commands, exit codes, artifact paths and failures in `VERIFICATION.md`; update state and handoff. If unavailable, mark BLOCKED or NOT_RUN; never fabricate a result or weaken guardrails.
