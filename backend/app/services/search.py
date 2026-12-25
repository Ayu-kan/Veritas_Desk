from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from app.config import settings

logger = logging.getLogger(__name__)

TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "fbclid", "gclid"}


@dataclass
class RawSource:
    title: str
    url: str
    provider: str
    snippet: str
    content: str
    source_type: str = "web"
    published_at: str | None = None
    authors: list[str] = field(default_factory=list)


def normalize_query(query: str) -> str:
    return re.sub(r"\s+", " ", query.strip())


def canonicalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/") or "/"
    query_pairs = [(k, v) for k, v in parse_qsl(parsed.query) if k.lower() not in TRACKING_PARAMS]
    return urlunparse((scheme, netloc, path, "", urlencode(sorted(query_pairs)), ""))


def extract_domain(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def clean_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text


def content_hash(text: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def extract_webpage_content(html: str) -> tuple[str, str, str | None]:
    """Extract (title, cleaned body text, published_at) from raw HTML."""
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "aside"]):
        tag.decompose()
    title = clean_text(soup.title.string) if soup.title and soup.title.string else "Untitled Source"
    published_at = None
    for meta_key in ("article:published_time", "date", "dc.date", "pubdate"):
        node = soup.find("meta", attrs={"property": meta_key}) or soup.find("meta", attrs={"name": meta_key})
        if node and node.get("content"):
            published_at = str(node["content"])[:32]
            break
    body = clean_text(soup.get_text(" ", strip=True))
    return title, body[:6000], published_at


def deduplicate_sources(sources: list[RawSource]) -> list[RawSource]:
    seen_urls: set[str] = set()
    seen_hashes: set[str] = set()
    result: list[RawSource] = []
    for src in sources:
        if not src.url:
            continue
        canon = canonicalize_url(src.url)
        digest = content_hash(src.content or src.snippet or src.title)
        if canon in seen_urls or digest in seen_hashes:
            continue
        seen_urls.add(canon)
        seen_hashes.add(digest)
        result.append(src)
    return result


