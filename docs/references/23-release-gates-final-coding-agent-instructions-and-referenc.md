# AETHER v4.1 reference / chapter 23

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 23. Release gates, final coding-agent instructions and references

### 23.1 Mandatory handoff checklist

- [ ] `aether doctor`, `aether init`, `aether run`, `aether status`, `aether resume`, `aether verify`, `aether export`, `aether serve`, `aether worker` documented and working for actual installed environment.
- [ ] Exactly twenty stage skills in correct directories with frontmatter, inputs, tool allowlists, outputs, procedure, acceptance gates, and failure route; tool/skill registry tests catch mismatches and missing implementations.
- [ ] Real Deep Agents reasoning integrated via LangGraph stage adapters, deterministic steps not replaced by LLM, actual Gemini tool calls validated with opt-in free account; no paid fallback.
- [ ] Metadata/full-text acquisition, ingestion, hybrid retrieval, claim registry and experiments are persistent and traceable. Original inputs never overwritten. All missing sources and weak evidence visibly reported.
- [ ] Review, numerical verification, citation validity, approval hashes and export gates enforced in Python independent of prompts. Draft export distinctly labeled. PDF/LaTeX/BibTeX/manifest bundle built where compiler available.
- [ ] API, local worker and UI work together; no browser-dependent execution. SSE reconnect/replay, cancellation, stale approval, edit conflict, worker crash and project isolation tests pass.
- [ ] 21st and React Bits development MCP setup attempted with actual client; readiness and any credentials/entitlement blocker documented. UI source provenance checked; no required paid component or live MCP in production.
- [ ] All eight screens fully functional with real server DTOs. Accessibility, reduced motion, dark/light, responsive layouts and visual acceptance tested; no mock counters, dead buttons, inaccessible decorative interactions or unnecessary motion.
- [ ] Lockfiles, security tests, test outputs, actual benchmark scores and known limitations included. No raw secrets, user research or model reasoning in logs or repository. No Docker required.
- [ ] README contains setup, configuration, launch, CLI/API/UI use, sample project, model downloads, local storage, resume, uninstall/backup, troubleshooting and current provider limitations.

Coding agent: execute milestone M0 then M1, then expand M2–M7. Before handoff execute the mandatory release-verification skill and acceptance contract in chapters 24–27. Do not generate the entire repository as disconnected stubs. At each milestone implement, run commands, inspect failures, fix them, and record the actual results. If an external key is missing, continue with local deterministic implementation and explicitly labeled test doubles; do not silently switch to a paid provider. No fake completion or benchmark. Ask only for decisions/credentials necessary for a blocked live integration; preserve sensible defaults elsewhere. Treat the visual quality and research accuracy as equally non-negotiable, but scientific correctness always overrides a flashy status animation. Deliver source files and a runnable project, not merely another plan.

### 23.2 Primary implementation references

Use official documentation as the source of truth for API signatures. Samples throughout this specification are original reference adaptations, not a claim of exact vendor source or a validated integrated build. Inspect installed versions and run tests before committing. URLs checked or supplied as reference entrypoints; re-check at implementation time because frameworks and API quotas evolve.

- LangChain Deep Agents: https://docs.langchain.com/oss/python/deepagents/overview ; skills: https://docs.langchain.com/oss/python/deepagents/skills
- LangGraph graph API, persistence and interrupts: https://docs.langchain.com/oss/python/langgraph/graph-api ; https://docs.langchain.com/oss/python/langgraph/persistence ; https://docs.langchain.com/oss/python/langgraph/interrupts
- Gemini LangChain integration: https://docs.langchain.com/oss/python/integrations/chat/google_generative_ai ; Google rate limits/pricing/terms: https://ai.google.dev/gemini-api/docs/rate-limits ; https://ai.google.dev/gemini-api/docs/pricing ; https://ai.google.dev/gemini-api/terms
- Qdrant Python client/local mode: https://github.com/qdrant/qdrant-client ; hybrid queries: https://qdrant.tech/documentation/concepts/hybrid-queries/ ; SQLite FTS5: https://sqlite.org/fts5.html
- Docling: https://docling-project.github.io/docling/ ; PyMuPDF: https://pymupdf.readthedocs.io/ ; Sentence Transformers: https://sbert.net/ ; BGE-M3: https://huggingface.co/BAAI/bge-m3
- Academic providers: https://docs.openalex.org/ ; https://api.semanticscholar.org/api-docs/ ; https://www.crossref.org/documentation/retrieve-metadata/rest-api/ ; https://info.arxiv.org/help/api/ ; https://unpaywall.org/products/api
- FastAPI streaming response: https://fastapi.tiangolo.com/advanced/custom-response/ ; Next static exports: https://nextjs.org/docs/app/guides/static-exports ; TanStack Query: https://tanstack.com/query/latest/docs/framework/react/overview
- React Flow: https://reactflow.dev/learn ; Motion: https://motion.dev/docs/react ; TipTap: https://tiptap.dev/docs/editor/getting-started/overview ; PDF.js: https://mozilla.github.io/pdf.js/ ; ECharts: https://echarts.apache.org/handbook/en/get-started/
- **21st MCP (current):** https://docs.21st.dev/mcp ; https://github.com/21st-dev/magic-mcp/blob/main/llms-install.md
- **React Bits free registry + MCP:** https://github.com/DavidHDev/react-bits ; https://reactbits.dev/ ; https://ui.shadcn.com/docs/mcp
- Playwright: https://playwright.dev/docs/intro ; WCAG 2.2: https://www.w3.org/TR/WCAG22/
