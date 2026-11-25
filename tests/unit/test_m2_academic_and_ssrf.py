"""Unit tests for M2 DOI canonicalization, ambiguous matching, deduplication, and SSRF defense."""

from __future__ import annotations

import httpx
import pytest
import respx

from aether.academic.download import DownloadBroker, validate_pdf_bytes, validate_public_url
from aether.academic.identity import (
    deduplicate_candidates,
    match_selected_paper,
    normalize_doi,
    normalize_title,
    title_similarity,
)
from aether.academic.models import CandidateLocation, PaperCandidate
from aether.config.project_config import SelectedPaperInput
from aether.domain.errors import SecurityBoundaryError, ValidationError
from aether.services.sample_fixture import build_synthetic_pdf_bytes


def test_normalize_doi_canonicalizes_prefixes_and_rejects_junk() -> None:
    assert normalize_doi("https://doi.org/10.1145/3292500.3330919.") == "10.1145/3292500.3330919"
    assert normalize_doi("http://dx.doi.org/10.1000/ABC%2F123") == "10.1000/abc/123"
    assert normalize_doi("doi: 10.48550/arXiv.1706.03762") == "10.48550/arxiv.1706.03762"
    assert normalize_doi("not-a-doi") is None
    assert normalize_doi("") is None
    assert normalize_doi(None) is None


def test_conservative_selected_paper_matching_surfaces_ambiguity() -> None:
    c1 = PaperCandidate(
        provider_id="openalex",
        normalized_doi="10.1000/paper-a",
        normalized_title=normalize_title("Neural CSI Occupancy Estimation"),
        display_title="Neural CSI Occupancy Estimation",
        year=2023,
        authors=("Alice Smith",),
    )
    c2 = PaperCandidate(
        provider_id="crossref",
        normalized_doi="10.1000/paper-b",
        normalized_title=normalize_title("Neural CSI Occupancy Estimation"),
        display_title="Neural CSI Occupancy Estimation",
        year=2024,
        authors=("Bob Jones",),
    )
    c_unrelated = PaperCandidate(
        provider_id="openalex",
        normalized_doi="10.1000/other",
        normalized_title=normalize_title("Completely Unrelated Astrophysics Monograph"),
        display_title="Completely Unrelated Astrophysics Monograph",
        year=2021,
    )

    # Exact DOI match chooses exact candidate even among shared titles
    exact = match_selected_paper(SelectedPaperInput(doi="https://doi.org/10.1000/PAPER-A"), [c1, c2])
    assert exact.outcome == "exact"
    assert exact.candidates[0].normalized_doi == "10.1000/paper-a"

    # Identical title across two distinct DOIs must NOT guess silently
    ambig = match_selected_paper(SelectedPaperInput(title="Neural CSI Occupancy Estimation"), [c1, c2])
    assert ambig.outcome == "ambiguous"
    assert len(ambig.candidates) == 2

    # Weak similarity must remain unresolved
    unres = match_selected_paper(SelectedPaperInput(title="Neural CSI Occupancy Estimation"), [c_unrelated])
    assert unres.outcome == "unresolved"
    assert title_similarity("Attention Is All You Need", "Attention is all you need.") == 1.0