# Curated local corpus for deterministic offline dev, demos, and automated tests.
CURATED_CORPUS: list[RawSource] = [
    RawSource(
        title="Effects of Coffee Consumption on Cardiovascular Outcomes: Meta-Analysis",
        url="https://api.openalex.org/works/W290001001",
        provider="openalex",
        source_type="academic",
        published_at="2024-03-14",
        authors=["M. Rivera", "K. Patel"],
        snippet="Moderate coffee intake (3-4 cups/day) is associated with a lower risk of cardiovascular mortality and type 2 diabetes.",
        content=(
            "A systematic review and meta-analysis of 36 prospective cohort studies found that moderate coffee consumption "
            "of 3 to 4 cups per day does not increase cardiovascular mortality and is associated with reduced risk of "
            "cardiovascular disease and type 2 diabetes. However, unfiltered coffee can raise LDL cholesterol slightly."
        ),
    ),
    RawSource(
        title="High-Dose Caffeine Intake and Short-Term Blood Pressure Spikes",
        url="https://api.semanticscholar.org/graph/v1/paper/S20230042",
        provider="semantic_scholar",
        source_type="academic",
        published_at="2023-11-02",
        authors=["L. Chen", "D. Okafor"],
        snippet="Acute caffeine intake above 400 mg/day temporarily elevates systolic blood pressure in non-habitual drinkers.",
        content=(
            "Clinical crossover trials report that acute high-dose caffeine consumption can cause short-term increases in "
            "systolic blood pressure and anxiety, particularly among individuals who do not consume coffee regularly. "
            "This contradicts claims that coffee has zero cardiovascular effect at any dose."
        ),
    ),
    RawSource(
        title="IPCC AR6 Synthesis Report: Human Influence on Global Warming",
        url="https://www.ipcc.ch/report/ar6/syr/",
        provider="web",
        source_type="institutional",
        published_at="2023-03-20",
        authors=["IPCC"],
        snippet="It is unequivocal that human influence has warmed the atmosphere, ocean and land.",
        content=(
            "Human activities, principally through emissions of greenhouse gases, have unequivocally caused global warming, "
            "with global surface temperature reaching 1.1 C above 1850-1900 in 2011-2020. Widespread and rapid changes "
            "in the atmosphere, ocean, cryosphere and biosphere have occurred."
        ),
    ),
    RawSource(
        title="Fact Check: Do mRNA Vaccines Alter Human DNA?",
        url="https://toolbox.google.com/factcheck/explorer/mrna-dna",
        provider="google_fact_check",
        source_type="fact_check",
        published_at="2024-01-18",
        authors=["Reuters Fact Check"],
        snippet="False: mRNA vaccines do not enter the cell nucleus and cannot alter human DNA.",
        content=(
            "Multiple fact-checking organizations and molecular biology reviews confirm that mRNA vaccines do not alter "
            "human DNA. Messenger RNA remains in the cytoplasm to instruct cells to produce a harmless spike protein and "
            "is rapidly broken down by the body after translation."
        ),
    ),
    RawSource(
        title="Peer-Reviewed Review of mRNA Vaccine Safety and Immunogenicity",
        url="https://api.crossref.org/works/10.1056/mrna-safety-review",
        provider="crossref",
        source_type="academic",
        published_at="2024-05-09",
        authors=["A. Gomez", "H. Tanaka"],
        snippet="mRNA vaccines demonstrate strong protection against severe disease and no mechanism for genomic integration.",
        content=(
            "Large-scale pharmacovigilance studies show that mRNA vaccines are effective at preventing severe illness and "
            "hospitalization. Laboratory evidence consistently rejects the claim that mRNA vaccines alter human DNA, "
            "while noting rare, treatable cases of myocarditis in young males."
        ),
    ),
    RawSource(
        title="Solar Power Levelized Cost Trends 2010-2024",
        url="https://api.openalex.org/works/W290009911",
        provider="openalex",
        source_type="academic",
        published_at="2024-09-12",
        authors=["E. Novak"],
        snippet="Utility-scale solar PV costs fell over 80% since 2010, becoming cheaper than new coal in many regions.",
        content=(
            "Global energy agency datasets show utility-scale solar photovoltaic electricity costs declined sharply over "
            "the past decade and now compete favorably with new fossil fuel plants in high-irradiance regions. "
            "Grid storage and transmission upgrade costs remain important caveats for high-penetration systems."
        ),
    ),
    RawSource(
        title="Grid Integration Challenges and Total System Cost of Intermittent Renewables",
        url="https://api.crossref.org/works/10.1016/j.energy.2024.101",
        provider="crossref",
        source_type="academic",
        published_at="2024-06-22",
        authors=["R. Lindholm"],
        snippet="When backup storage and curtailment are included, total solar system costs can exceed raw LCOE estimates.",
        content=(
            "Energy system modeling warns that comparing raw levelized cost of solar alone against dispatchable power "
            "understates integration expenses. In low-sunlight northern latitudes, seasonal storage remains expensive, "
            "contradicting blanket claims that solar is always cheaper everywhere."
        ),
    ),
    RawSource(
        title="Archived 2012 Note on Solar Panel Payback Time",
        url="https://example-archive.org/solar-payback-2012",
        provider="web",
        source_type="web",
        published_at="2012-04-02",
        authors=["Legacy Energy Blog"],
        snippet="Outdated 2012 estimate claiming solar panels rarely recover manufacturing energy or cost.",
        content=(
            "In 2012, residential solar panel prices were high and payback periods exceeded 15 years in many markets. "
            "These historical figures are outdated relative to modern wafer efficiency and utility-scale deployment."
        ),
    ),
    RawSource(
        title="Randomized Controlled Trial of Vitamin C for Common Cold Prevention",
        url="https://api.semanticscholar.org/graph/v1/paper/S20220881",
        provider="semantic_scholar",
        source_type="academic",
        published_at="2022-08-19",
        authors=["S. Brooks", "T. Kim"],
        snippet="Regular vitamin C supplementation does not prevent colds in the general population, though it slightly reduces duration.",
        content=(
            "Meta-analysis of randomized controlled trials confirms that routine vitamin C supplementation does not "
            "significantly reduce the incidence of the common cold in the general population. It may shorten cold "
            "duration by roughly 8 percent in adults and benefits people exposed to extreme physical stress."
        ),
    ),
    RawSource(
        title="Remote Work Productivity: Mixed Findings Across Knowledge Teams",
        url="https://api.openalex.org/works/W290044510",
        provider="openalex",
        source_type="academic",
        published_at="2024-02-11",
        authors=["N. Alvarez"],
        snippet="Hybrid remote work sustains or modestly improves output in routine tasks while fully remote work can slow onboarding.",
        content=(
            "Survey and telemetry studies show hybrid work schedules often support high individual focus and retention, "
            "while other studies report reduced spontaneous collaboration and slower mentoring for new hires in fully "
            "remote teams. Overall productivity effects depend strongly on role and management practices."
        ),
    ),
    RawSource(
        title="Full Remote Work and Innovation Bottlenecks",
        url="https://api.semanticscholar.org/graph/v1/paper/S20240919",
        provider="semantic_scholar",
        source_type="academic",
        published_at="2024-04-04",
        authors=["J. Meyer"],
        snippet="Fully remote software teams exhibit fewer cross-team ideas than co-located or hybrid teams.",
        content=(
            "Analysis of patent filings and engineering collaboration graphs indicates fully remote teams produce fewer "
            "breakthrough cross-team ideas than hybrid or in-person teams, refuting claims that fully remote work always "
            "increases productivity and innovation across every organization."
        ),
    ),
]


