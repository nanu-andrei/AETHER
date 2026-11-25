"""Lawful, key-redacted adapters for OpenAlex, Semantic Scholar, Crossref, arXiv, and Unpaywall."""

from __future__ import annotations

import logging
import re
import tempfile
import threading
import time
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from filelock import FileLock

from aether.academic.identity import normalize_doi, normalize_title
from aether.academic.models import (
    CandidateLocation,
    PaperCandidate,
    ProviderPage,
    RetractionStatus,
)
from aether.config.settings import Settings

logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

_URL_SECRET_RE = re.compile(r"(https?://[^\s?#]+)\?[^\s#]*", re.IGNORECASE)
_KEY_PARAM_RE = re.compile(r"((?:api_key|key|token|email|mailto)=)[^&\s]+", re.IGNORECASE)


def sanitize_provider_error(detail: str) -> str:
    """Redact query strings, credentials, and API keys from external HTTP error text."""
    text = re.sub(r"https?://[^/\s:@]+:[^/\s@]+@", "https://***:***@", detail)
    text = _URL_SECRET_RE.sub(r"\1?[redacted]", text)
    return _KEY_PARAM_RE.sub(r"\1[redacted]", text)


def _host_of(url: str | None) -> str:
    if not url:
        return "unknown"
    return (urlsplit(url).hostname or "unknown").lower()


def _reconstruct_openalex_abstract(inverted_index: dict[str, list[int]] | None) -> str | None:
    if not isinstance(inverted_index, dict) or not inverted_index:
        return None
    positions: dict[int, str] = {}
    for word, idxs in inverted_index.items():
        if not isinstance(idxs, list):
            continue
        for pos in idxs:
            if isinstance(pos, int) and pos >= 0:
                positions[pos] = str(word)
    if not positions:
        return None
    ordered = [positions[i] for i in sorted(positions)]
    text = " ".join(ordered).strip()
    return text[:4000] if text else None


class _RateLimiter:
    """Thread-safe minimum-interval rate limiter per academic API."""

    def __init__(self, min_interval_seconds: float) -> None:
        self._min_interval = max(0.0, min_interval_seconds)
        self._lock = threading.Lock()
        self._last_ts = 0.0

    def wait(self) -> None:
        if self._min_interval <= 0:
            return
        with self._lock:
            now = time.monotonic()
            wait_s = self._min_interval - (now - self._last_ts)
            if wait_s > 0:
                time.sleep(wait_s)
            self._last_ts = time.monotonic()


def _build_default_client(timeout_seconds: float = 20.0) -> httpx.Client:
    return httpx.Client(
        timeout=timeout_seconds,
        trust_env=False,
        follow_redirects=False,
        headers={"User-Agent": "AETHER-Local-Research/0.1 (local-scientific-workbench)"},
    )


