# AETHER v4.1 reference / chapter 03

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 3. Architecture and repository

```text
CLI / Next.js → FastAPI → durable worker → LangGraph state machine → stage runner → scoped Deep Agent (when needed)
                                   ↓                ↓
                            validators        SKILL.md + allowed tools
                                   ↓                ↓
                          SQLite / Qdrant / project filesystem
                                   ↓
                          review → revise → verify → approve → export
```

LangGraph is the authority on transitions. A supervisor may propose searches, retrieval retries or revision tasks, but cannot skip gates, mutate verified results directly, or decide to publish. Deterministic stages use ordinary Python nodes with the same skill contract; do not add unnecessary LLM calls. Agents exchange artifact IDs and validated schemas rather than long chat histories.

```text
research-deep-agent/
├── main.py                  # Typer entry point
├── api/                     # FastAPI control/read API, durable SSE
├── worker/                  # single execution process, leases, recovery
├── web/                     # Next.js static UI, no Node server in production
├── scripts/                 # PowerShell setup/build/start/test scripts
├── pyproject.toml
├── .env.example             # GEMINI_API_KEY= ; optional academic API credentials
├── .gitignore
├── README.md
├── config/                  # models, retrieval, execution, agent permissions
├── core/                    # LLM manager, agent factory, skill/tool registry,
│                            # rate limiter, artifact manager, exceptions, logging
├── pipeline/                # graph, state, routing, validators, stages/
├── agents/                  # planner, discovery, screening, synthesis, analyst,
│                            # novelty, outlining, writer, reviewers, verifier
├── skills/                  # 20 directories defined in section 5
├── tools/                   # discovery, acquisition, parsing, retrieval,
│                            # analysis, writing, verification, export, persistence
├── rag/                     # ingestion, chunking, embeddings, indexing, search
├── database/                # SQLite migrations and repositories
├── schemas/                 # Pydantic models for all cross-stage artifacts
├── templates/               # IEEE, ACM, generic LaTeX templates
├── tests/                   # unit, integration, retrieval, security, end-to-end
└── projects/<project_id>/
    ├── project.yaml
    ├── original_work/       # read-only inputs
    ├── sources/             # immutable PDFs/HTML and source manifest
    ├── parsed/              # extracted text, layout, tables, page mappings
    ├── vector_store/
    ├── database/            # research.sqlite, checkpoints.sqlite
    ├── evidence/           # versioned evidence and claim records
    ├── experiments/        # analysis scripts, results, data hashes
    ├── reports/            # screening, synthesis, contribution analysis
    ├── drafts/             # section drafts and manuscript consistency record
    ├── reviews/
    ├── figures/
    ├── logs/
    └── output/
```
