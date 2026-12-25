from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import RuleVersion

INITIAL_RULES = {
    "verification": [
        {
            "slug": "verify-identifier",
            "title": "Identifier & metadata matching",
            "text": "Every submission accepts a DOI, arXiv ID, URL, or PDF. We check title, authors, year, and venue against Crossref, OpenAlex, Semantic Scholar, arXiv, and PubMed, and always include a manual Google Scholar link.",
        },
        {
            "slug": "verify-status-labels",
            "title": "Source status labels",
            "text": "Peer-reviewed means matched to a journal or conference record without retraction notices. Preprint means hosted on a preprint server such as arXiv. Retracted or Corrected means an update notice was found. Unverified means an upload has not yet passed Step 1. Not found means no scholarly source matched.",
        },
        {
            "slug": "verify-meaning",
            "title": "What 'Source verified' means",
            "text": "Source verified means the bibliographic record is genuine. It does not mean the paper's findings are scientifically proven or free of error.",
        },
    ],
    "ranking": [
        {
            "slug": "ranking-chronological",
            "title": "No secret weighting or paid results",
            "text": "Lists are ordered strictly by date (newest first) or direct text match. There are no hidden user scores, secret source weights, or paid/promoted placements.",
        },
        {
            "slug": "ranking-separation",
            "title": "Votes never change source status",
            "text": "Source status, community relevance votes, and user discussions are always displayed separately. Community votes can never change a paper's source status.",
        },
    ],
    "moderation": [
        {
            "slug": "mod-spam-abuse",
            "title": "No spam, harassment, or fabricated citations",
            "text": "Moderators may hide comments or reviews that contain spam, harassment, personal attacks, or knowingly fabricated links. Every action must cite a published rule and include a written reason.",
        },
        {
            "slug": "mod-invalid-proof",
            "title": "Unverifiable or misleading upload proof",
            "text": "Uploads missing a checkable source link or linking to an unrelated work may be disputed by users and marked Unverified by a moderator under this rule.",
        },
        {
            "slug": "mod-public-log",
            "title": "Public logging & appeals",
            "text": "Every moderator action is appended to the public Moderation Log with its rule and reason. Affected users can submit an appeal, which is reviewed and logged publicly.",
        },
    ],
    "anti_abuse": [
        {
            "slug": "abuse-controls",
            "title": "Account & vote integrity",
            "text": "Email verification is required before uploading, reviewing, commenting, or disputing. Each user may submit only one review and one proof vote per paper. API rate limits throttle repeated submissions per IP and user account.",
        },
    ],
    "ai_disclosure": [
        {
            "slug": "ai-none-in-mvp",
            "title": "Where AI is used",
            "text": "No generative AI or LLM is used to judge, summarize, or rank papers in this version. All Step 1 verification checks use deterministic rule-based matching against scholarly APIs and HTML/PDF metadata.",
        },
    ],
    "privacy": [
        {
            "slug": "privacy-minimal",
            "title": "Data we collect & what stays private",
            "text": "We store your display name, email address (for login and verification only), salted password hash, and the public papers/reviews/comments you submit. Email addresses and password hashes are never published or returned by public API endpoints.",
        },
    ],
}


def seed_rules_if_empty(db: Session) -> None:
    if db.query(RuleVersion).count() > 0:
        return
    db.add(
        RuleVersion(
            version="1.0",
            published_at="2026-12-25",
            summary="Initial published rules covering verification, chronological ranking, moderation, anti-abuse, AI disclosure, and privacy.",
            rules=INITIAL_RULES,
        )
    )
    db.commit()