class OpenAlexClient:
    provider_id = "openalex"
    base_url = "https://api.openalex.org"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        min_interval_seconds: float = 0.15,
    ) -> None:
        self.settings = settings
        self._client = client
        self._limiter = _RateLimiter(min_interval_seconds)

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._limiter.wait()
        query = dict(params or {})
        if self.settings.openalex_api_key is not None:
            secret_val = self.settings.openalex_api_key.get_secret_value().strip()
            if secret_val:
                query["api_key"] = secret_val
        elif self.settings.unpaywall_email:
            query["mailto"] = self.settings.unpaywall_email.strip()

        own_client = self._client is None
        client = self._client or _build_default_client()
        try:
            resp = client.get(f"{self.base_url}{path}", params=query)
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, dict) else {}
        except httpx.HTTPError as exc:
            raise RuntimeError(f"OpenAlex request failed: {sanitize_provider_error(str(exc))}") from None
        finally:
            if own_client:
                client.close()

    @classmethod
    def _parse_work(cls, work: dict[str, Any]) -> PaperCandidate | None:
        raw_title = str(work.get("display_name") or work.get("title") or "").strip()
        if not raw_title:
            return None
        doi = normalize_doi(work.get("doi"))
        year_raw = work.get("publication_year")
        year = int(year_raw) if isinstance(year_raw, int) else None

        authors: list[str] = []
        for auth in work.get("authorships") or ():
            if isinstance(auth, dict):
                author_obj = auth.get("author") or {}
                name = str(author_obj.get("display_name") or "").strip()
                if name:
                    authors.append(name)

        primary_loc = work.get("primary_location") or {}
        source_obj = (primary_loc.get("source") or {}) if isinstance(primary_loc, dict) else {}
        venue = str(source_obj.get("display_name") or "").strip() or None

        is_retracted = work.get("is_retracted")
        retraction: RetractionStatus = (
            "retracted"
            if is_retracted is True
            else ("verified_clean" if is_retracted is False else "unknown")
        )

        locations: list[CandidateLocation] = []
        best_oa = work.get("best_oa_location") or {}
        oa_block = work.get("open_access") or {}
        for loc_candidate, ver_default in ((best_oa, "oa"), (primary_loc, "primary")):
            if not isinstance(loc_candidate, dict):
                continue
            pdf_url = loc_candidate.get("pdf_url")
            landing_url = loc_candidate.get("landing_page_url")
            lic = loc_candidate.get("license")
            ver = loc_candidate.get("version") or ver_default
            is_oa = bool(loc_candidate.get("is_oa"))
            if isinstance(pdf_url, str) and pdf_url.strip():
                locations.append(
                    CandidateLocation(
                        provider_id=cls.provider_id,
                        resolved_url=pdf_url.strip(),
                        url_type="pdf",
                        declared_license=str(lic) if lic else None,
                        version_label=str(ver) if ver else None,
                        access_status="open_access" if is_oa else "public_pdf_candidate",
                        host=_host_of(pdf_url),
                    )
                )
            if isinstance(landing_url, str) and landing_url.strip():
                locations.append(
                    CandidateLocation(
                        provider_id=cls.provider_id,
                        resolved_url=landing_url.strip(),
                        url_type="html",
                        declared_license=str(lic) if lic else None,
                        version_label=str(ver) if ver else None,
                        access_status="open_access" if is_oa else "public_html",
                        host=_host_of(landing_url),
                    )
                )
        if isinstance(oa_block, dict) and isinstance(oa_block.get("oa_url"), str) and oa_block["oa_url"].strip():
            oa_url = oa_block["oa_url"].strip()
            locations.append(
                CandidateLocation(
                    provider_id=cls.provider_id,
                    resolved_url=oa_url,
                    url_type="pdf" if oa_url.lower().endswith(".pdf") else "html",
                    declared_license=None,
                    version_label="oa_url",
                    access_status="open_access" if oa_block.get("is_oa") else "public_html",
                    host=_host_of(oa_url),
                )
            )

        ext_id = str(work.get("id") or "").strip() or None
        source_url = (
            locations[0].resolved_url
            if locations
            else (f"https://doi.org/{doi}" if doi else ext_id)
        )
        return PaperCandidate(
            provider_id=cls.provider_id,
            external_id=ext_id,
            normalized_doi=doi,
            normalized_title=normalize_title(raw_title),
            display_title=raw_title,
            year=year,
            authors=tuple(authors),
            venue=venue,
            publication_type=str(work.get("type") or "") or None,
            abstract=_reconstruct_openalex_abstract(work.get("abstract_inverted_index")),
            retraction_status=retraction,
            source_url=source_url,
            locations=tuple(locations),
            score=float(work.get("relevance_score") or 0.0),
            metadata={
                "providers": [cls.provider_id],
                "cited_by_count": work.get("cited_by_count"),
                "referenced_works": list((work.get("referenced_works") or ())[:20]),
            },
        )

    def search(self, query: str, *, limit: int = 10, cursor: str | None = None) -> ProviderPage:
        params: dict[str, Any] = {
            "search": query,
            "per-page": min(max(1, limit), 25),
            "cursor": cursor or "*",
        }
        data = self._get("/works", params=params)
        items: list[PaperCandidate] = []
        for raw in data.get("results") or ():
            if isinstance(raw, dict):
                parsed = self._parse_work(raw)
                if parsed is not None:
                    items.append(parsed)
        meta = data.get("meta") or {}
        next_cursor = meta.get("next_cursor") if isinstance(meta, dict) else None
        count = meta.get("count") if isinstance(meta, dict) else None
        return ProviderPage(
            provider_id=self.provider_id,
            items=tuple(items),
            next_cursor=str(next_cursor) if next_cursor else None,
            total_hits=int(count) if isinstance(count, int) else None,
        )

    def resolve_doi(self, doi: str) -> PaperCandidate | None:
        clean = normalize_doi(doi)
        if clean is None:
            return None
        encoded = quote(f"https://doi.org/{clean}", safe="")
        data = self._get(f"/works/{encoded}")
        return self._parse_work(data)

    def get_references(self, external_id: str, *, limit: int = 10) -> tuple[PaperCandidate, ...]:
        work_id = external_id.rstrip("/").split("/")[-1]
        data = self._get(f"/works/{quote(work_id, safe='')}")
        refs = [str(r).rstrip("/").split("/")[-1] for r in (data.get("referenced_works") or ())[:limit]]
        if not refs:
            return ()
        filter_expr = "openalex:" + "|".join(refs)
        res = self._get("/works", params={"filter": filter_expr, "per-page": min(limit, 25)})
        out: list[PaperCandidate] = []
        for raw in res.get("results") or ():
            if isinstance(raw, dict):
                parsed = self._parse_work(raw)
                if parsed is not None:
                    out.append(parsed)
        return tuple(out)

    def get_citing(self, external_id: str, *, limit: int = 10) -> tuple[PaperCandidate, ...]:
        work_id = external_id.rstrip("/").split("/")[-1]
        res = self._get("/works", params={"filter": f"cites:{work_id}", "per-page": min(limit, 25)})
        out: list[PaperCandidate] = []
        for raw in res.get("results") or ():
            if isinstance(raw, dict):
                parsed = self._parse_work(raw)
                if parsed is not None:
                    out.append(parsed)
        return tuple(out)


