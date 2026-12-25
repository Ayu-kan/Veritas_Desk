from __future__ import annotations

import hashlib
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote_plus, urlparse

import httpx
from bs4 import BeautifulSoup

from app.config import settings

logger = logging.getLogger(__name__)

DOI_RE = re.compile(r"\b(10\.\d{4,9}/[^\s\"'<>]+)", re.IGNORECASE)
ARXIV_RE = re.compile(r"(?:arxiv\.org/(?:abs|pdf)/|arxiv:\s*)(\d{4}\.\d{4,5}(?:v\d+)?)", re.IGNORECASE)
ARXIV_BARE_RE = re.compile(r"^(\d{4}\.\d{4,5}(?:v\d+)?)$")


@dataclass
class CheckResult:
    source_name: str
    passed: bool
    matched_fields: list[str]
    details: str
    evidence_url: str | None = None


@dataclass
class VerifiedPaperResult:
    identifier: str
    identifier_type: str
    title: str
    authors: list[str]
    year: int | None
    venue: str | None
    publisher: str | None
    published_date: str | None
    cited_references_count: int | None
    cited_references: list[str]
    source_status: str
    source_status_reason: str
    google_scholar_url: str
    checks: list[CheckResult] = field(default_factory=list)


def detect_identifier(raw: str) -> tuple[str, str]:
    text = raw.strip()
    if m := DOI_RE.search(text):
        return m.group(1).rstrip(".,;"), "doi"
    if m := ARXIV_RE.search(text):
        return m.group(1), "arxiv"
    if m := ARXIV_BARE_RE.match(text):
        return m.group(1), "arxiv"
    if text.startswith(("http://", "https://")):
        return text, "url"
    return text, "url"


def extract_identifier_from_pdf_bytes(data: bytes) -> tuple[str | None, str | None, str]:
    """Scan PDF bytes with regex for DOI or arXiv ID and compute SHA-256 (no heavy PDF deps)."""
    sha = hashlib.sha256(data).hexdigest()
    sample = data[:400_000].decode("latin-1", errors="ignore")
    if m := DOI_RE.search(sample):
        return m.group(1).rstrip(".,;"), "doi", sha
    if m := ARXIV_RE.search(sample):
        return m.group(1), "arxiv", sha
    return None, None, sha


def make_google_scholar_url(title_or_id: str) -> str:
    return f"https://scholar.google.com/scholar?q={quote_plus(title_or_id[:200])}"


def _field_match_list(
    expected_title: str | None,
    expected_authors: list[str],
    expected_year: int | None,
    expected_venue: str | None,
    found_title: str,
    found_authors: list[str],
    found_year: int | None,
    found_venue: str | None,
) -> list[str]:
    matched: list[str] = []
    if found_title:
        if not expected_title or expected_title.lower()[:25] in found_title.lower() or found_title.lower()[:25] in expected_title.lower():
            matched.append("title")
    if found_authors:
        if not expected_authors or any(
            ea.lower().split()[-1] in " ".join(found_authors).lower() for ea in expected_authors if ea.strip()
        ):
            matched.append("authors")
    if found_year and (not expected_year or found_year == expected_year):
        matched.append("year")
    if found_venue and (not expected_venue or expected_venue.lower() in found_venue.lower()):
        matched.append("venue")
    return matched


