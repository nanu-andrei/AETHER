# AETHER v4.1 reference / chapter 01

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 1. Scope and non-negotiable requirements

- Python 3.12, Windows-compatible, executable from a virtual environment and CLI.
- Use Gemini through a user-provided free-tier API key; model ID is configurable. No paid API dependency or automatic paid fallback. Respect provider quotas and terms.
- Use LangChain Deep Agents for bounded reasoning and tool use; LangGraph owns mandatory stage order, checkpoints, conditional transitions, and approval gates.
- No Docker, PostgreSQL, hosted vector database, paid search provider, hosted tracing service, or distributed microservices. Build a first-class local web UI using Next.js/React/TypeScript/Tailwind, served as a static build by FastAPI; retain the CLI. Use one durable local worker, separate from the HTTP/UI lifecycle. No arbitrary agent execution. See sections 12–23 for detailed architecture and sections 24–27 for mandatory release acceptance.
- Local persistent storage: SQLite as canonical metadata, evidence, event and run store; Qdrant embedded local mode for hybrid retrieval; LadybugDB embedded graph for revision memory and provenance; optional generated Obsidian vault; filesystem for immutable sources and versioned artifacts. Use a separate ranked-exemplar writing-profile index.
- Support explicitly selected papers (title, DOI, URL, or local PDF), optional related-paper discovery, and local original research (code, reports, CSV, logs, images, and existing manuscript drafts).
- Never invent a publication, citation, experimental result, missing parameter, or claim of novelty. Clearly distinguish external findings from original work and report contrary evidence and limitations.
- No autonomous submission. Require human approval of original contributions, sensitive external data transmission where applicable, and final publication-ready export.
- Every run must be auditable, resumable, bounded, and isolated from other projects. Use structured outputs and deterministic operations wherever possible.