_S2_GLOBAL_LOCK = threading.Lock()
_S2_LAST_CALL_MONOTONIC = 0.0


@contextmanager
def _semantic_scholar_global_slot(min_interval_seconds: float, *, cross_process: bool) -> Iterator[None]:
    """Serialize ALL Semantic Scholar endpoint calls globally to at most 1 active request per second."""
    global _S2_LAST_CALL_MONOTONIC
    with _S2_GLOBAL_LOCK:
        if cross_process:
            runtime_tmp = Path(tempfile.gettempdir())
            lock = FileLock(str(runtime_tmp / "aether-semanticscholar-global.lock"), timeout=30.0)
            ts_file = runtime_tmp / "aether-semanticscholar-last.txt"
            with lock:
                if min_interval_seconds > 0.0 and ts_file.is_file():
                    try:
                        last_wall = float(ts_file.read_text(encoding="utf-8").strip())
                        rem_wall = min_interval_seconds - (time.time() - last_wall)
                        if rem_wall > 0:
                            time.sleep(rem_wall)
                    except (OSError, ValueError):
                        pass
                if min_interval_seconds > 0.0 and _S2_LAST_CALL_MONOTONIC > 0.0:
                    rem_mono = min_interval_seconds - (time.monotonic() - _S2_LAST_CALL_MONOTONIC)
                    if rem_mono > 0:
                        time.sleep(rem_mono)
                try:
                    yield
                finally:
                    _S2_LAST_CALL_MONOTONIC = time.monotonic()
                    try:
                        ts_file.write_text(f"{time.time():.6f}", encoding="utf-8")
                    except OSError:
                        pass
        else:
            if min_interval_seconds > 0.0 and _S2_LAST_CALL_MONOTONIC > 0.0:
                rem = min_interval_seconds - (time.monotonic() - _S2_LAST_CALL_MONOTONIC)
                if rem > 0:
                    time.sleep(rem)
            try:
                yield
            finally:
                _S2_LAST_CALL_MONOTONIC = time.monotonic()


