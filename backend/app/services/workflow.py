from __future__ import annotations

import time
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models import Claim, Evidence, ResearchReport, SearchHistory, Source
from app.services.engine import (
    assess_source_quality,
    classify_stance,
    cosine_similarity,
    decompose_query,
    embed_text,
    extract_best_excerpt,
    extract_claims,
    hybrid_score,
    keyword_score,
    rerank_score,
)
from app.services.search import (
    RawSource,
    canonicalize_url,
    content_hash,
    extract_domain,
    normalize_query,
    search_providers,
)


@dataclass
class ResearchState:
    query: str
    normalized_query: str = ""
    claims: list[str] = field(default_factory=list)
    sub_queries: list[str] = field(default_factory=list)
    raw_sources: list[RawSource] = field(default_factory=list)
    providers_used: list[str] = field(default_factory=list)
    estimated_cost_usd: float = 0.0
    retry_count: int = 0
    trace: list[dict] = field(default_factory=list)


def _upsert_source(db: Session, raw: RawSource) -> Source:
    canon = canonicalize_url(raw.url)
    existing = db.query(Source).filter(Source.canonical_url == canon).first()
    if existing:
        return existing

    domain = extract_domain(canon)
    quality, reasons = assess_source_quality(raw.source_type, domain, raw.published_at)
    embedding = embed_text(f"{raw.title} {raw.snippet} {raw.content}")
    source = Source(
        title=raw.title[:512],
        url=raw.url[:1024],
        canonical_url=canon[:1024],
        domain=domain[:255],
        provider=raw.provider[:64],
        source_type=raw.source_type[:64],
        published_at=raw.published_at,
        authors=raw.authors,
        snippet=raw.snippet,
        content=raw.content,
        content_hash=content_hash(raw.content or raw.snippet or raw.title),
        quality_score=quality,
        quality_reasons=reasons,
        embedding=embedding,
    )
    db.add(source)
    db.flush()
    return source


def _verdict_from_evidence(items: list[Evidence]) -> tuple[str, float, str, str | None]:
    sup = [e for e in items if e.stance == "SUPPORTS"]
    ref = [e for e in items if e.stance == "REFUTES"]

    if not sup and not ref:
        return (
            "NOT_ENOUGH_INFO",
            0.25,
            "Retrieved sources do not provide sufficient direct evidence to verify or refute this claim.",
            "Insufficient direct evidence retrieved; manual verification recommended.",
        )

    sup_weight = sum(e.rerank_score for e in sup)
    ref_weight = sum(e.rerank_score for e in ref)
    total = sup_weight + ref_weight or 1.0

    if sup and ref:
        ratio = abs(sup_weight - ref_weight) / total
        if ratio < 0.35:
            return (
                "MIXED",
                round(0.45 + 0.25 * (1.0 - ratio), 2),
                f"Evidence is mixed: {len(sup)} supporting and {len(ref)} contradicting source(s) were matched.",
                "Direct contradiction detected across retrieved sources.",
            )
        verdict = "SUPPORTS" if sup_weight > ref_weight else "REFUTES"
        return (
            verdict,
            round(min(0.92, 0.50 + 0.42 * ratio), 2),
            f"Weighted evidence leans {verdict} ({len(sup)} supporting, {len(ref)} contradicting), though dissent exists.",
            "Contradicting evidence is present and shown alongside supporting sources.",
        )

    if sup:
        conf = round(min(0.94, 0.55 + 0.12 * len(sup) + 0.2 * (sup_weight / len(sup))), 2)
        return (
            "SUPPORTS",
            conf,
            f"Supported by {len(sup)} retrieved source(s) with no direct contradictions found.",
            None if len(sup) >= 2 else "Only one supporting source matched; corroborate independently.",
        )

    conf = round(min(0.94, 0.55 + 0.12 * len(ref) + 0.2 * (ref_weight / len(ref))), 2)
    return (
        "REFUTES",
        conf,
        f"Refuted by {len(ref)} retrieved source(s) with no direct supporting evidence found.",
        None if len(ref) >= 2 else "Only one contradicting source matched; corroborate independently.",
    )


