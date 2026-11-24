# AETHER v4.1 reference / chapter 18

Canonical text extracted without changes to section content. Read `AGENTS.md` and `docs/REFERENCE_INDEX.md` for precedence.

## 18. Production-style hybrid RAG and evidence retrieval

### 18.1 Canonical chunk design

Chunk on logical block and section boundaries; preserve physical page when practical. Canonical block text is immutable, offsets are Python Unicode code-point indexes, half-open `[start,end)`, stored separately from embedding-normalized text. Chunk ID is UUIDv5 of source hash, parser/chunker version, block ID and span; if same bytes and config reprocessed, stable ID. Each chunk stores literal text, embedding input (title/section optional prefix), exact source block mapping(s), source type, source hash, section path, page index, parent ID, extraction quality, `abstract_only` flag, version ID, index generation. For multi-block chunks store ordered spans, not fabricated single offset. Keep tables as structured cell arrays with column headers and units; index serialized representations with cell locator references. Do not split equation tokens carelessly; oversized equations/tables get dedicated chunks and context. Literature, original work, experiment summaries and guidelines use separate collections or strongly enforced source-type filters; original raw numbers stay authoritative in result registry.

Initial algorithm: sentence/paragraph-aware packing up to 700 tokenizer tokens, overlap up to 100 tokens within same section, parent context up to 2,000; no overlap across paper/version boundary; never truncate exact evidence text to fit embedding input without flag. Long paragraph split by tokenizer boundaries and validate reversible mapping. Use BGE-M3 tokenizer, not whitespace approximation; measure actual length with special token overhead and model max sequence length. For original code, chunk by file/function/class and line ranges, not scientific section labels. CSVs index data dictionary and computed summaries, not millions of raw numeric rows. Run deterministic `verify_chunk_spans` across every block before indexing.

### 18.2 Dense vector store and lexical retrieval

Qdrant embedded local mode for dense vectors. SQLite FTS5 for lexical BM25 initially, because this avoids an external sparse model, keeps term search transparent and supports exact technical vocabulary. Qdrant native hybrid prefetch/RRF is optional after local-mode integration tests; never require remote service. Use one retrieval owner, one client, one active generation. Collections named from controlled UUID and generation, never model-supplied. Example code uses actual public client methods; repository adapters are application code.

```python
# src/aether/retrieval/dense.py — Qdrant local + Sentence Transformers
from pathlib import Path
from qdrant_client import QdrantClient, models
from sentence_transformers import SentenceTransformer

class DenseIndex:
    def __init__(self, path: Path, model_id: str, revision: str, device: str = 'cpu'):
        self.client = QdrantClient(path=str(path))
        self.encoder = SentenceTransformer(model_id, revision=revision, device=device,
                                           trust_remote_code=False)
        self.dimension = self.encoder.get_sentence_embedding_dimension()

    def create_generation(self, collection: str):
        # caller checks manifest ownership + exact config and rejects incompatible existing index
        if not self.client.collection_exists(collection):
            self.client.create_collection(collection_name=collection,
                vectors_config=models.VectorParams(size=self.dimension,
                                                  distance=models.Distance.COSINE))

    def index_batch(self, collection: str, chunks):
        vectors = self.encoder.encode([c.embedding_text for c in chunks],
                                      batch_size=8, normalize_embeddings=True)
        self.client.upsert(collection_name=collection, wait=True, points=[
            models.PointStruct(id=c.chunk_id, vector=v.tolist(), payload={
                'source_id': c.source_id, 'source_type': c.source_type,
                'source_hash': c.source_hash, 'paper_id': c.paper_id,
                'generation': c.generation, 'eligible': c.eligible_for_evidence,
            }) for c, v in zip(chunks, vectors, strict=True)
        ])

    def search(self, collection: str, query: str, source_type: str, limit: int = 30):
        vector = self.encoder.encode(query, normalize_embeddings=True).tolist()
        filt = models.Filter(must=[
            models.FieldCondition(key='source_type', match=models.MatchValue(value=source_type)),
            models.FieldCondition(key='eligible', match=models.MatchValue(value=True)),
        ])
        hits = self.client.query_points(collection_name=collection, query=vector,
                                        query_filter=filt, limit=limit,
                                        with_payload=True, with_vectors=False).points
        return [str(hit.id) for hit in hits]

    def close(self):
        self.client.close()
```