# Deterministic offline records for reproducible tests & zero-key local development.
OFFLINE_RECORDS: dict[str, dict[str, Any]] = {
    "10.1038/s41586-020-2649-2": {
        "title": "Array programming with NumPy",
        "authors": ["Charles R. Harris", "K. Jarrod Millman", "Stéfan J. van der Walt"],
        "year": 2020,
        "venue": "Nature",
        "publisher": "Springer Nature",
        "published_date": "2020-09-16",
        "cited_references_count": 44,
        "cited_references": ["10.1109/MCSE.2011.37", "10.1038/nmeth.2837"],
        "status": "peer_reviewed",
        "sources": {
            "crossref": "https://api.crossref.org/works/10.1038/s41586-020-2649-2",
            "openalex": "https://api.openalex.org/works/doi:10.1038/s41586-020-2649-2",
            "semantic_scholar": "https://www.semanticscholar.org/paper/array-programming-numpy",
            "pubmed": "https://pubmed.ncbi.nlm.nih.gov/32939066/",
        },
    },
    "1706.03762": {
        "title": "Attention Is All You Need",
        "authors": ["Ashish Vaswani", "Noam Shazeer", "Niki Parmar", "Jakob Uszkoreit"],
        "year": 2017,
        "venue": "arXiv (cs.CL)",
        "publisher": "arXiv",
        "published_date": "2017-06-12",
        "cited_references_count": 40,
        "cited_references": ["10.48550/arXiv.1409.0473", "10.48550/arXiv.1607.06450"],
        "status": "preprint",
        "sources": {
            "arxiv": "https://arxiv.org/abs/1706.03762",
            "openalex": "https://api.openalex.org/works/search?q=Attention+Is+All+You+Need",
            "semantic_scholar": "https://www.semanticscholar.org/paper/attention-is-all-you-need",
        },
    },
    "10.1016/s0140-6736(97)11096-0": {
        "title": "RETRACTED: Ileal-lymphoid-nodular hyperplasia, non-specific colitis, and pervasive developmental disorder in children",
        "authors": ["A. J. Wakefield"],
        "year": 1998,
        "venue": "The Lancet",
        "publisher": "Elsevier",
        "published_date": "1998-02-28",
        "cited_references_count": 12,
        "cited_references": [],
        "status": "retracted",
        "sources": {
            "crossref": "https://api.crossref.org/works/10.1016/s0140-6736(97)11096-0",
            "openalex": "https://api.openalex.org/works/doi:10.1016/s0140-6736(97)11096-0",
            "pubmed": "https://pubmed.ncbi.nlm.nih.gov/9500320/",
        },
    },
    "10.1000/corrected-example": {
        "title": "Sample Study With Published Erratum",
        "authors": ["R. Alvarez", "M. Singh"],
        "year": 2023,
        "venue": "Journal of Reproducible Methods",
        "publisher": "Open Science Press",
        "published_date": "2023-05-10",
        "cited_references_count": 21,
        "cited_references": ["10.1038/s41586-020-2649-2"],
        "status": "corrected",
        "sources": {
            "crossref": "https://api.crossref.org/works/10.1000/corrected-example",
            "openalex": "https://api.openalex.org/works/doi:10.1000/corrected-example",
        },
    },
}


async def _check_crossref(
    client: httpx.AsyncClient,
    identifier: str,
    id_type: str,
) -> tuple[CheckResult, dict[str, Any]]:
    try:
        if id_type == "doi":
            resp = await client.get(f"https://api.crossref.org/works/{quote_plus(identifier)}")
            if resp.status_code == 404:
                return CheckResult("crossref", False, [], "DOI not found in Crossref."), {}
            resp.raise_for_status()
            msg = resp.json()["message"]
        else:
            resp = await client.get("https://api.crossref.org/works", params={"query": identifier, "rows": 1})
            resp.raise_for_status()
            items = resp.json().get("message", {}).get("items", [])
            if not items:
                return CheckResult("crossref", False, [], "No matching Crossref work found."), {}
            msg = items[0]

        title = (msg.get("title") or [""])[0]
        authors = [f"{a.get('given', '')} {a.get('family', '')}".strip() for a in msg.get("author", [])[:8]]
        year_parts = (msg.get("issued") or {}).get("date-parts", [[None]])
        year = year_parts[0][0] if year_parts and year_parts[0] else None
        venue = (msg.get("container-title") or [None])[0]
        publisher = msg.get("publisher")
        ref_count = msg.get("references-count")
        refs = [r.get("DOI") for r in (msg.get("reference") or [])[:10] if r.get("DOI")]
        updates = msg.get("update-to") or []
        relation = msg.get("relation") or {}

        status = "peer_reviewed" if msg.get("type") in {"journal-article", "proceedings-article"} else "preprint"
        if any("retract" in str(u.get("type", "")).lower() for u in updates) or "is-retracted-by" in relation or "retracted" in title.lower():
            status = "retracted"
        elif any("correct" in str(u.get("type", "")).lower() or "erratum" in str(u.get("type", "")).lower() for u in updates):
            status = "corrected"

        url = msg.get("URL") or f"https://doi.org/{msg.get('DOI', identifier)}"
        return (
            CheckResult("crossref", True, [f for f in ("title", "authors", "year", "venue") if locals().get(f)], f"Matched Crossref record ({status}).", url),
            {
                "title": title,
                "authors": [a for a in authors if a],
                "year": year,
                "venue": venue,
                "publisher": publisher,
                "cited_references_count": ref_count,
                "cited_references": refs,
                "status": status,
            },
        )
    except Exception as exc:
        logger.warning("Crossref check failed: %s", exc)
        return CheckResult("crossref", False, [], f"Crossref lookup error: {type(exc).__name__}."), {}