def test_deduplicate_preserves_locations_and_worst_retraction_never_fakes_clean() -> None:
    oa = PaperCandidate(
        provider_id="openalex",
        normalized_doi="10.1000/test-ret",
        normalized_title="wi fi csi benchmark",
        display_title="Wi-Fi CSI Benchmark",
        year=2022,
        retraction_status="unknown",
        locations=(
            CandidateLocation(
                provider_id="openalex",
                resolved_url="https://example.org/landing",
                url_type="html",
                access_status="public_html",
                host="example.org",
            ),
        ),
    )
    cr = PaperCandidate(
        provider_id="crossref",
        normalized_doi="10.1000/test-ret",
        normalized_title="wi fi csi benchmark",
        display_title="Wi-Fi CSI Benchmark (Extended)",
        retraction_status="retracted",
        locations=(
            CandidateLocation(
                provider_id="unpaywall",
                resolved_url="https://example.org/oa.pdf",
                url_type="pdf",
                access_status="open_access",
                host="example.org",
            ),
        ),
    )
    merged = deduplicate_candidates([oa, cr])
    assert len(merged) == 1
    assert merged[0].retraction_status == "retracted"
    assert len(merged[0].locations) == 2


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///C:/Windows/System32/drivers/etc/hosts",
        "ftp://example.org/paper.pdf",
        "data:application/pdf,hello",
        "http://example.org/paper.pdf",
        "https://user:secret@example.org/paper.pdf",
        "https://example.org:8443/paper.pdf",
        "https://localhost/paper.pdf",
        "https://127.0.0.1/paper.pdf",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.5/internal.pdf",
        "https://172.16.0.1/internal.pdf",
        "https://192.168.1.1/router.pdf",
        "https://100.64.0.1/cgnat.pdf",
        "https://[::1]/loopback.pdf",
        "https://[::ffff:127.0.0.1]/mapped.pdf",
        "https://metadata.internal/secret.pdf",
        "https://example.org:99999/bad-port.pdf",
    ],
)
def test_validate_public_url_blocks_ssrf_targets(bad_url: str) -> None:
    with pytest.raises(SecurityBoundaryError):
        validate_public_url(bad_url, resolver=lambda _h, _p: ["93.184.216.34"])


def test_validate_public_url_rejects_mixed_dns_rebinding_results() -> None:
    def evil_resolver(_host: str, _port: int) -> list[str]:
        return ["93.184.216.34", "169.254.169.254"]

    with pytest.raises(SecurityBoundaryError, match="SSRF"):
        validate_public_url("https://rebind.example.org/paper.pdf", resolver=evil_resolver)


def test_download_broker_blocks_redirect_to_loopback_and_disguised_html() -> None:
    public_dns = lambda _h, _p: ["93.184.216.34"]  # noqa: E731
    valid_pdf = build_synthetic_pdf_bytes()

    with respx.mock(assert_all_called=False) as mock:
        mock.get("https://oa.example.org/redirect-evil").mock(
            return_value=httpx.Response(302, headers={"Location": "https://127.0.0.1/admin"})
        )
        mock.get("https://oa.example.org/fake.pdf").mock(
            return_value=httpx.Response(
                200,
                headers={"Content-Type": "application/pdf"},
                content=b"<!DOCTYPE html><html><body>Subscribe to read</body></html>",
            )
        )
        mock.get("https://paywall.example.org/locked.pdf").mock(
            return_value=httpx.Response(403, content=b"Forbidden")
        )
        mock.get("https://oa.example.org/huge.pdf").mock(
            return_value=httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=b"%PDF-1.4\n" + b"0" * 5000)
        )
        mock.get("https://oa.example.org/clean.pdf").mock(
            return_value=httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=valid_pdf)
        )

        with httpx.Client(follow_redirects=False) as client:
            broker = DownloadBroker(max_bytes=4096, client=client, resolver=public_dns)
            with pytest.raises(SecurityBoundaryError):
                broker.download_pdf("https://oa.example.org/redirect-evil")

            with pytest.raises(ValidationError, match="disguised"):
                broker.download_pdf("https://oa.example.org/fake.pdf")

            paywalled = broker.download_pdf("https://paywall.example.org/locked.pdf")
            assert paywalled.kind == "paywalled_no_access"

            with pytest.raises(ValidationError, match="exceed"):
                broker.download_pdf("https://oa.example.org/huge.pdf")

        with httpx.Client(follow_redirects=False) as client2:
            broker_large = DownloadBroker(max_bytes=5_000_000, client=client2, resolver=public_dns)
            ok = broker_large.download_pdf("https://oa.example.org/clean.pdf")
            assert ok.kind == "pdf"
            assert ok.page_count == 2
            assert ok.sha256 is not None


def test_validate_pdf_bytes_rejects_corrupt_and_html_payloads() -> None:
    with pytest.raises(ValidationError):
        validate_pdf_bytes(b"<html>not a pdf</html>")
    with pytest.raises(ValidationError):
        validate_pdf_bytes(b"%PDF-1.4 broken binary")