def _search_curated(query: str, providers: list[str] | None = None) -> list[RawSource]:
    tokens = {t for t in re.findall(r"[a-z0-9]{3,}", query.lower()) if t not in {"the", "and", "for", "that", "with", "does", "are", "how", "what", "why"}}
    if not tokens:
        return []
    scored: list[tuple[int, RawSource]] = []
    allowed = set(providers) if providers else None
    for src in CURATED_CORPUS:
        if allowed and src.provider not in allowed:
            continue
        haystack = f"{src.title} {src.snippet} {src.content}".lower()
        hits = sum(1 for tok in tokens if tok in haystack)
        if hits > 0:
            scored.append((hits, src))
    scored.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in scored]


async def _fetch_google_fact_check(client: httpx.AsyncClient, query: str, limit: int) -> list[RawSource]:
    if not settings.google_fact_check_api_key:
        return []
    url = "https://factchecktools.googleapis.com/v1alpha1/claims:search"
    resp = await client.get(url, params={"query": query, "key": settings.google_fact_check_api_key, "pageSize": limit})
    resp.raise_for_status()
    items = resp.json().get("claims", [])
    results: list[RawSource] = []
    for item in items:
        for rev in item.get("claimReview", [])[:1]:
            results.append(
                RawSource(
                    title=rev.get("title") or item.get("text", "Fact Check"),
                    url=rev.get("url", ""),
                    provider="google_fact_check",
                    source_type="fact_check",
                    published_at=(rev.get("reviewDate") or "")[:10] or None,
                    authors=[rev.get("publisher", {}).get("name", "Fact Checker")],
                    snippet=f"{rev.get('textualRating', 'Rated')}: {item.get('text', '')}",
                    content=f"Claim: {item.get('text', '')}. Rating: {rev.get('textualRating', '')}. Review: {rev.get('title', '')}.",
                )
            )
    return results


async def _fetch_semantic_scholar(client: httpx.AsyncClient, query: str, limit: int) -> list[RawSource]:
    url = "https://api.semanticscholar.org/graph/v1/paper/search"
    headers = {"x-api-key": settings.semantic_scholar_api_key} if settings.semantic_scholar_api_key else {}
    resp = await client.get(
        url,
        params={"query": query, "limit": limit, "fields": "title,url,abstract,year,authors"},
        headers=headers,
    )
    resp.raise_for_status()
    results: list[RawSource] = []
    for paper in resp.json().get("data", []):
        abstract = clean_text(paper.get("abstract") or "")
        if not abstract:
            continue
        results.append(
            RawSource(
                title=clean_text(paper.get("title") or "Untitled Paper"),
                url=paper.get("url") or f"https://www.semanticscholar.org/search?q={query}",
                provider="semantic_scholar",
                source_type="academic",
                published_at=str(paper.get("year")) if paper.get("year") else None,
                authors=[a.get("name", "") for a in paper.get("authors", [])[:5] if a.get("name")],
                snippet=abstract[:280],
                content=abstract,
            )
        )
    return results