async def _check_openalex(client: httpx.AsyncClient, identifier: str, id_type: str) -> tuple[CheckResult, dict[str, Any]]:
    try:
        if id_type == "doi":
            resp = await client.get(f"https://api.openalex.org/works/https://doi.org/{identifier}")
            if resp.status_code == 404:
                return CheckResult("openalex", False, [], "DOI not found in OpenAlex."), {}
            resp.raise_for_status()
            item = resp.json()
        else:
            resp = await client.get("https://api.openalex.org/works", params={"search": identifier, "per-page": 1})
            resp.raise_for_status()
            results = resp.json().get("results", [])
            if not results:
                return CheckResult("openalex", False, [], "No matching work found in OpenAlex."), {}
            item = results[0]

        is_retracted = bool(item.get("is_retracted"))
        work_type = item.get("type") or ""
        authors = [a.get("author", {}).get("display_name", "") for a in item.get("authorships", [])[:8]]
        venue = ((item.get("primary_location") or {}).get("source") or {}).get("display_name")
        status = "retracted" if is_retracted else ("preprint" if work_type == "preprint" else "peer_reviewed")
        return (
            CheckResult(
                "openalex",
                True,
                ["title", "authors", "year"] + (["venue"] if venue else []),
                f"Matched OpenAlex work (retracted={is_retracted}, type={work_type}).",
                item.get("id") or item.get("doi"),
            ),
            {
                "title": item.get("title") or "",
                "authors": [a for a in authors if a],
                "year": item.get("publication_year"),
                "venue": venue,
                "published_date": item.get("publication_date"),
                "cited_references_count": item.get("referenced_works_count"),
                "status": status,
            },
        )
    except Exception as exc:
        logger.warning("OpenAlex check failed: %s", exc)
        return CheckResult("openalex", False, [], f"OpenAlex lookup error: {type(exc).__name__}."), {}


async def _check_semantic_scholar(client: httpx.AsyncClient, identifier: str, id_type: str) -> CheckResult:
    headers = {"x-api-key": settings.semantic_scholar_api_key} if settings.semantic_scholar_api_key else {}
    fields = "title,authors,year,venue,url,referenceCount"
    try:
        if id_type in {"doi", "arxiv"}:
            prefix = "DOI" if id_type == "doi" else "ARXIV"
            resp = await client.get(
                f"https://api.semanticscholar.org/graph/v1/paper/{prefix}:{quote_plus(identifier)}",
                params={"fields": fields},
                headers=headers,
            )
            if resp.status_code == 404:
                return CheckResult("semantic_scholar", False, [], "Record not found in Semantic Scholar.")
            resp.raise_for_status()
            data = resp.json()
        else:
            resp = await client.get(
                "https://api.semanticscholar.org/graph/v1/paper/search",
                params={"query": identifier, "limit": 1, "fields": fields},
                headers=headers,
            )
            resp.raise_for_status()
            hits = resp.json().get("data", [])
            if not hits:
                return CheckResult("semantic_scholar", False, [], "No match found in Semantic Scholar.")
            data = hits[0]

        matched = [k for k in ("title", "authors", "year", "venue") if data.get(k)]
        return CheckResult(
            "semantic_scholar",
            True,
            matched,
            f"Matched Semantic Scholar paper (references={data.get('referenceCount', 'n/a')}).",
            data.get("url"),
        )
    except Exception as exc:
        logger.warning("Semantic Scholar check failed: %s", exc)
        return CheckResult("semantic_scholar", False, [], f"Semantic Scholar lookup error: {type(exc).__name__}.")


async def _check_arxiv(client: httpx.AsyncClient, identifier: str, id_type: str) -> tuple[CheckResult, dict[str, Any]]:
    try:
        params = {"id_list": identifier} if id_type == "arxiv" else {"search_query": f"all:{identifier}", "max_results": 1}
        resp = await client.get("https://export.arxiv.org/api/query", params=params)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        ns = {"a": "http://www.w3.org/2005/Atom"}
        entry = root.find("a:entry", ns)
        if entry is None:
            return CheckResult("arxiv", False, [], "No matching arXiv entry found."), {}
        title_el = entry.find("a:title", ns)
        pub_el = entry.find("a:published", ns)
        id_el = entry.find("a:id", ns)
        title = re.sub(r"\s+", " ", (title_el.text or "")).strip() if title_el is not None else ""
        if not title:
            return CheckResult("arxiv", False, [], "Empty arXiv response."), {}
        authors = [
            (a.find("a:name", ns).text or "").strip()
            for a in entry.findall("a:author", ns)
            if a.find("a:name", ns) is not None
        ]
        published_date = (pub_el.text or "")[:10] if pub_el is not None else None
        year = int(published_date[:4]) if published_date and published_date[:4].isdigit() else None
        return (
            CheckResult(
                "arxiv",
                True,
                ["title", "authors", "year"],
                "Matched arXiv preprint record (not peer-reviewed on arXiv itself).",
                id_el.text if id_el is not None else f"https://arxiv.org/abs/{identifier}",
            ),
            {
                "title": title,
                "authors": authors[:8],
                "year": year,
                "venue": "arXiv",
                "publisher": "arXiv",
                "published_date": published_date,
                "status": "preprint",
            },
        )
    except Exception as exc:
        logger.warning("arXiv check failed: %s", exc)
        return CheckResult("arxiv", False, [], f"arXiv lookup error: {type(exc).__name__}."), {}


