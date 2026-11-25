"""SSRF-safe, redirect-validated, content-checked lawful academic downloader."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urljoin, urlsplit

import httpx
import pymupdf
from bs4 import BeautifulSoup

from aether.academic.clients import sanitize_provider_error
from aether.domain.errors import SecurityBoundaryError, ValidationError
from aether.domain.ids import sha256_bytes

ResolverFn = Callable[[str, int], list[str]]

_CGNAT_NET = ipaddress.IPv4Network("100.64.0.0/10")
_NAT64_NETS = (
    ipaddress.IPv6Network("64:ff9b::/96"),
    ipaddress.IPv6Network("64:ff9b:1::/48"),
)
_FORBIDDEN_HOST_SUFFIXES = (".local", ".internal", ".localhost", ".arpa", ".home")
_MAX_REDIRECTS = 5


def _validate_ip_address(raw_ip: str) -> None:
    if "%" in raw_ip:
        raise SecurityBoundaryError(f"Scoped/zone IP addresses are forbidden: {raw_ip}", code="ssrf_blocked")
    try:
        ip = ipaddress.ip_address(raw_ip)
    except ValueError as exc:
        raise SecurityBoundaryError(f"Unparseable IP address '{raw_ip}'", code="ssrf_blocked") from exc

    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        _validate_ip_address(str(ip.ipv4_mapped))
        return

    if (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
        or not ip.is_global
    ):
        raise SecurityBoundaryError(f"Non-public IP address blocked by SSRF guard: {raw_ip}", code="ssrf_blocked")

    if isinstance(ip, ipaddress.IPv4Address) and ip in _CGNAT_NET:
        raise SecurityBoundaryError(f"Carrier-grade NAT IP blocked by SSRF guard: {raw_ip}", code="ssrf_blocked")
    if isinstance(ip, ipaddress.IPv6Address) and any(ip in net for net in _NAT64_NETS):
        raise SecurityBoundaryError(f"NAT64 IP blocked by SSRF guard: {raw_ip}", code="ssrf_blocked")


def _default_dns_resolver(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise ValidationError(f"DNS resolution failed for host '{host}'", code="dns_resolution_failed") from exc
    ips: list[str] = []
    for _family, _kind, _proto, _canon, sockaddr in infos:
        if sockaddr:
            ips.append(str(sockaddr[0]))
    return list(dict.fromkeys(ips))


def validate_public_url(
    url: str,
    *,
    resolver: ResolverFn | None = None,
    allowed_schemes: frozenset[str] = frozenset({"https"}),
) -> str:
    """Validate URL syntax, public HTTPS scheme/port, no credentials, and public DNS/IPs."""
    raw = url.strip()
    if not raw or len(raw) > 2048 or any(ord(ch) < 32 or ch.isspace() for ch in raw):
        raise SecurityBoundaryError("Malformed or empty URL rejected", code="ssrf_blocked")

    parsed = urlsplit(raw)
    scheme = parsed.scheme.lower()
    if scheme not in allowed_schemes:
        raise SecurityBoundaryError(f"URL scheme '{scheme}' is not permitted", code="ssrf_blocked")
    if parsed.username is not None or parsed.password is not None:
        raise SecurityBoundaryError("Credentials inside URLs are forbidden", code="ssrf_blocked")

    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or host == "localhost" or any(host.endswith(suf) for suf in _FORBIDDEN_HOST_SUFFIXES):
        raise SecurityBoundaryError(f"Forbidden internal hostname '{host}'", code="ssrf_blocked")

    try:
        parsed_port = parsed.port
    except ValueError as exc:
        raise SecurityBoundaryError("Malformed or out-of-range port in URL", code="ssrf_blocked") from exc

    port = parsed_port if parsed_port is not None else 443
    if scheme == "https" and port != 443:
        raise SecurityBoundaryError(f"Non-standard HTTPS port {port} blocked", code="ssrf_blocked")

    # Literal IP address check first
    try:
        ipaddress.ip_address(host.split("%")[0])
    except ValueError:
        pass
    else:
        _validate_ip_address(host)
        return raw

    resolve_fn = resolver or _default_dns_resolver
    resolved_ips = resolve_fn(host, port)
    if not resolved_ips:
        raise SecurityBoundaryError(f"Host '{host}' resolved to zero addresses", code="ssrf_blocked")
    for ip_str in resolved_ips:
        _validate_ip_address(ip_str)
    return raw


@dataclass(frozen=True)
class DownloadOutcome:
    final_url: str
    kind: Literal["pdf", "html", "paywalled_no_access", "rejected"]
    data: bytes
    sha256: str | None
    content_type: str | None
    page_count: int = 0
    extracted_pdf_links: tuple[str, ...] = ()
    public_text: str | None = None
    reason: str = ""


def _validate_connected_peer(
    response: httpx.Response,
    *,
    allow_missing_stream: bool = False,
) -> None:
    """Fail-closed verification of underlying OS socket peer IP on live network streams."""
    stream = response.extensions.get("network_stream")
    if stream is None:
        if allow_missing_stream:
            return
        raise SecurityBoundaryError("Live network stream lacked socket peer metadata", code="ssrf_blocked")
    if not hasattr(stream, "get_extra_info"):
        raise SecurityBoundaryError("Live network stream lacks peer inspection support", code="ssrf_blocked")
    sock = stream.get_extra_info("socket")
    if sock is None or not hasattr(sock, "getpeername"):
        raise SecurityBoundaryError("Live network stream did not expose socket peer", code="ssrf_blocked")
    try:
        peer = sock.getpeername()
    except OSError as exc:
        raise SecurityBoundaryError("Failed to inspect socket peer IP for SSRF check", code="ssrf_blocked") from exc
    if not isinstance(peer, tuple) or not peer:
        raise SecurityBoundaryError("Invalid socket peer address", code="ssrf_blocked")
    _validate_ip_address(str(peer[0]))


def validate_pdf_bytes(raw: bytes) -> tuple[int, str]:
    """Ensure bytes represent a genuine non-empty PDF, rejecting disguised HTML or corrupt payloads."""
    if not raw:
        raise ValidationError("Empty PDF payload", code="invalid_pdf")
    head = raw[:1024].lstrip()
    lower_head = head[:32].lower()
    if lower_head.startswith((b"<!doctype", b"<html", b"<head", b"<script", b"<?xml")):
        raise ValidationError("HTML/XML landing payload disguised as PDF rejected", code="disguised_html_not_pdf")
    if b"%PDF-" not in head:
        raise ValidationError("Missing %PDF- header", code="invalid_pdf")
    try:
        doc = pymupdf.open(stream=raw, filetype="pdf")  # type: ignore[no-untyped-call]
        page_count = int(doc.page_count)
        doc.close()  # type: ignore[no-untyped-call]
    except Exception as exc:
        raise ValidationError(f"PyMuPDF could not open acquired PDF: {exc}", code="invalid_pdf") from exc
    if page_count < 1:
        raise ValidationError("PDF has zero pages", code="invalid_pdf")
    return page_count, sha256_bytes(raw)


def extract_pdf_links_from_html(html_text: str, *, base_url: str) -> tuple[str, ...]:
    """Extract candidate OA PDF links and citation_pdf_url meta tags cleanly from public HTML."""
    soup = BeautifulSoup(html_text, "html.parser")
    found: list[str] = []
    for meta in soup.find_all("meta", attrs={"name": "citation_pdf_url"}):
        content = meta.get("content")
        if isinstance(content, str) and content.strip():
            found.append(urljoin(base_url, content.strip()))
    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        lower = href.lower()
        text = anchor.get_text(" ", strip=True).lower()
        if ".pdf" in lower or "/pdf/" in lower or ("pdf" in text and href.startswith(("http", "/"))):
            found.append(urljoin(base_url, href))
    deduped = list(dict.fromkeys(found))
    return tuple(deduped[:10])


def extract_public_html_text(html_text: str) -> str:
    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe", "svg"]):
        tag.decompose()
    lines = [" ".join(line.split()) for line in soup.get_text("\n").splitlines()]
    cleaned = "\n".join(line for line in lines if line)
    return cleaned[:100_000]


class DownloadBroker:
    """Lawful, zero-credential, SSRF-guarded academic artifact downloader."""

    def __init__(
        self,
        *,
        max_bytes: int = 50 * 1024 * 1024,
        timeout_seconds: float = 30.0,
        client: httpx.Client | None = None,
        resolver: ResolverFn | None = None,
    ) -> None:
        self.max_bytes = max_bytes
        self.timeout_seconds = timeout_seconds
        self._client = client
        self._resolver = resolver

    def _stream_get(self, url: str) -> tuple[str, int, dict[str, str], bytes]:
        current = validate_public_url(url, resolver=self._resolver)
        own_client = self._client is None
        client = self._client or httpx.Client(
            timeout=self.timeout_seconds,
            trust_env=False,
            follow_redirects=False,
            headers={
                "User-Agent": "AETHER-Local-Research/0.1 (lawful-open-access-client)",
                "Accept": "application/pdf, text/html;q=0.8",
            },
        )
        try:
            for hop in range(_MAX_REDIRECTS + 1):
                with client.stream("GET", current) as resp:
                    _validate_connected_peer(resp, allow_missing_stream=(self._client is not None))
                    if resp.status_code in {301, 302, 303, 307, 308}:
                        location = resp.headers.get("location")
                        if not location:
                            raise ValidationError("Redirect missing Location header", code="invalid_redirect")
                        if hop >= _MAX_REDIRECTS:
                            raise ValidationError("Exceeded maximum redirect hops (5)", code="too_many_redirects")
                        next_url = urljoin(current, location.strip())
                        current = validate_public_url(next_url, resolver=self._resolver)
                        continue

                    headers_lower = {k.lower(): v for k, v in resp.headers.items()}
                    if resp.status_code in {401, 402, 403, 451}:
                        return current, resp.status_code, headers_lower, b""

                    if resp.status_code >= 400:
                        raise ValidationError(
                            f"HTTP {resp.status_code} while fetching source",
                            code="http_fetch_failed",
                        )

                    declared_len = headers_lower.get("content-length")
                    if declared_len and declared_len.isdigit() and int(declared_len) > self.max_bytes:
                        raise ValidationError(
                            f"Remote payload exceeds max size limit ({self.max_bytes} bytes)",
                            code="download_too_large",
                        )

                    buf = bytearray()
                    for chunk in resp.iter_bytes(chunk_size=65536):
                        if len(buf) + len(chunk) > self.max_bytes:
                            raise ValidationError(
                                f"Streamed download exceeded max size limit ({self.max_bytes} bytes)",
                                code="download_too_large",
                            )
                        buf.extend(chunk)
                    return current, resp.status_code, headers_lower, bytes(buf)
            raise ValidationError("Exceeded redirect limit", code="too_many_redirects")
        except httpx.HTTPError as exc:
            raise ValidationError(
                f"Network error fetching source: {sanitize_provider_error(str(exc))}",
                code="network_error",
            ) from exc
        finally:
            if own_client:
                client.close()

    def download_pdf(self, url: str) -> DownloadOutcome:
        final_url, status_code, headers, raw = self._stream_get(url)
        ctype = headers.get("content-type")
        if status_code in {401, 402, 403, 451}:
            return DownloadOutcome(
                final_url=final_url,
                kind="paywalled_no_access",
                data=b"",
                sha256=None,
                content_type=ctype,
                reason=f"Access restricted (HTTP {status_code}); paywall/login is never bypassed.",
            )
        if ctype and "text/html" in ctype.lower():
            html_text = raw.decode("utf-8", errors="replace")
            links = extract_pdf_links_from_html(html_text, base_url=final_url)
            return DownloadOutcome(
                final_url=final_url,
                kind="rejected",
                data=b"",
                sha256=None,
                content_type=ctype,
                extracted_pdf_links=links,
                reason="Server returned text/html instead of application/pdf; rejecting disguised PDF.",
            )
        page_count, digest = validate_pdf_bytes(raw)
        return DownloadOutcome(
            final_url=final_url,
            kind="pdf",
            data=raw,
            sha256=digest,
            content_type=ctype or "application/pdf",
            page_count=page_count,
            reason="Validated PDF stream and cryptographic SHA-256 digest.",
        )

    def download_public_html(self, url: str) -> DownloadOutcome:
        final_url, status_code, headers, raw = self._stream_get(url)
        ctype = headers.get("content-type")
        if status_code in {401, 402, 403, 451}:
            return DownloadOutcome(
                final_url=final_url,
                kind="paywalled_no_access",
                data=b"",
                sha256=None,
                content_type=ctype,
                reason=f"Access restricted (HTTP {status_code}); paywall/login is never bypassed.",
            )
        html_text = raw.decode("utf-8", errors="replace")
        links = extract_pdf_links_from_html(html_text, base_url=final_url)
        public_text = extract_public_html_text(html_text)
        return DownloadOutcome(
            final_url=final_url,
            kind="html",
            data=raw,
            sha256=sha256_bytes(raw),
            content_type=ctype or "text/html",
            extracted_pdf_links=links,
            public_text=public_text,
            reason="Public HTML landing page parsed safely without scripts.",
        )