async def _fetch_crossref(client: httpx.AsyncClient, query: str, limit: int) -> list[RawSource]:
    url = "https://api.crossref.org/works"
    resp = await client.get(url, params={"query": query, "rows": limit})
    resp.raise_for_status()
    results: list[RawSource] = []
    for item in resp.json().get("message", {}).get("items", []):
        title_list = item.get("title") or []
        title = clean_text(title_list[0]) if title_list else "Crossref Work"
        abstract = clean_text(BeautifulSoup(item.get("abstract") or "", "html.parser").get_text(" ", strip=True))
        if not abstract:
            abstract = f"{title} published via Crossref metadata."
        year_parts = item.get("issued", {}).get("date-parts", [[None]])
        published = str(year_parts[0][0]) if year_parts and year_parts[0] and year_parts[0][0] else None
        authors = [f"{a.get('given', '')} {a.get('family', '')}".strip() for a in item.get("author", [])[:5]]
        results.append(
            RawSource(
                title=title,
                url=item.get("URL") or f"https://doi.org/{item.get('DOI', '')}",
                provider="crossref",
                source_type="academic",
                published_at=published,
                authors=[a for a in authors if a],
                snippet=abstract[:280],
                content=abstract,
            )
        )
    return results


async def _fetch_openalex(client: httpx.AsyncClient, query: str, limit: int) -> list[RawSource]:
    url = "https://api.openalex.org/works"
    resp = await client.get(url, params={"search": query, "per-page": limit})
    resp.raise_for_status()
    results: list[RawSource] = []
    for item in resp.json().get("results", []):
        title = clean_text(item.get("title") or "OpenAlex Work")
        inv = item.get("abstract_inverted_index") or {}
        if inv:
            pairs = sorted((pos, word) for word, positions in inv.items() for pos in positions)
            abstract = clean_text(" ".join(word for _, word in pairs))
        else:
            abstract = f"{title} indexed in OpenAlex."
        authors = [a.get("author", {}).get("display_name", "") for a in item.get("authorships", [])[:5]]
        results.append(
            RawSource(
                title=title,
                url=item.get("doi") or item.get("id") or "",
                provider="openalex",
                source_type="academic",
                published_at=(item.get("publication_date") or "")[:10] or None,
                authors=[a for a in authors if a],
                snippet=abstract[:280],
                content=abstract,
            )
        )
    return results


async def _fetch_web_search(client: httpx.AsyncClient, query: str, limit: int) -> list[RawSource]:
    if not settings.web_search_api_url:
        return []
    headers = {"Authorization": f"Bearer {settings.web_search_api_key}"} if settings.web_search_api_key else {}
    resp = await client.get(settings.web_search_api_url, params={"q": query, "limit": limit}, headers=headers)
    resp.raise_for_status()
    items = resp.json().get("results", [])
    return [
        RawSource(
            title=clean_text(i.get("title") or "Web Result"),
            url=i.get("url") or "",
            provider="web",
            source_type="web",
            published_at=i.get("published_at"),
            snippet=clean_text(i.get("snippet") or i.get("content") or "")[:280],
            content=clean_text(i.get("content") or i.get("snippet") or ""),
        )
        for i in items[:limit]
        if i.get("url")
    ]


PROVIDER_FETCHERS = {
    "google_fact_check": _fetch_google_fact_check,
    "semantic_scholar": _fetch_semantic_scholar,
    "crossref": _fetch_crossref,
    "openalex": _fetch_openalex,
    "web": _fetch_web_search,
}


async def search_providers(
    query: str,
    providers: list[str] | None = None,
    max_sources: int = 8,
    use_live: bool | None = None,
) -> tuple[list[RawSource], list[str], float]:
    """Return (deduplicated sources, providers_used, estimated_cost_usd)."""
    selected = providers or list(PROVIDER_FETCHERS.keys())
    live = settings.live_providers_enabled if use_live is None else use_live
    collected: list[RawSource] = []
    used: list[str] = []
    cost = 0.0

    if live:
        async with httpx.AsyncClient(timeout=settings.provider_timeout_seconds) as client:
            per_provider = max(2, max_sources // max(1, len(selected)))
            for name in selected:
                fetcher = PROVIDER_FETCHERS.get(name)
                if not fetcher:
                    continue
                try:
                    hits = await fetcher(client, query, per_provider)
                    if hits:
                        collected.extend(hits)
                        used.append(name)
                        cost += 0.0005 if name == "web" else 0.0001
                except Exception as exc:
                    logger.warning("Provider %s failed for query %r: %s", name, query, exc)

    # Always supplement from curated corpus when offline or live returned nothing.
    if not collected:
        fallback = _search_curated(query, providers=selected)
        collected.extend(fallback)
        used = sorted({src.provider for src in fallback}) or ["curated_offline"]

    deduped = deduplicate_sources(collected)[:max_sources]
    return deduped, used, round(cost, 6)
