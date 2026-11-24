# AETHER v4.1 reference / chapter 17

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 17. Academic discovery, acquisition and parsing implementation

### 17.1 Provider adapter contract

Define `AcademicProvider` protocol with `search(SearchTask) -> ProviderPage`, `lookup(Identifier) -> PaperCandidate | None`, `references(provider_id, cursor) -> ProviderPage`, `citing(...)` and `capabilities()`. Unsupported operations return `not_supported`, not an empty successful result. Use HTTPX clients with provider-specific base URLs, timeout, pagination, cache, documented auth and quota policy. Do not scrape search-engine result pages by default. Public search queries should contain general research keywords, not confidential original data. Provider errors must be sanitized; OpenAlex API key may appear in query string, so never log full request URLs or exception representations.

| Provider | Base endpoint / usage | Rules |
|---|---|---|
| OpenAlex | `https://api.openalex.org/works`, work ID or DOI lookup | Free allowance if available, API key/configurable, cursor pagination, `best_oa_location` and `locations`; respect current docs |
| Semantic Scholar | `https://api.semanticscholar.org/graph/v1/paper/search`, `/paper/{id}` | Requested fields only; optional API key if obtained; obey per-key quota and 429; references/citations paginate |
| Crossref | `https://api.crossref.org/works/{doi}`, `/works?query.bibliographic=...` | Metadata identity, authors, venue, dates, updates; supply contact as appropriate, follow published limits |
| arXiv | `https://export.arxiv.org/api/query` | Atom feed, query escaping and provider pacing, versions/IDs, known preprints; never treat a preprint as the peer-reviewed version |
| Unpaywall (optional) | `https://api.unpaywall.org/v2/{doi}` | Documented email parameter; OA locations and version, not a paywall bypass |

Normalize DOI with `urllib.parse.unquote`, strip DOI resolver prefix, lowercase canonical DOI after syntactic validation, preserve original display DOI. For lookup URL, only resolve registered identifier or approved HTTP(S) source; do not assume any URL contains a paper. Abstracts and provider metadata are not verified full-text content. For DOI-less title matching use Unicode normalization/casefold, token similarity, author surname overlap and year window, then compare alternate candidates. Example initial thresholds: title similarity >= 0.94 plus year/author match where given; ambiguity if candidate scores near each other. Calibrate on fixture set; never trust score alone. Store candidate evidence and reasons for human chooser. DOI mismatch is hard blocker unless version relationship verified. Retraction check must distinguish `retracted`, `corrected`, `no_known_retraction`, `unknown`; provider outages yield unknown.

```python
# src/aether/academic/openalex.py — API adapter example; injected client + rate guard
import httpx

class OpenAlex:
    def __init__(self, client: httpx.Client, key: str | None, limiter):
        self.client, self.key, self.limiter = client, key, limiter

    def search(self, query: str, max_results: int = 50):
        cursor = '*'
        seen = set()
        remaining = min(max_results, 200)
        while remaining > 0 and cursor and cursor not in seen:
            seen.add(cursor)
            params = {'search': query, 'per_page': min(remaining, 50), 'cursor': cursor}
            if self.key:
                params['api_key'] = self.key
            self.limiter.acquire('openalex')  # app-owned quota/cache/retry policy
            response = self.client.get('https://api.openalex.org/works', params=params)
            response.raise_for_status()
            body = response.json()
            records = body.get('results', [])
            for item in records[:remaining]:
                yield item  # normalize to PaperCandidate in provider repository layer
            remaining -= len(records)
            if not records:
                break
            cursor = body.get('meta', {}).get('next_cursor')
```

Use bounded pages even if duplicates/no results. Handle non-JSON and unexpected schema via explicit adapter error. Implement `ProviderPage` with `raw_response_hash`, `next_cursor`, `retrieved_at`, `provider`, `query_id`; persist minimal allowed metadata and normalized candidates, respect provider terms/caching. Rank only after deduplication and use metadata filters before LLM. For a selected DOI, fetch authoritative metadata and compare full-text candidate version. Do not rely on URLs invented by an LLM. Keep source candidates in DB (`location_id`, `paper_id`, resolved URL, declared license, version, origin provider, access status, checked timestamp).

### 17.2 Secure download broker

All downloads flow through one broker, not agent-supplied arbitrary HTTP client. Permit HTTPS (HTTP only explicit controlled exception), no credentials in URLs, no `file:`, `data:`, `ftp:`, local/internal network, unexpected ports or user-controlled proxy. Resolve DNS and reject any non-global IP, including IPv4-mapped IPv6, local/metadata service addresses. Repeat policy for **every redirect**, max 5; prevent DNS rebinding via pinned/validated connection addresses with correct TLS host/SNI or a vetted egress transport; a simple preflight DNS check is not sufficient. Disable environment proxy trust unless explicitly configured safely. Restrict supported destinations to validated provider/repository candidate locations and approved user inputs. Never expose arbitrary fetch to UI without validation. In production, verify actual connected peer using vetted transport or use a tightly controlled public-destination allowlist; if unable to enforce, disable unknown hosts. Browser fallback off by default; Playwright requires an isolated no-credential context and network request interception/egress constraints, not an unrestricted browser. Do not download if access requires bypassing paywall, account/session, CAPTCHA or restrictions.