class SemanticScholarClient:
    provider_id = "semantic_scholar"
    base_url = "https://api.semanticscholar.org/graph/v1"
    fields = "paperId,externalIds,title,year,authors,venue,publicationTypes,abstract,isOpenAccess,openAccessPdf,url"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        min_interval_seconds: float = 1.05,
    ) -> None:
        self.settings = settings
        self._client = client
        # Real network calls strictly enforce >= 1.0s global serialization across all endpoints.
        self._min_interval = (
            max(1.0, float(min_interval_seconds))
            if client is None
            else max(0.0, float(min_interval_seconds))
        )

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        headers: dict[str, str] = {}
        if self.settings.semantic_scholar_api_key is not None:
            secret = self.settings.semantic_scholar_api_key.get_secret_value().strip()
            if secret:
                headers["x-api-key"] = secret

        own_client = self._client is None
        with _semantic_scholar_global_slot(self._min_interval, cross_process=own_client):
            client = self._client or _build_default_client()
            try:
                resp = client.get(f"{self.base_url}{path}", params=params or {}, headers=headers)
                resp.raise_for_status()
                data = resp.json()
                return data if isinstance(data, dict) else {}
            except httpx.HTTPError as exc:
                raise RuntimeError(f"Semantic Scholar request failed: {sanitize_provider_error(str(exc))}") from None
            finally:
                if own_client:
                    client.close()

    @classmethod
    def _parse_paper(cls, item: dict[str, Any]) -> PaperCandidate | None:
        title = str(item.get("title") or "").strip()
        if not title:
            return None
        ext_ids = item.get("externalIds") or {}
        doi = normalize_doi(ext_ids.get("DOI") if isinstance(ext_ids, dict) else None)
        authors = tuple(
            str(a.get("name") or "").strip()
            for a in (item.get("authors") or ())
            if isinstance(a, dict) and str(a.get("name") or "").strip()
        )
        locs: list[CandidateLocation] = []
        oa_pdf = item.get("openAccessPdf") or {}
        if isinstance(oa_pdf, dict) and isinstance(oa_pdf.get("url"), str) and oa_pdf["url"].strip():
            pdf_url = oa_pdf["url"].strip()
            locs.append(
                CandidateLocation(
                    provider_id=cls.provider_id,
                    resolved_url=pdf_url,
                    url_type="pdf",
                    declared_license=str(oa_pdf.get("license")) if oa_pdf.get("license") else None,
                    version_label=str(oa_pdf.get("status") or "open_access"),
                    access_status="open_access" if item.get("isOpenAccess") else "public_pdf_candidate",
                    host=_host_of(pdf_url),
                )
            )
        if isinstance(item.get("url"), str) and item["url"].strip():
            landing = item["url"].strip()
            locs.append(
                CandidateLocation(
                    provider_id=cls.provider_id,
                    resolved_url=landing,
                    url_type="html",
                    declared_license=None,
                    version_label=None,
                    access_status="public_html",
                    host=_host_of(landing),
                )
            )
        pub_types = item.get("publicationTypes") or ()
        pub_type = str(pub_types[0]) if isinstance(pub_types, (list, tuple)) and pub_types else None
        year_val = item.get("year")
        return PaperCandidate(
            provider_id=cls.provider_id,
            external_id=str(item.get("paperId") or "") or None,
            normalized_doi=doi,
            normalized_title=normalize_title(title),
            display_title=title,
            year=int(year_val) if isinstance(year_val, int) else None,
            authors=authors,
            venue=str(item.get("venue") or "").strip() or None,
            publication_type=pub_type,
            abstract=str(item.get("abstract") or "").strip() or None,
            retraction_status="unknown",
            source_url=locs[0].resolved_url if locs else None,
            locations=tuple(locs),
            metadata={"providers": [cls.provider_id]},
        )

    def search(self, query: str, *, limit: int = 10, cursor: str | None = None) -> ProviderPage:
        offset = int(cursor) if cursor and cursor.isdigit() else 0
        bounded = min(max(1, limit), 25)
        data = self._get(
            "/paper/search",
            params={"query": query, "offset": offset, "limit": bounded, "fields": self.fields},
        )
        items: list[PaperCandidate] = []
        for raw in data.get("data") or ():
            if isinstance(raw, dict):
                parsed = self._parse_paper(raw)
                if parsed is not None:
                    items.append(parsed)
        next_offset = data.get("next")
        total = data.get("total")
        return ProviderPage(
            provider_id=self.provider_id,
            items=tuple(items),
            next_cursor=str(next_offset) if isinstance(next_offset, int) else None,
            total_hits=int(total) if isinstance(total, int) else None,
        )

    def resolve_doi(self, doi: str) -> PaperCandidate | None:
        clean = normalize_doi(doi)
        if clean is None:
            return None
        data = self._get(f"/paper/DOI:{quote(clean, safe='')}", params={"fields": self.fields})
        return self._parse_paper(data)

    def get_references(self, external_id: str, *, limit: int = 10) -> tuple[PaperCandidate, ...]:
        data = self._get(
            f"/paper/{quote(external_id, safe='')}/references",
            params={"fields": f"citedPaper.{self.fields.replace(',', ',citedPaper.')}", "limit": min(limit, 25)},
        )
        out: list[PaperCandidate] = []
        for row in data.get("data") or ():
            if isinstance(row, dict) and isinstance(row.get("citedPaper"), dict):
                parsed = self._parse_paper(row["citedPaper"])
                if parsed is not None:
                    out.append(parsed)
        return tuple(out)

    def get_citing(self, external_id: str, *, limit: int = 10) -> tuple[PaperCandidate, ...]:
        data = self._get(
            f"/paper/{quote(external_id, safe='')}/citations",
            params={"fields": f"citingPaper.{self.fields.replace(',', ',citingPaper.')}", "limit": min(limit, 25)},
        )
        out: list[PaperCandidate] = []
        for row in data.get("data") or ():
            if isinstance(row, dict) and isinstance(row.get("citingPaper"), dict):
                parsed = self._parse_paper(row["citingPaper"])
                if parsed is not None:
                    out.append(parsed)
        return tuple(out)


