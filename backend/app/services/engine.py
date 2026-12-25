from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from datetime import datetime, timezone

from app.config import settings

STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with", "by", "from",
    "is", "are", "was", "were", "be", "been", "being", "that", "this", "these", "those", "it", "its",
    "as", "do", "does", "did", "can", "could", "will", "would", "should", "may", "might", "have", "has",
    "had", "not", "no", "about", "into", "over", "after", "than", "then", "also", "very", "more", "most",
}

REFUTE_MARKERS = (
    "false:", "refute", "refutes", "contradict", "contradicts", "disprove", "cannot", "no evidence",
    "rejects", "outdated", "myth", "debunk", "incorrect", "unlikely", "understates", "fewer",
    "not always", "rarely", "mixed", "elevates", "does not prevent", "does not significantly reduce",
    "do not alter",
)

SUPPORT_MARKERS = (
    "confirm", "confirms", "consistent", "consistently", "associated with", "unequivocal",
    "demonstrate", "demonstrates", "effective", "lower risk", "reduced risk", "declined sharply",
    "compete favorably", "support", "supports", "proven", "evidence shows", "does not increase cardiovascular mortality",
)


def tokenize(text: str) -> list[str]:
    return [tok for tok in re.findall(r"[a-z0-9]{2,}", text.lower()) if tok not in STOPWORDS]


def extract_claims(query: str) -> list[str]:
    """Split compound questions/statements into clean atomic claims."""
    cleaned = re.sub(r"\s+", " ", query.strip())
    if not cleaned:
        return []
    # Only split on sentence boundaries / semicolons / 'while' so noun lists ("a, b, and c") stay intact.
    parts = re.split(r"(?:[;?!]+|\.\s+|\bwhile\b)", cleaned)
    claims: list[str] = []
    for part in parts:
        p = part.strip(" ,.")
        if len(p.split()) >= 3:
            claims.append(p)
    return claims[:4] or [cleaned]


def decompose_query(query: str, claims: list[str]) -> list[str]:
    sub_queries = [query.strip()]
    for claim in claims:
        if claim.lower() != query.strip().lower():
            sub_queries.append(claim)
    if len(sub_queries) == 1:
        sub_queries.append(f"{query.strip()} evidence contradicting studies")
    return sub_queries[:5]


def embed_text(text: str, dim: int | None = None) -> list[float]:
    """Deterministic hashed-token L2-normalized vector (drop-in fallback for Sentence Transformers)."""
    size = dim or settings.embedding_dim
    vec = [0.0] * size
    tokens = tokenize(text)
    if not tokens:
        return vec
    for tok in tokens:
        digest = hashlib.blake2b(tok.encode("utf-8"), digest_size=8).digest()
        idx = int.from_bytes(digest[:4], "little") % size
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vec[idx] += sign
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [round(v / norm, 6) for v in vec]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


def keyword_score(query: str, document: str) -> float:
    q_tokens = tokenize(query)
    if not q_tokens:
        return 0.0
    d_tokens = tokenize(document)
    if not d_tokens:
        return 0.0
    counts = Counter(d_tokens)
    hits = sum(1.0 for t in set(q_tokens) if counts[t] > 0)
    tf_boost = sum(min(counts[t], 3) / 3.0 for t in set(q_tokens) if counts[t] > 0)
    score = 0.65 * (hits / len(set(q_tokens))) + 0.35 * (tf_boost / len(set(q_tokens)))
    return round(min(1.0, score), 4)


def hybrid_score(vec_score: float, kw_score: float, alpha: float = 0.45) -> float:
    return round(alpha * vec_score + (1.0 - alpha) * kw_score, 4)


def rerank_score(hyb_score: float, quality: float, claim_text: str, excerpt: str) -> float:
    overlap = keyword_score(claim_text, excerpt)
    score = 0.50 * hyb_score + 0.25 * quality + 0.25 * overlap
    return round(min(1.0, score), 4)


def assess_source_quality(source_type: str, domain: str, published_at: str | None) -> tuple[float, list[str]]:
    score = 0.5
    reasons: list[str] = []

    if source_type == "academic":
        score += 0.28
        reasons.append("Peer-reviewed or academic index metadata")
    elif source_type == "fact_check":
        score += 0.25
        reasons.append("Structured fact-check review source")
    elif source_type == "institutional":
        score += 0.26
        reasons.append("Recognized institutional publication")
    else:
        reasons.append("General web source")

    if any(domain.endswith(tld) for tld in (".gov", ".edu", ".int", "ipcc.ch", "openalex.org", "crossref.org", "semanticscholar.org")):
        score += 0.12
        reasons.append("Authoritative domain")

    if published_at:
        try:
            year = int(published_at[:4])
            current_year = datetime.now(timezone.utc).year
            if current_year - year <= 3:
                score += 0.08
                reasons.append("Recent publication")
            elif current_year - year >= 8:
                score -= 0.18
                reasons.append("Potentially outdated publication date")
        except ValueError:
            pass
    else:
        score -= 0.05
        reasons.append("Missing publication date")

    return round(max(0.05, min(0.99, score)), 2), reasons


def extract_best_excerpt(claim_text: str, content: str) -> str:
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", content) if s.strip()]
    if not sentences:
        return content[:300]
    ranked = sorted(sentences, key=lambda s: keyword_score(claim_text, s), reverse=True)
    return ranked[0][:380]


def classify_stance(claim_text: str, excerpt: str, relevance: float) -> str:
    if relevance < 0.22:
        return "NOT_ENOUGH_INFO"
    lower = excerpt.lower()
    refute_hits = sum(1 for marker in REFUTE_MARKERS if marker in lower)
    support_hits = sum(1 for marker in SUPPORT_MARKERS if marker in lower)

    # Negation alignment: if a source explicitly rejects the claimed mechanism/effect.
    claim_lower = claim_text.lower()
    if any(tok in lower for tok in ("false:", "do not alter", "cannot alter", "does not prevent", "does not significantly reduce", "rejects the claim")):
        if not any(neg in claim_lower for neg in ("not ", "never ", "false")):
            refute_hits += 3
        else:
            support_hits += 2

    if refute_hits > support_hits and refute_hits > 0:
        return "REFUTES"
    if support_hits > refute_hits and support_hits > 0:
        return "SUPPORTS"
    if relevance >= 0.45:
        return "SUPPORTS" if refute_hits == 0 else "REFUTES"
    return "NOT_ENOUGH_INFO"