async def _check_pubmed(client: httpx.AsyncClient, identifier: str) -> CheckResult:
    try:
        resp = await client.get(
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi",
            params={"db": "pubmed", "term": identifier, "retmode": "json", "retmax": 1},
        )
        resp.raise_for_status()
        id_list = resp.json().get("esearchresult", {}).get("idlist", [])
        if not id_list:
            return CheckResult("pubmed", False, [], "No matching PubMed record found.")
        pmid = id_list[0]
        return CheckResult(
            "pubmed",
            True,
            ["identifier"],
            f"Matched PubMed index entry PMID:{pmid}.",
            f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
        )
    except Exception as exc:
        logger.warning("PubMed check failed: %s", exc)
        return CheckResult("pubmed", False, [], f"PubMed lookup error: {type(exc).__name__}.")


async def _check_article_metadata(client: httpx.AsyncClient, url: str) -> tuple[CheckResult, dict[str, Any]]:
    try:
        resp = await client.get(url, follow_redirects=True)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        title = soup.title.string.strip() if soup.title and soup.title.string else ""
        publisher_meta = soup.find("meta", attrs={"property": "og:site_name"}) or soup.find("meta", attrs={"name": "publisher"})
        author_meta = soup.find("meta", attrs={"name": "author"}) or soup.find("meta", attrs={"name": "citation_author"})
        date_meta = soup.find("meta", attrs={"property": "article:published_time"}) or soup.find("meta", attrs={"name": "citation_publication_date"})
        ext_links = [a["href"] for a in soup.find_all("a", href=True) if a["href"].startswith(("http://", "https://")) and urlparse(a["href"]).netloc != urlparse(url).netloc]
        matched = []
        if publisher_meta and publisher_meta.get("content"):
            matched.append("publisher")
        if author_meta and author_meta.get("content"):
            matched.append("author")
        if date_meta and date_meta.get("content"):
            matched.append("date")
        if ext_links:
            matched.append("cited_references")
        return (
            CheckResult(
                "article_metadata",
                bool(matched),
                matched,
                f"Checked HTML metadata: found {', '.join(matched) if matched else 'none'} and {len(ext_links)} external link(s).",
                url,
            ),
            {
                "title": title,
                "authors": [str(author_meta["content"])] if author_meta and author_meta.get("content") else [],
                "publisher": str(publisher_meta["content"]) if publisher_meta and publisher_meta.get("content") else urlparse(url).netloc,
                "published_date": str(date_meta["content"])[:10] if date_meta and date_meta.get("content") else None,
                "cited_references_count": len(ext_links),
                "cited_references": ext_links[:10],
            },
        )
    except Exception as exc:
        return CheckResult("article_metadata", False, [], f"Could not fetch URL metadata: {type(exc).__name__}."), {}