async def run_research_workflow(
    db: Session,
    query: str,
    providers: list[str] | None = None,
    max_sources: int = 8,
    use_live: bool | None = None,
    owner_id: int | None = None,
) -> ResearchReport:
    """Execute the multi-node verification workflow (plan -> search -> match -> reflect -> report)."""
    started = time.perf_counter()
    state = ResearchState(query=query, normalized_query=normalize_query(query))

    # Node 1: Research Planning & Claim Extraction
    state.claims = extract_claims(state.normalized_query)
    state.sub_queries = decompose_query(state.normalized_query, state.claims)
    state.trace.append({"node": "plan", "claims": len(state.claims), "sub_queries": len(state.sub_queries)})

    # Node 2: Parallel Multi-Provider Search
    sources, used, cost = await search_providers(
        state.normalized_query, providers=providers, max_sources=max_sources, use_live=use_live
    )
    state.raw_sources = sources
    state.providers_used = used
    state.estimated_cost_usd += cost
    state.trace.append({"node": "search", "sources_found": len(sources), "providers": used})

    # Node 3: Self-Reflection & Retrieval Retry (once if coverage is thin)
    if len(state.raw_sources) < 2 and state.sub_queries:
        state.retry_count = 1
        retry_query = " ".join(state.normalized_query.split()[:4])
        extra, extra_used, extra_cost = await search_providers(
            retry_query, providers=providers, max_sources=max_sources, use_live=use_live
        )
        known_urls = {canonicalize_url(s.url) for s in state.raw_sources}
        for src in extra:
            if canonicalize_url(src.url) not in known_urls:
                state.raw_sources.append(src)
                known_urls.add(canonicalize_url(src.url))
        state.providers_used = sorted(set(state.providers_used) | set(extra_used))
        state.estimated_cost_usd += extra_cost
        state.trace.append({"node": "retry_search", "added_sources": len(state.raw_sources) - len(sources)})

    # Node 4: Persist & Deduplicate Sources
    persisted_sources = [_upsert_source(db, raw) for raw in state.raw_sources]
    state.trace.append({"node": "extract_and_persist", "unique_sources": len(persisted_sources)})

    # Node 5: Claim-Evidence Matching, Hybrid Retrieval & Contradiction Analysis
    report = ResearchReport(
        query=query,
        normalized_query=state.normalized_query,
        sub_queries=state.sub_queries,
        summary="",
        overall_verdict="NOT_ENOUGH_INFO",
        confidence=0.25,
        uncertainty_notes=[],
        contradiction_detected=False,
        retry_count=state.retry_count,
        latency_ms=0.0,
        estimated_cost_usd=round(state.estimated_cost_usd, 6),
        workflow_trace=[],
        providers_used=state.providers_used,
        owner_id=owner_id,
    )
    db.add(report)
    db.flush()

    citation_counter = 1
    source_citation_map: dict[int, str] = {}
    claim_verdicts: list[tuple[str, float]] = []
    uncertainty_notes: list[str] = []
    contradiction_detected = False

    for claim_text in state.claims:
        claim_emb = embed_text(claim_text)
        scored_candidates: list[tuple[float, float, float, float, Source, str]] = []
        for src in persisted_sources:
            doc_text = f"{src.title} {src.snippet} {src.content}"
            v_score = round(cosine_similarity(claim_emb, src.embedding), 4)
            k_score = keyword_score(claim_text, doc_text)
            h_score = hybrid_score(v_score, k_score)
            excerpt = extract_best_excerpt(claim_text, src.content or src.snippet)
            r_score = rerank_score(h_score, src.quality_score, claim_text, excerpt)
            if k_score >= 0.15 and r_score >= 0.28:
                scored_candidates.append((r_score, h_score, v_score, k_score, src, excerpt))

        scored_candidates.sort(key=lambda item: item[0], reverse=True)
        top_candidates = scored_candidates[:5]

        claim = Claim(
            report_id=report.id,
            text=claim_text,
            verdict="NOT_ENOUGH_INFO",
            confidence=0.25,
            rationale="",
        )
        db.add(claim)
        db.flush()

        evidence_items: list[Evidence] = []
        for r_score, h_score, v_score, k_score, src, excerpt in top_candidates:
            if src.id not in source_citation_map:
                source_citation_map[src.id] = f"[{citation_counter}]"
                citation_counter += 1
            stance = classify_stance(claim_text, excerpt, h_score)
            ev = Evidence(
                claim_id=claim.id,
                source_id=src.id,
                stance=stance,
                excerpt=excerpt,
                vector_score=v_score,
                keyword_score=k_score,
                hybrid_score=h_score,
                rerank_score=r_score,
                citation_label=source_citation_map[src.id],
            )
            db.add(ev)
            evidence_items.append(ev)
            if any("outdated" in reason.lower() for reason in src.quality_reasons):
                uncertainty_notes.append(f"Source {source_citation_map[src.id]} ({src.title}) may be outdated ({src.published_at}).")

        verdict, conf, rationale, note = _verdict_from_evidence(evidence_items)
        claim.verdict = verdict
        claim.confidence = conf
        claim.rationale = rationale
        claim.uncertainty_note = note
        claim_verdicts.append((verdict, conf))
        if verdict == "MIXED" or (note and "contradict" in note.lower()):
            contradiction_detected = True
        if note:
            uncertainty_notes.append(note)

    # Node 6: Aggregate Citation-Grounded Summary & Self-Reflection
    verdict_set = {v for v, _ in claim_verdicts}
    if not verdict_set or verdict_set == {"NOT_ENOUGH_INFO"}:
        overall_verdict = "NOT_ENOUGH_INFO"
    elif contradiction_detected or ("SUPPORTS" in verdict_set and "REFUTES" in verdict_set) or "MIXED" in verdict_set:
        overall_verdict = "MIXED"
    elif "SUPPORTS" in verdict_set:
        overall_verdict = "SUPPORTS"
    else:
        overall_verdict = "REFUTES"

    avg_conf = round(sum(c for _, c in claim_verdicts) / max(1, len(claim_verdicts)), 2)
    citations_str = " ".join(source_citation_map.values()) or "none"
    summary_parts = [
        f"Overall assessment: {overall_verdict.replace('_', ' ')} (confidence {int(avg_conf * 100)}%).",
        f"Analyzed {len(state.claims)} claim(s) against {len(persisted_sources)} deduplicated source(s) from {', '.join(state.providers_used)}.",
        f"Traceable citations: {citations_str}.",
    ]
    if contradiction_detected:
        summary_parts.append("Conflicting evidence was detected between sources; review both columns below.")
    if not source_citation_map:
        summary_parts.append("Insufficient directly relevant evidence was found; no factual claim is asserted.")

    report.summary = " ".join(summary_parts)
    report.overall_verdict = overall_verdict
    report.confidence = avg_conf
    report.contradiction_detected = contradiction_detected
    report.uncertainty_notes = list(dict.fromkeys(uncertainty_notes))
    report.latency_ms = round((time.perf_counter() - started) * 1000, 2)
    state.trace.append({"node": "synthesize_report", "overall_verdict": overall_verdict, "citations": len(source_citation_map)})
    report.workflow_trace = state.trace

    db.add(
        SearchHistory(
            query=query,
            report_id=report.id,
            user_id=owner_id,
            verdict=overall_verdict,
        )
    )
    db.commit()
    db.refresh(report)
    return report
