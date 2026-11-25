"""Integration tests for M2 adapters, API routes, retraction gates, waivers, and local PDF attach."""

from __future__ import annotations

from pathlib import Path
from urllib.parse import quote

import httpx
import pymupdf
import respx
from fastapi.testclient import TestClient

from aether.api.app import create_app
from aether.config.settings import Settings
from aether.domain.ids import sha256_bytes
from aether.services.papers import PaperService
from aether.services.projects import ProjectService
from aether.services.runs import RunService
from aether.services.sample_fixture import build_synthetic_pdf_bytes

_ARXIV_ATOM = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:arxiv="http://arxiv.org/schemas/atom">
  <entry>
    <id>http://arxiv.org/abs/2305.00001v1</id>
    <published>2023-05-01T00:00:00Z</published>
    <title>Wi-Fi Subcarrier Phase Calibration in Indoor Spaces</title>
    <summary>Deterministic calibration benchmark over residential CSI traces.</summary>
    <author><name>Clara Lin</name></author>
    <arxiv:doi>10.48550/arXiv.2305.00001</arxiv:doi>
    <link href="https://arxiv.org/pdf/2305.00001v1.pdf" rel="related" type="application/pdf" title="pdf"/>
  </entry>
</feed>
"""


def _mock_academic_network(mock: respx.MockRouter, valid_pdf: bytes) -> None:
    target_doi = "10.1000/csi-oa-2024"
    ret_doi = "10.1000/csi-retracted-2021"
    paywall_doi = "10.1000/csi-paywalled-2023"

    # OpenAlex search & DOI endpoints
    mock.get(f"https://api.openalex.org/works/{quote(f'https://doi.org/{target_doi}', safe='')}").mock(
        return_value=httpx.Response(
            200,
            json={
                "id": "https://openalex.org/W1001",
                "doi": f"https://doi.org/{target_doi}",
                "display_name": "Device-Free Wi-Fi Occupancy Benchmark",
                "publication_year": 2024,
                "is_retracted": False,
                "authorships": [{"author": {"display_name": "Elena Vance"}}],
                "primary_location": {"source": {"display_name": "IEEE TMC"}, "is_oa": True},
                "best_oa_location": {"pdf_url": "https://oa.example.org/csi-oa-2024.pdf", "is_oa": True, "license": "cc-by"},
            },
        )
    )
    mock.get("https://api.openalex.org/works").mock(
        return_value=httpx.Response(
            200,
            json={
                "meta": {"count": 2, "next_cursor": None},
                "results": [
                    {
                        "id": "https://openalex.org/W2001",
                        "doi": "https://doi.org/10.1000/ambig-1",
                        "display_name": "Ambiguous CSI Survey",
                        "publication_year": 2022,
                        "is_retracted": None,
                        "authorships": [{"author": {"display_name": "A. One"}}],
                    },
                    {
                        "id": "https://openalex.org/W2002",
                        "doi": "https://doi.org/10.1000/ambig-2",
                        "display_name": "Ambiguous CSI Survey",
                        "publication_year": 2023,
                        "is_retracted": None,
                        "authorships": [{"author": {"display_name": "B. Two"}}],
                    },
                ],
            },
        )
    )

    # Crossref endpoints including retracted notice
    mock.get(f"https://api.crossref.org/works/{quote(target_doi, safe='')}").mock(
        return_value=httpx.Response(
            200,
            json={
                "message": {
                    "DOI": target_doi,
                    "title": ["Device-Free Wi-Fi Occupancy Benchmark"],
                    "issued": {"date-parts": [[2024]]},
                    "container-title": ["IEEE Transactions on Mobile Computing"],
                }
            },
        )
    )
    mock.get(f"https://api.crossref.org/works/{quote(ret_doi, safe='')}").mock(
        return_value=httpx.Response(
            200,
            json={
                "message": {
                    "DOI": ret_doi,
                    "title": ["Flawed CSI Corridor Claims"],
                    "issued": {"date-parts": [[2021]]},
                    "update-to": [{"type": "retraction", "label": "Retraction Notice"}],
                }
            },
        )
    )
    mock.get(f"https://api.crossref.org/works/{quote(paywall_doi, safe='')}").mock(
        return_value=httpx.Response(
            200,
            json={
                "message": {
                    "DOI": paywall_doi,
                    "title": ["Closed Publisher CSI Monograph"],
                    "issued": {"date-parts": [[2023]]},
                    "link": [{"URL": "https://publisher.example.org/closed.pdf", "content-type": "application/pdf"}],
                }
            },
        )
    )
    mock.get("https://api.crossref.org/works").mock(
        return_value=httpx.Response(200, json={"message": {"total-results": 0, "items": []}})
    )

    # Semantic Scholar endpoints
    mock.get("https://api.semanticscholar.org/graph/v1/paper/search").mock(
        return_value=httpx.Response(200, json={"total": 0, "data": []})
    )
    mock.get(f"https://api.semanticscholar.org/graph/v1/paper/DOI:{quote(target_doi, safe='')}").mock(
        return_value=httpx.Response(
            200,
            json={
                "paperId": "s2-target",
                "externalIds": {"DOI": target_doi},
                "title": "Device-Free Wi-Fi Occupancy Benchmark",
                "year": 2024,
            },
        )
    )
    mock.get(f"https://api.semanticscholar.org/graph/v1/paper/DOI:{quote(ret_doi, safe='')}").mock(
        return_value=httpx.Response(404, json={})
    )
    mock.get(f"https://api.semanticscholar.org/graph/v1/paper/DOI:{quote(paywall_doi, safe='')}").mock(
        return_value=httpx.Response(404, json={})
    )

    # arXiv & Unpaywall
    mock.get("https://export.arxiv.org/api/query").mock(return_value=httpx.Response(200, text=_ARXIV_ATOM))
    mock.get(f"https://api.unpaywall.org/v2/{quote(target_doi, safe='')}").mock(
        return_value=httpx.Response(
            200,
            json={
                "is_oa": True,
                "oa_locations": [
                    {
                        "url_for_pdf": "https://oa.example.org/csi-oa-2024.pdf",
                        "license": "cc-by",
                        "version": "publishedVersion",
                    }
                ],
            },
        )
    )
    mock.get(f"https://api.unpaywall.org/v2/{quote(paywall_doi, safe='')}").mock(
        return_value=httpx.Response(200, json={"is_oa": False, "oa_locations": []})
    )

    # PDF downloads
    mock.get("https://oa.example.org/csi-oa-2024.pdf").mock(
        return_value=httpx.Response(200, headers={"Content-Type": "application/pdf"}, content=valid_pdf)
    )
    mock.get("https://publisher.example.org/closed.pdf").mock(
        return_value=httpx.Response(403, content=b"Subscription Required")
    )


def test_m2_end_to_end_discovery_screening_retraction_and_acquisition(tmp_path: Path) -> None:
    valid_pdf = build_synthetic_pdf_bytes()
    pdf_sha = sha256_bytes(valid_pdf)
    settings = Settings(
        data_root=tmp_path / "projects",
        unpaywall_email="research@example.org",
    )
    proj_svc = ProjectService(settings, repo_root=tmp_path)
    proj_svc.create_project(
        slug="m2-vault",
        display_name="M2 Vault",
        objective="Wi-Fi CSI occupancy literature acquisition",
        selected_papers=[
            {"doi": "https://doi.org/10.1000/CSI-OA-2024"},
            {"title": "Ambiguous CSI Survey"},
            {"doi": "10.1000/csi-retracted-2021"},
            {"doi": "10.1000/csi-paywalled-2023"},
        ],
    )
    run_svc = RunService(settings, repo_root=tmp_path)
    run = run_svc.enqueue_run("m2-vault")

    with respx.mock(assert_all_called=False) as mock:
        _mock_academic_network(mock, valid_pdf)

        with httpx.Client(follow_redirects=False) as shared_http:
            paper_svc = PaperService(
                settings,
                repo_root=tmp_path,
                http_client=shared_http,
                download_client=shared_http,
                dns_resolver=lambda _h, _p: ["93.184.216.34"],
            )
            token_value = "test-only-local-boot-val"  # noqa: S105
            app = create_app(settings, bootstrap_token=token_value, repo_root=tmp_path)
            app.state.paper_service = paper_svc
            client = TestClient(app)

            boot = client.post(
                "/api/v1/auth/bootstrap",
                json={"bootstrap_token": token_value},
                headers={"Host": "127.0.0.1:8765", "Origin": "http://127.0.0.1:8765"},
            )
            assert boot.status_code == 200
            csrf = boot.json()["csrf_token"]
            hdrs = {
                "Host": "127.0.0.1:8765",
                "Origin": "http://127.0.0.1:8765",
                "X-CSRF-Token": csrf,
            }

            disc = client.post(
                "/api/v1/projects/m2-vault/papers/discover",
                json={"queries": ["wifi subcarrier phase calibration"]},
                headers=hdrs,
            )
            assert disc.status_code == 200, disc.text
            disc_data = disc.json()
            assert disc_data["ambiguous_selected_count"] == 1
            assert disc_data["resolved_selected_count"] >= 3

            listed = client.get("/api/v1/projects/m2-vault/papers", headers={"Host": "127.0.0.1:8765"})
            assert listed.status_code == 200
            papers_by_doi = {p["normalized_doi"]: p for p in listed.json()["items"] if p["normalized_doi"]}
            papers_all = listed.json()["items"]

            oa_paper = papers_by_doi["10.1000/csi-oa-2024"]
            assert oa_paper["retraction_status"] == "verified_clean"
            assert oa_paper["user_selected"] is True

            ret_paper = papers_by_doi["10.1000/csi-retracted-2021"]
            assert ret_paper["retraction_status"] == "retracted"
            assert ret_paper["status"] == "retracted_excluded"

            # Pinning or resetting a retracted paper without override reason MUST be rejected
            bad_pin = client.patch(
                f"/api/v1/projects/m2-vault/papers/{ret_paper['paper_id']}",
                json={"user_selected": True, "status": "included"},
                headers=hdrs,
            )
            assert bad_pin.status_code == 422
            assert bad_pin.json()["code"] == "retracted_override_reason_required"

            bad_reset = client.patch(
                f"/api/v1/projects/m2-vault/papers/{ret_paper['paper_id']}",
                json={"status": "discovered"},
                headers=hdrs,
            )
            assert bad_reset.status_code == 422
            assert bad_reset.json()["code"] == "retracted_override_reason_required"

            bad_sel_only = client.patch(
                f"/api/v1/projects/m2-vault/papers/{ret_paper['paper_id']}",
                json={"user_selected": True},
                headers=hdrs,
            )
            assert bad_sel_only.status_code == 422
            assert bad_sel_only.json()["code"] == "retracted_override_reason_required"

            bad_ret_acq = client.post(
                f"/api/v1/projects/m2-vault/papers/{ret_paper['paper_id']}/acquire",
                json={"run_id": run.run_id},
                headers=hdrs,
            )
            assert bad_ret_acq.status_code == 422
            assert bad_ret_acq.json()["code"] == "retracted_paper_excluded"

            bad_ret_upload = client.post(
                f"/api/v1/projects/m2-vault/papers/{ret_paper['paper_id']}/upload-pdf",
                files={"file": ("retracted.pdf", valid_pdf, "application/pdf")},
                headers=hdrs,
            )
            assert bad_ret_upload.status_code == 422
            assert bad_ret_upload.json()["code"] == "retracted_paper_excluded"

            # Explicit override reason succeeds cleanly
            ok_pin = client.patch(
                f"/api/v1/projects/m2-vault/papers/{ret_paper['paper_id']}",
                json={"user_selected": True, "retraction_override_reason": "Historical error case study in Related Work"},
                headers=hdrs,
            )
            assert ok_pin.status_code == 200
            assert ok_pin.json()["status"] == "retracted_pinned"

            # Resolve ambiguous paper to candidate 0 (sorted descending by year -> 2023 ambig-2)
            ambig_paper = next(p for p in papers_all if p["status"] == "ambiguous")
            assert len(ambig_paper["ambiguity_candidates"]) == 2
            resolved = client.patch(
                f"/api/v1/projects/m2-vault/papers/{ambig_paper['paper_id']}",
                json={"selected_candidate_index": 0},
                headers=hdrs,
            )
            assert resolved.status_code == 200
            assert resolved.json()["status"] == "included"
            assert resolved.json()["normalized_doi"] == "10.1000/ambig-2"

            # Acquire lawful OA PDF & verify immutable streaming endpoint
            acq_ok = client.post(
                f"/api/v1/projects/m2-vault/papers/{oa_paper['paper_id']}/acquire",
                json={"run_id": run.run_id},
                headers=hdrs,
            )
            assert acq_ok.status_code == 200
            acq_data = acq_ok.json()
            assert acq_data["status"] == "acquired"
            src_id = acq_data["source"]["source_id"]
            assert acq_data["source"]["sha256"] == pdf_sha

            streamed = client.get(
                f"/api/v1/projects/m2-vault/sources/{src_id}/pdf",
                headers={"Host": "127.0.0.1:8765"},
            )
            assert streamed.status_code == 200
            assert streamed.headers["content-type"] == "application/pdf"
            assert sha256_bytes(streamed.content) == pdf_sha

            # Paywalled paper respects 403 and emits missing_selected_paper_waiver approval
            paywall_paper = papers_by_doi["10.1000/csi-paywalled-2023"]
            acq_pw = client.post(
                f"/api/v1/projects/m2-vault/papers/{paywall_paper['paper_id']}/acquire",
                json={"run_id": run.run_id},
                headers=hdrs,
            )
            assert acq_pw.status_code == 200
            pw_data = acq_pw.json()
            assert pw_data["status"] == "paywalled_or_unavailable"
            assert pw_data["requires_waiver"] is True
            assert pw_data["approval_id"] is not None

            # Reject disguised HTML uploaded as PDF, then attach genuine local PDF
            bad_upload = client.post(
                f"/api/v1/projects/m2-vault/papers/{paywall_paper['paper_id']}/upload-pdf",
                files={"file": ("paywall.pdf", b"<html>nope</html>", "application/pdf")},
                headers=hdrs,
            )
            assert bad_upload.status_code == 422

            # Uploading exact duplicate bytes already owned by oa_paper cleanly fails 409 Conflict
            dup_upload = client.post(
                f"/api/v1/projects/m2-vault/papers/{paywall_paper['paper_id']}/upload-pdf",
                files={"file": ("dup.pdf", valid_pdf, "application/pdf")},
                headers=hdrs,
            )
            assert dup_upload.status_code == 409

            doc = pymupdf.open()  # type: ignore[no-untyped-call]
            page = doc.new_page()
            page.insert_textbox(pymupdf.Rect(56, 56, 556, 736), "Author Accepted Preprint: Closed Publisher CSI Monograph")  # type: ignore[no-untyped-call]
            local_pdf = bytes(doc.tobytes())  # type: ignore[no-untyped-call]
            doc.close()  # type: ignore[no-untyped-call]

            ok_upload = client.post(
                f"/api/v1/projects/m2-vault/papers/{paywall_paper['paper_id']}/upload-pdf",
                files={"file": ("author-preprint.pdf", local_pdf, "application/pdf")},
                headers=hdrs,
            )
            assert ok_upload.status_code == 201
            assert ok_upload.json()["access_status"] == "local_user_supplied"
