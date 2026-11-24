# AETHER v4.1 reference / chapter 02

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 2. Technology and setup

| Layer | Implementation |
|---|---|
| LLM | `langchain-google-genai`, configurable Gemini model, shared rate limiting |
| Agents | `deepagents`, `langchain`, `langgraph` |
| Checkpoints | `langgraph-checkpoint-sqlite` |
| Data and config | SQLite (`sqlite3`), Pydantic, PyYAML, python-dotenv |
| Academic search | OpenAlex, Semantic Scholar, arXiv, Crossref; optional Unpaywall for OA discovery |
| Acquisition | HTTPX, BeautifulSoup; optional Playwright fallback for public pages |
| Parsing | Docling; PyMuPDF fallback and page-level verification; OCR only when necessary |
| Retrieval | Qdrant local mode, Sentence Transformers, BGE-M3 dense vectors, BM25 or compatible sparse vectors, reciprocal rank fusion, local cross-encoder reranker |
| Analysis | NumPy, Pandas, SciPy, scikit-learn, Matplotlib |
| Export | Markdown, verified BibTeX, LaTeX; optional local MiKTeX/TeX Live for PDF |
| CLI and reliability | Typer, Rich, Tenacity, SQLite cache |
| Local API | FastAPI, Uvicorn, SSE, generated OpenAPI types |
| Frontend | Next.js App Router static export, TypeScript, Tailwind, shadcn/ui, Radix, Motion, React Flow, TanStack Query, Zustand, PDF.js, Monaco, ECharts |
| Development UI MCP | 21st.dev unified MCP + React Bits free registry via shadcn MCP (section 21.4); no runtime dependency |
| Frontend testing | Vitest, Testing Library, Playwright, axe-core |
| Testing | Pytest, pytest-asyncio, respx |

Bootstrap PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install deepagents langchain langgraph langchain-google-genai langgraph-checkpoint-sqlite
python -m pip install httpx pydantic pydantic-settings python-dotenv pyyaml tenacity rich typer diskcache
python -m pip install docling pymupdf beautifulsoup4 lxml qdrant-client sentence-transformers rank-bm25
python -m pip install numpy pandas scipy scikit-learn matplotlib arxiv bibtexparser
python -m pip install pytest pytest-asyncio respx
# Optional browser fallback:
python -m pip install playwright
python -m playwright install chromium
```

Verify package compatibility and actual Deep Agents/Gemini interfaces before locking versions in `pyproject.toml` and a lockfile. Configure GPU/CPU inference; do not assume CUDA is installed. On a 6 GB VRAM / 16 GB RAM development machine, load parsing, embedding and reranking models sequentially, use small batches, and fall back to CPU. Cache model files. Test Qdrant local capabilities; if a required hybrid operation is unsupported, perform sparse retrieval/RRF in Python instead of requiring a server. Local Qdrant must have a single process owning its storage; serialize writes.