```python
# src/aether/academic/download.py — bounded transfer pattern, assumes secure transport
import hashlib
from pathlib import Path

# 'transport' is an application-owned safe streaming wrapper that enforces DNS/redirect/TLS policy.
# 'temp_path' must be created inside project scratch by the artifact service.
def transfer_pdf(location, transport, temp_path: Path, max_bytes: int):
    digest = hashlib.sha256()
    written = 0
    first = bytearray()
    try:
        with transport.stream_registered_location(location.id) as response:
            response.raise_for_status()
            mime = response.headers.get('content-type', '').split(';')[0].lower()
            if mime not in {'application/pdf', 'application/octet-stream', ''}:
                raise ValueError('Unexpected response media type')
            with temp_path.open('wb') as out:
                for block in response.iter_bytes():
                    written += len(block)
                    if written > max_bytes:
                        raise ValueError('File exceeds download size limit')
                    if len(first) < 1024:
                        first.extend(block[:1024-len(first)])
                    digest.update(block)
                    out.write(block)
        if b'%PDF-' not in first:
            raise ValueError('Response is not a PDF')
        return digest.hexdigest(), written  # then isolated parser + identity check
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise
```

This is the transfer loop, not a complete SSRF defense. Implement/test secure transport separately; use max total wall time and content-length sanity checks, limit decompressed bytes, validate PDF with parser in controlled subprocess before activation. Content-Type or `%PDF-` alone does not establish safe or correct file. Use random scratch path and no executable content launch; detect encrypted PDFs and request authorized readable copy. Persist exact source bytes, final URL, hash, version, paper identity status and license. Unknown license does not imply permission to redistribute. HTML fallback uses public article text only, keeps section/DOM locator and capture hash. If PDF required and not acquired, mark missing, not fabricated from abstract.

### 17.3 Parsing, provenance and quality

Use Docling conversion for structural order, tables and available formula extraction; PyMuPDF as deterministic page-level fallback and source validation. No requirement to run GROBID server. Configure Docling offline model assets, disable remote services and optional external plugins. Run heavy parsing in subprocess with timeout and memory/disk limits where supported; Windows job object / restricted OS token or vetted sandbox for untrusted hostile content, no unrestricted agent subprocess. If true isolation isn't available, process trusted user-supplied/approved sources only and disclose residual risk. Limit pages (e.g. 300 per article default), extracted chars, embedded object size and OCR duration; keep larger documents pending for explicit approval. Do not execute embedded JavaScript, attachments or links. PDF.js renders only via safe viewer policy.

```python
# src/aether/parsing/docling_adapter.py — structural extraction starter
from pathlib import Path
from docling.document_converter import DocumentConverter

# One converter per parser process; configure allowed formats and resource limits there.
def extract_structure(path: Path, converter: DocumentConverter):
    converted = converter.convert(path)
    doc = converted.document
    blocks = []
    for item, level in doc.iterate_items():
        text = getattr(item, 'text', None)
        provenance = []
        for p in getattr(item, 'prov', []) or []:
            provenance.append({
                'page_index': p.page_no - 1,  # Docling 1-based → physical zero-based
                'bbox': p.bbox.model_dump(mode='json'),
                'charspan': list(p.charspan) if p.charspan else None,
            })
        if text:
            blocks.append({'label': str(item.label), 'level': level,
                           'text': text, 'provenance': provenance})
    return doc.export_to_dict(), blocks
```

Use actual Docling conversion status, schema and table export APIs in the pinned release. The example intentionally handles text blocks only; implement table/cell extraction, figure/caption linkage, equations, references and multi-page items from structured document, not by pretending `item.text` covers everything. Persist untouched structured output plus normalized blocks. `prov.charspan` may refer to the source item, not normalized chunk; maintain mapping and never equate different offset spaces. Verify page numbering and coordinate origin with a fixture PDF. Do not cite an OCR/table block without quality flags and exact source location.

```python
# src/aether/parsing/pymupdf_adapter.py — page fallback / inspectable source text
import pymupdf

def extract_pages(path):
    with pymupdf.open(path) as doc:
        if doc.needs_pass:
            raise ValueError('Encrypted PDF; supply authorized readable version')
        for page_index, page in enumerate(doc):
            for block_index, raw in enumerate(page.get_text('blocks', sort=True)):
                x0, y0, x1, y1, text, *_ = raw
                if text.strip():
                    yield {'page_index': page_index, 'block_index': block_index,
                           'text': text, 'bbox': [x0, y0, x1, y1],
                           'coordinate_system': 'pdf-top-left'}
```

PyMuPDF reading order heuristic may fail on two-column articles; flag disagreements with Docling. Do not silently concatenate columns. Quality checks: physical page count vs extracted page coverage; text character count and garbled Unicode/replacement ratios; page-level heading/order anomalies; detected table cells count and empty/ambiguous cells; formula extraction quality; title identity; source version. `page_quality=good|suspect|failed|not_text_expected`. A figure-only page isn't automatically failed. OCR only scanned or insufficient pages, record OCR engine/version/confidence; allow manual inspection/acceptance of spans. Preserve physical index and printed page label separately. PDF viewer must jump to `page_index+1` and transform recorded bbox to viewer coordinates with page rotation and origin; test multi-column and rotated pages. A highlight that cannot be mapped exactly must say “page-level locator,” not fake precise selection.