async def verify_paper(
    raw_query: str,
    expected_title: str | None = None,
    expected_authors: list[str] | None = None,
    expected_year: int | None = None,
    expected_venue: str | None = None,
    use_live: bool | None = None,
) -> VerifiedPaperResult:
    identifier, id_type = detect_identifier(raw_query)
    live = settings.live_providers_enabled if use_live is None else use_live
    authors_in = expected_authors or []

    checks: list[CheckResult] = []
    meta: dict[str, Any] = {}
    status = "not_found"

    # Offline / deterministic lookup first when live mode is disabled.
    key = identifier.lower()
    if not live:
        rec = OFFLINE_RECORDS.get(key)
        if not rec:
            for k, candidate in OFFLINE_RECORDS.items():
                if identifier.lower() in candidate["title"].lower():
                    rec = candidate
                    identifier = k
                    id_type = "arxiv" if ARXIV_BARE_RE.match(k) else "doi"
                    break
        if rec:
            matched = _field_match_list(
                expected_title, authors_in, expected_year, expected_venue,
                rec["title"], rec["authors"], rec["year"], rec["venue"],
            )
            for source_name in ("crossref", "openalex", "semantic_scholar", "arxiv", "pubmed"):
                url = rec["sources"].get(source_name)
                if url:
                    checks.append(
                        CheckResult(
                            source_name=source_name,
                            passed=True,
                            matched_fields=matched,
                            details=f"Matched {rec['status'].replace('_', ' ')} record in {source_name} (offline fixture).",
                            evidence_url=url,
                        )
                    )
                else:
                    checks.append(
                        CheckResult(
                            source_name=source_name,
                            passed=False,
                            matched_fields=[],
                            details=f"Not indexed in {source_name} (offline fixture).",
                        )
                    )
            return VerifiedPaperResult(
                identifier=identifier,
                identifier_type=id_type,
                title=rec["title"],
                authors=rec["authors"],
                year=rec["year"],
                venue=rec["venue"],
                publisher=rec.get("publisher"),
                published_date=rec.get("published_date"),
                cited_references_count=rec.get("cited_references_count"),
                cited_references=rec.get("cited_references", []),
                source_status=rec["status"],
                source_status_reason=f"Matched {sum(1 for c in checks if c.passed)} scholarly source(s). Status: {rec['status']}.",
                google_scholar_url=make_google_scholar_url(rec["title"]),
                checks=checks,
            )

        for source_name in ("crossref", "openalex", "semantic_scholar", "arxiv", "pubmed"):
            checks.append(
                CheckResult(source_name, False, [], f"No match in {source_name} (live external APIs are disabled; enable LIVE_PROVIDERS_ENABLED=true).")
            )
        return VerifiedPaperResult(
            identifier=identifier,
            identifier_type=id_type,
            title=expected_title or identifier,
            authors=authors_in,
            year=expected_year,
            venue=expected_venue,
            publisher=None,
            published_date=None,
            cited_references_count=None,
            cited_references=[],
            source_status="not_found",
            source_status_reason="No matching record found in offline fixtures. Enable live providers to query external APIs.",
            google_scholar_url=make_google_scholar_url(expected_title or identifier),
            checks=checks,
        )

    # Live mode: check all scholarly sources and article metadata if URL.
    async with httpx.AsyncClient(timeout=settings.provider_timeout_seconds) as client:
        cr_check, cr_meta = await _check_crossref(client, identifier, id_type)
        checks.append(cr_check)
        if cr_meta:
            meta.update(cr_meta)

        oa_check, oa_meta = await _check_openalex(client, identifier, id_type)
        checks.append(oa_check)
        for k, v in oa_meta.items():
            if v and not meta.get(k):
                meta[k] = v
        if oa_meta.get("status") == "retracted":
            meta["status"] = "retracted"

        checks.append(await _check_semantic_scholar(client, identifier, id_type))

        ar_check, ar_meta = await _check_arxiv(client, identifier, id_type)
        checks.append(ar_check)
        if ar_meta and not meta.get("title"):
            meta.update(ar_meta)

        checks.append(await _check_pubmed(client, identifier))

        if id_type == "url":
            art_check, art_meta = await _check_article_metadata(client, identifier)
            checks.append(art_check)
            for k, v in art_meta.items():
                if v and not meta.get(k):
                    meta[k] = v

    passed_count = sum(1 for c in checks if c.passed)
    if meta.get("status"):
        status = meta["status"]
    elif passed_count > 0:
        status = "preprint" if id_type == "arxiv" else "peer_reviewed"
    else:
        status = "not_found"

    title = meta.get("title") or expected_title or identifier
    return VerifiedPaperResult(
        identifier=identifier,
        identifier_type=id_type,
        title=title[:512],
        authors=meta.get("authors") or authors_in,
        year=meta.get("year") or expected_year,
        venue=meta.get("venue") or expected_venue,
        publisher=meta.get("publisher"),
        published_date=meta.get("published_date"),
        cited_references_count=meta.get("cited_references_count"),
        cited_references=meta.get("cited_references") or [],
        source_status=status,
        source_status_reason=(
            f"Matched {passed_count} of {len(checks)} checked source(s). Status determined by published verification rules."
            if passed_count > 0
            else "No scholarly source matched the provided identifier or metadata."
        ),
        google_scholar_url=make_google_scholar_url(title),
        checks=checks,
    )