`chunk_id` must be a Qdrant-supported UUID or unsigned integer. Validate finite vectors, dimension, model revision, and collection manifest before upsert/query. `eligible` for search can include suspect blocks in a separate human-review mode; final evidence uses only valid blocks. Add paper/version/section/generation filters consistently to dense and lexical search. Avoid sending entire chunk text as Qdrant payload if canonical SQLite already stores it. Manage GPU memory: load dense model and reranker sequentially as needed, use CPU by default on low-memory systems, release unused model references before another large model, avoid multiple workers loading duplicate weights. No universal throughput promises.

```sql
-- migration fragment; keep FTS rows and canonical chunks synchronized transactionally
CREATE VIRTUAL TABLE chunks_fts USING fts5(
    chunk_id UNINDEXED,
    text,
    section,
    tokenize = 'unicode61'
);
```

```python
# src/aether/retrieval/lexical.py — safe bounded literal term query
import re

def fts_expression(query: str) -> str | None:
    terms = list(dict.fromkeys(re.findall(r'[^\W_]+', query.casefold())))[:24]
    return ' OR '.join('"' + term.replace('"', '""') + '"' for term in terms) or None

def lexical_ids(conn, query, generation, source_type, limit=30):
    expression = fts_expression(query)
    if expression is None:
        return []
    rows = conn.execute('''
        SELECT f.chunk_id
        FROM chunks_fts AS f
        JOIN chunks c ON c.chunk_id=f.chunk_id
        JOIN sources s ON s.source_id=c.source_id
        WHERE chunks_fts MATCH ? AND c.generation=? AND s.source_type=?
          AND c.eligible=1
        ORDER BY bm25(chunks_fts), f.chunk_id LIMIT ?
    ''', (expression, generation, source_type, limit)).fetchall()
    return [row[0] for row in rows]
```

Add `eligible` to the canonical chunks schema and enforce it in every filter. FTS syntax is generated from literal token terms; don't accept raw MATCH grammar from LLM. Use exact phrase/identifier search as supplemental route (e.g. `802.11ax`, DOI, hardware model), test punctuation and acronyms because unicode61 splits some identifiers. Preserve case-insensitive original identifiers in metadata. For large corpora isolate FTS generation or rebuild active index to prevent stale rows affecting BM25 corpus statistics. Verify retrieval quality after schema/model changes.

### 18.3 Reciprocal Rank Fusion and reranking

```python
# src/aether/retrieval/fusion.py — original rank-based implementation
from collections import defaultdict

def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60):
    scores = defaultdict(float)
    for ranking in rankings:
        for rank, chunk_id in enumerate(dict.fromkeys(ranking), start=1):
            scores[chunk_id] += 1.0 / (k + rank)
    return sorted(scores, key=lambda cid: (-scores[cid], cid))
```

```python
# src/aether/retrieval/reranker.py
from sentence_transformers import CrossEncoder

class LocalReranker:
    def __init__(self, model_id: str, revision: str, device: str = 'cpu'):
        self.model = CrossEncoder(model_id, revision=revision, device=device,
                                  trust_remote_code=False, max_length=512)

    def rank(self, query: str, chunks, top_k: int = 10):
        if not chunks:
            return []
        scores = self.model.predict([(query, c.text) for c in chunks], batch_size=4)
        ranked = sorted(zip(chunks, scores, strict=True),
                        key=lambda pair: (-float(pair[1]), pair[0].chunk_id))
        return [(chunk, float(score)) for chunk, score in ranked[:top_k]]
```

Example initial max_length 512 is a resource tradeoff, not guaranteed optimal. Long chunks may be truncated for reranking; log truncation, test shorter representations/longer supported max length and compare gold recall. Raw cross-encoder scores are ranking scores, not calibrated probabilities or claim-support scores. Retrieve 30 dense + 30 lexical per query, RRF union, rerank top 30, then diversity-aware selection (default maximum 3 per paper unless narrow paper-specific query). Expand parent/adjacent context for selected evidence only. Keep all source locators and selected rankings in `RetrievalTrace` for debug UI. If fewer than top-k, return actual count. For narrow exact queries allow exact paper ID filter and skip diversity cap. Avoid dropping contradictory evidence just because a paper already contributed supportive passages.

