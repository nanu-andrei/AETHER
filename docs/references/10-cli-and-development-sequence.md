# AETHER v4.1 reference / chapter 10

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 10. CLI and development sequence

```powershell
python main.py init wifi-csi-research
python main.py run wifi-csi-research
python main.py status wifi-csi-research
python main.py resume wifi-csi-research
python main.py approve wifi-csi-research --approval-id <ID>
python main.py verify wifi-csi-research
python main.py export wifi-csi-research
```

Rich CLI shows stage, progress, acquired/failed papers, indexing progress, evidence counts, API wait/quota status, review issues and checkpoint state. Provide `--dry-run` where sensible. Approval must record the user decision and exact artifact hashes.

Implement and test in this order:

1. **Foundation:** project/config, typed schemas, database, artifact registry, shared Gemini manager, skill/tool registry, minimal LangGraph workflow with checkpoints. Verify tool calling and structured output with a small smoke test.
2. **Acquisition:** exact paper resolution, academic adapters, screening, authorized download, provenance. Test with fixtures and a few known papers.
3. **Parsing:** section/page extraction, fallback, quality checks, chunking. Test tables, scanned pages, broken PDFs and source mappings.
4. **RAG:** local persistent dense/sparse indexing, rank fusion, reranking, evidence bundle and retrieval benchmark.
5. **Research intelligence:** evidence registry, literature comparisons, original-data analysis and human-approved contribution report.
6. **Writing:** outline, section generation, shared terminology, figures/tables, BibTeX and LaTeX assembly.
7. **Verification:** reviewers, claim/citation/numerical checks, bounded revision, final approval and export gates.
8. **Hardening:** full CLI, crash recovery, security tests, dependency locking, end-to-end benchmark and documentation.
9. **Command center:** implement the complete UI in section 21 on real API data. Build the initial run screen alongside the vertical slice, not after all backend work.

Build a thin end-to-end vertical slice early using one supplied PDF and one small CSV; expand the stages incrementally. Mock external APIs in CI; opt-in live integration tests only. Do not build 20 unconstrained agents before verifying retrieval and persistence.