class CrossrefClient:
    provider_id = "crossref"
    base_url = "https://api.crossref.org"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        min_interval_seconds: float = 0.2,
    ) -> None:
        self.settings = settings
        self._client = client
        self._limiter = _RateLimiter(min_interval_seconds)

    def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._limiter.wait()
        query = dict(params or {})
        if self.settings.unpaywall_email:
            query["mailto"] = self.settings.unpaywall_email.strip()
        own_client = self._client is None
        client = self._client or _build_default_client()
        try:
            resp = client.get(f"{self.base_url}{path}", params=query)
            resp.raise_for_status()
            data = resp.json()
            return data if isinstance(data, dict) else {}
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Crossref request failed: {sanitize_provider_error(str(exc))}") from None
        finally:
            if own_client:
                client.close()

    @classmethod
    def _parse_retraction(cls, msg: dict[str, Any]) -> RetractionStatus:
        updates = list(msg.get("update-to") or ()) + list(msg.get("updated-by") or ())
        retraction_types: set[str] = set()
        for upd in updates:
            if isinstance(upd, dict):
                utype = str(upd.get("type") or "").strip().lower()
                if utype:
                    retraction_types.add(utype)
        if any("retract" in t for t in retraction_types):
            return "retracted"
        if any("concern" in t for t in retraction_types):
            return "expression_of_concern"
        if any("correct" in t or "erratum" in t for t in retraction_types):
            return "corrected"
        # Crossref update-to only lists notices present in the record; absence is not authoritative global clean proof.
        return "unknown"

    @classmethod
    def _parse_message(cls, msg: dict[str, Any]) -> PaperCandidate | None:
        titles = msg.get("title") or ()
        raw_title = str(titles[0] if isinstance(titles, (list, tuple)) and titles else titles or "").strip()
        if not raw_title:
            return None
        doi = normalize_doi(msg.get("DOI"))
        year: int | None = None
        for key in ("published-print", "published-online", "issued", "created"):
            block = msg.get(key)
            if isinstance(block, dict):
                parts = block.get("date-parts")
                if isinstance(parts, list) and parts and isinstance(parts[0], list) and parts[0]:
                    try:
                        year = int(parts[0][0])
                        break
                    except (TypeError, ValueError):
                        pass

        authors: list[str] = []
        for auth in msg.get("author") or ():
            if isinstance(auth, dict):
                given = str(auth.get("given") or "").strip()
                family = str(auth.get("family") or "").strip()
                name = " ".join(p for p in (given, family) if p) or str(auth.get("name") or "").strip()
                if name:
                    authors.append(name)

        containers = msg.get("container-title") or ()
        venue = str(containers[0] if isinstance(containers, (list, tuple)) and containers else containers or "").strip() or None

        licenses = [
            str(lic.get("URL"))
            for lic in (msg.get("license") or ())
            if isinstance(lic, dict) and lic.get("URL")
        ]
        default_lic = licenses[0] if licenses else None

        locs: list[CandidateLocation] = []
        for lnk in msg.get("link") or ():
            if isinstance(lnk, dict) and isinstance(lnk.get("URL"), str) and lnk["URL"].strip():
                url_val = lnk["URL"].strip()
                ctype = str(lnk.get("content-type") or "").lower()
                is_pdf = "pdf" in ctype or url_val.lower().endswith(".pdf")
                locs.append(
                    CandidateLocation(
                        provider_id=cls.provider_id,
                        resolved_url=url_val,
                        url_type="pdf" if is_pdf else "html",
                        declared_license=default_lic,
                        version_label=str(lnk.get("content-version") or "") or None,
                        access_status="open_access" if default_lic else "public_link_candidate",
                        host=_host_of(url_val),
                    )
                )
        if doi:
            doi_url = f"https://doi.org/{doi}"
            locs.append(
                CandidateLocation(
                    provider_id=cls.provider_id,
                    resolved_url=doi_url,
                    url_type="doi",
                    declared_license=default_lic,
                    version_label="publishedVersion",
                    access_status="doi_resolver",
                    host="doi.org",
                )
            )

        retraction = cls._parse_retraction(msg)
        return PaperCandidate(
            provider_id=cls.provider_id,
            external_id=doi,
            normalized_doi=doi,
            normalized_title=normalize_title(raw_title),
            display_title=raw_title,
            year=year,
            authors=tuple(authors),
            venue=venue,
            publication_type=str(msg.get("type") or "") or None,
            abstract=str(msg.get("abstract") or "").strip() or None,
            retraction_status=retraction,
            source_url=locs[0].resolved_url if locs else None,
            locations=tuple(locs),
            score=float(msg.get("score") or 0.0),
            metadata={"providers": [cls.provider_id], "licenses": licenses},
        )

    def search(self, query: str, *, limit: int = 10, cursor: str | None = None) -> ProviderPage:
        offset = int(cursor) if cursor and cursor.isdigit() else 0
        rows = min(max(1, limit), 20)
        data = self._get("/works", params={"query": query, "rows": rows, "offset": offset})
        msg = data.get("message") or {}
        items: list[PaperCandidate] = []
        if isinstance(msg, dict):
            for raw in msg.get("items") or ():
                if isinstance(raw, dict):
                    parsed = self._parse_message(raw)
                    if parsed is not None:
                        items.append(parsed)
        total = msg.get("total-results") if isinstance(msg, dict) else None
        next_cursor = str(offset + rows) if isinstance(total, int) and (offset + rows) < total else None
        return ProviderPage(
            provider_id=self.provider_id,
            items=tuple(items),
            next_cursor=next_cursor,
            total_hits=int(total) if isinstance(total, int) else None,
        )

    def resolve_doi(self, doi: str) -> PaperCandidate | None:
        clean = normalize_doi(doi)
        if clean is None:
            return None
        data = self._get(f"/works/{quote(clean, safe='')}")
        msg = data.get("message")
        return self._parse_message(msg) if isinstance(msg, dict) else None

    def get_references(self, external_id: str, *, limit: int = 10) -> tuple[PaperCandidate, ...]:
        clean = normalize_doi(external_id)
        if clean is None:
            return ()
        data = self._get(f"/works/{quote(clean, safe='')}")
        msg = data.get("message") or {}
        out: list[PaperCandidate] = []
        for ref in (msg.get("reference") or ())[:limit]:
            if not isinstance(ref, dict):
                continue
            ref_doi = normalize_doi(ref.get("DOI"))
            title = str(ref.get("article-title") or ref.get("volume-title") or ref_doi or "").strip()
            if not title:
                continue
            year_val: int | None = None
            if ref.get("year"):
                try:
                    year_val = int(str(ref["year"])[:4])
                except ValueError:
                    pass
            out.append(
                PaperCandidate(
                    provider_id=self.provider_id,
                    external_id=ref_doi,
                    normalized_doi=ref_doi,
                    normalized_title=normalize_title(title),
                    display_title=title,
                    year=year_val,
                    authors=(str(ref["author"]),) if ref.get("author") else (),
                    venue=str(ref.get("journal-title") or "") or None,
                    retraction_status="unknown",
                    metadata={"providers": [self.provider_id]},
                )
            )
        return tuple(out)

    def get_citing(self, external_id: str, *, limit: int = 10) -> tuple[PaperCandidate, ...]:
        _ = (external_id, limit)
        return ()