Optional Qdrant native hybrid (after local capability test): named dense and sparse vectors, `models.Prefetch(query=dense, using='dense', limit=30)`, second sparse prefetch with `models.SparseVector`, fusion via `models.FusionQuery(fusion=models.Fusion.RRF)`, same filters on each prefetch. Use identical sparse encoder for indexing/query and test scores. Not needed for M1; SQLite FTS implementation is the default, not a placeholder for mandatory cloud Qdrant.

### 18.4 Agentic search and evidence verification algorithm

`retrieve_evidence(question, scope, constraints)` returns `EvidenceBundle`: query IDs, collection/generation, candidate passages with source locators and dense/lexical/fusion/rerank ranks, parent context IDs, evidence status, missing aspects and `insufficient_evidence` boolean. Build 2–5 query variants (method, result, limitation, contrary hypothesis), cap total retrieval calls and context budget. Retrieve from literature and original summaries separately. Filter eligible source type and version before search; inspect exact source spans and related methods. Agent evaluates coverage: does evidence directly address question, include experimental conditions, metric definitions and contrary results? If missing, targeted retry up to 3 total rounds; then mark gap or route to discovery. Do not let agent judge success solely by score threshold. Log each query with scope, filter and returned IDs for reproducibility. On quota failure, return deterministic ranked chunks in UI and pause semantic interpretation.

```python
# src/aether/evidence/spans.py — deterministic provenance check
import hashlib

def validate_span(candidate, chunk, source, block):
    if chunk.source_id != source.source_id or chunk.source_hash != source.sha256:
        raise ValueError('Stale or wrong source version')
    if candidate.chunk_id != chunk.chunk_id:
        raise ValueError('Chunk mismatch')
    if not (0 <= candidate.start < candidate.end <= len(chunk.text)):
        raise ValueError('Invalid evidence offsets')
    if not chunk.eligible_for_evidence:
        raise ValueError('Extraction requires human review')
    exact_text = chunk.text[candidate.start:candidate.end]
    # Single-block case: multi-block spans require explicit span-map resolution.
    start, end = chunk.block_start + candidate.start, chunk.block_start + candidate.end
    if block.text[start:end] != exact_text:
        raise ValueError('Chunk-to-source mapping mismatch')
    return {'source_id': source.source_id, 'source_hash': source.sha256,
            'block_id': block.block_id, 'start': start, 'end': end,
            'exact_text': exact_text, 'relation': candidate.relation,
            'span_sha256': hashlib.sha256(exact_text.encode('utf-8')).hexdigest()}
```

Exact span validation proves the text exists, **not** that it entails the claim. Store source quality and whether human inspection needed. For semantic verification send claim, actual passages, relevant parent context, known source conditions and counterevidence to separate verifier; output `supported|partially_supported|contradicted|not_addressed|uncertain`, rationale and missing qualifier. Treat only supported as automatically eligible for final approval. If literature says “motion” don't convert to “presence”; if a result is only under one experiment don't generalize universally. Verify author/year/DOI/version separately. Numerical claims in literature must point to correct table/cell or source passage; original metrics must be computed by deterministic recipes, never retrieved embeddings alone. Claim coverage audit independently extracts factual assertions from actual manuscript text and checks every assertion mapped, including title, abstract, captions, tables and conclusion.

### 18.5 Retrieval evaluation

Build `tests/fixtures/retrieval/gold.jsonl` with manually authored questions, relevant source IDs and exact page/span targets, adversarial near-matches and negative questions. Use at least 30 diverse questions initially, then grow to 100+ across multiple topics; don't tune and test on identical split. Compute Recall@k, MRR@10, nDCG@10, source coverage, exact locator rate and answerability detection. Compare dense-only, lexical-only, hybrid, hybrid+rerank on same dataset. Record CPU/GPU, model revision, batch sizes, p50/p95 query time and memory. Target Recall@10 >= 0.85 on held-out labeled set, locator integrity 100%; if below target, report actual score and tune with development split. No claim of measured performance until tests run. `aether benchmark rag --project <id> --gold <path>` writes JSON report and dashboard graph.