class ArxivClient:
    provider_id = "arxiv"
    base_url = "https://export.arxiv.org/api/query"
    _ATOM_NS = "{http://www.w3.org/2005/Atom}"
    _ARXIV_NS = "{http://arxiv.org/schemas/atom}"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        min_interval_seconds: float = 3.0,
    ) -> None:
        self.settings = settings
        self._client = client
        self._limiter = _RateLimiter(min_interval_seconds)

    @classmethod
    def _parse_atom_feed(cls, xml_text: str) -> list[PaperCandidate]:
        upper = xml_text.upper()
        if "<!DOCTYPE" in upper or "<!ENTITY" in upper:
            raise ValueError("Rejected unsafe XML document containing DOCTYPE/ENTITY declarations")
        root = ET.fromstring(xml_text)  # noqa: S314
        out: list[PaperCandidate] = []
        for entry in root.findall(f"{cls._ATOM_NS}entry"):
            title_el = entry.find(f"{cls._ATOM_NS}title")
            raw_title = " ".join((title_el.text or "").split()) if title_el is not None else ""
            if not raw_title:
                continue
            id_el = entry.find(f"{cls._ATOM_NS}id")
            entry_url = (id_el.text or "").strip() if id_el is not None else None
            if entry_url and entry_url.startswith("http://arxiv.org/"):
                entry_url = "https://" + entry_url[len("http://"):]

            doi_el = entry.find(f"{cls._ARXIV_NS}doi")
            doi = normalize_doi(doi_el.text if doi_el is not None else None)
            summary_el = entry.find(f"{cls._ATOM_NS}summary")
            abstract = " ".join((summary_el.text or "").split()) if summary_el is not None else None
            pub_el = entry.find(f"{cls._ATOM_NS}published")
            year: int | None = None
            if pub_el is not None and pub_el.text:
                try:
                    year = int(pub_el.text.strip()[:4])
                except ValueError:
                    pass
            authors = tuple(
                " ".join((a.findtext(f"{cls._ATOM_NS}name") or "").split())
                for a in entry.findall(f"{cls._ATOM_NS}author")
                if (a.findtext(f"{cls._ATOM_NS}name") or "").strip()
            )
            locs: list[CandidateLocation] = []
            for link in entry.findall(f"{cls._ATOM_NS}link"):
                href = (link.attrib.get("href") or "").strip()
                if not href:
                    continue
                if href.startswith("http://arxiv.org/"):
                    href = "https://" + href[len("http://"):]
                title_attr = (link.attrib.get("title") or "").lower()
                is_pdf = title_attr == "pdf" or "/pdf/" in href
                locs.append(
                    CandidateLocation(
                        provider_id=cls.provider_id,
                        resolved_url=href,
                        url_type="pdf" if is_pdf else "html",
                        declared_license="arXiv.org non-exclusive license to distribute",
                        version_label="submittedVersion",
                        access_status="open_access",
                        host=_host_of(href),
                    )
                )
            if entry_url and all(loc.resolved_url != entry_url for loc in locs):
                locs.append(
                    CandidateLocation(
                        provider_id=cls.provider_id,
                        resolved_url=entry_url,
                        url_type="html",
                        declared_license="arXiv.org non-exclusive license to distribute",
                        version_label="submittedVersion",
                        access_status="open_access",
                        host=_host_of(entry_url),
                    )
                )
            out.append(
                PaperCandidate(
                    provider_id=cls.provider_id,
                    external_id=entry_url,
                    normalized_doi=doi,
                    normalized_title=normalize_title(raw_title),
                    display_title=raw_title,
                    year=year,
                    authors=authors,
                    venue="arXiv",
                    publication_type="preprint",
                    abstract=abstract,
                    retraction_status="unknown",
                    source_url=locs[0].resolved_url if locs else entry_url,
                    locations=tuple(locs),
                    version_type="submittedVersion",
                    metadata={"providers": [cls.provider_id]},
                )
            )
        return out

    def search(self, query: str, *, limit: int = 10, cursor: str | None = None) -> ProviderPage:
        self._limiter.wait()
        start = int(cursor) if cursor and cursor.isdigit() else 0
        max_results = min(max(1, limit), 20)
        own_client = self._client is None
        client = self._client or _build_default_client()
        try:
            resp = client.get(
                self.base_url,
                params={"search_query": f"all:{query}", "start": start, "max_results": max_results},
            )
            resp.raise_for_status()
            items = self._parse_atom_feed(resp.text)
        except httpx.HTTPError as exc:
            raise RuntimeError(f"arXiv request failed: {sanitize_provider_error(str(exc))}") from None
        finally:
            if own_client:
                client.close()
        next_cursor = str(start + max_results) if len(items) == max_results else None
        return ProviderPage(provider_id=self.provider_id, items=tuple(items), next_cursor=next_cursor)

    def resolve_id(self, arxiv_id: str) -> PaperCandidate | None:
        self._limiter.wait()
        clean_id = arxiv_id.strip()
        own_client = self._client is None
        client = self._client or _build_default_client()
        try:
            resp = client.get(self.base_url, params={"id_list": clean_id})
            resp.raise_for_status()
            items = self._parse_atom_feed(resp.text)
            return items[0] if items else None
        except httpx.HTTPError as exc:
            raise RuntimeError(f"arXiv lookup failed: {sanitize_provider_error(str(exc))}") from None
        finally:
            if own_client:
                client.close()

    def resolve_doi(self, doi: str) -> PaperCandidate | None:
        clean = normalize_doi(doi)
        if clean is None:
            return None
        page = self.search(f'"{clean}"', limit=3)
        for item in page.items:
            if item.normalized_doi == clean:
                return item
        return None

    def get_references(self, external_id: str, *, limit: int = 10) -> tuple[PaperCandidate, ...]:
        _ = (external_id, limit)
        return ()

    def get_citing(self, external_id: str, *, limit: int = 10) -> tuple[PaperCandidate, ...]:
        _ = (external_id, limit)
        return ()


class UnpaywallClient:
    provider_id = "unpaywall"
    base_url = "https://api.unpaywall.org/v2"

    def __init__(
        self,
        settings: Settings,
        *,
        client: httpx.Client | None = None,
        min_interval_seconds: float = 0.2,
    ) -> None:
        self.settings = settings
        self._client = client
        self._limiter = _RateLimiter(min_interval_seconds)

    def lookup_doi(self, doi: str) -> tuple[CandidateLocation, ...]:
        clean = normalize_doi(doi)
        email = (self.settings.unpaywall_email or "").strip()
        if clean is None or not email:
            return ()
        self._limiter.wait()
        own_client = self._client is None
        client = self._client or _build_default_client()
        try:
            resp = client.get(
                f"{self.base_url}/{quote(clean, safe='')}",
                params={"email": email},
            )
            if resp.status_code == 404:
                return ()
            resp.raise_for_status()
            data = resp.json()
        except httpx.HTTPError as exc:
            raise RuntimeError(f"Unpaywall request failed: {sanitize_provider_error(str(exc))}") from None
        finally:
            if own_client:
                client.close()

        if not isinstance(data, dict):
            return ()
        is_oa = bool(data.get("is_oa"))
        locs: list[CandidateLocation] = []
        for loc in data.get("oa_locations") or ():
            if not isinstance(loc, dict):
                continue
            lic = str(loc.get("license")) if loc.get("license") else None
            ver = str(loc.get("version")) if loc.get("version") else None
            pdf_url = loc.get("url_for_pdf")
            landing_url = loc.get("url_for_landing_page")
            if isinstance(pdf_url, str) and pdf_url.strip():
                locs.append(
                    CandidateLocation(
                        provider_id=self.provider_id,
                        resolved_url=pdf_url.strip(),
                        url_type="pdf",
                        declared_license=lic,
                        version_label=ver,
                        access_status="open_access" if is_oa else "public_pdf_candidate",
                        host=_host_of(pdf_url),
                    )
                )
            if isinstance(landing_url, str) and landing_url.strip():
                locs.append(
                    CandidateLocation(
                        provider_id=self.provider_id,
                        resolved_url=landing_url.strip(),
                        url_type="html",
                        declared_license=lic,
                        version_label=ver,
                        access_status="open_access" if is_oa else "public_html",
                        host=_host_of(landing_url),
                    )
                )
        return tuple(locs)
