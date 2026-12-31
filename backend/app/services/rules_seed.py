from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import RuleVersion

INITIAL_RULES_V1 = {
    "verification": [
        {
            "slug": "verify-identifier",
            "title": "Identifier & metadata matching",
            "text": "Every submission accepts a DOI, arXiv ID, URL, or PDF. We check title, authors, year, and venue against Crossref, OpenAlex, Semantic Scholar, arXiv, and PubMed, and always include a manual Google Scholar link.",
        },
        {
            "slug": "verify-meaning",
            "title": "What 'Source verified' means",
            "text": "Source verified means the bibliographic record is genuine. It does not mean the paper's findings are scientifically proven or free of error.",
        },
    ],
    "ranking": [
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
            "text": "Moderators may hide comments or reviews that violate published rules. Every action cites a rule and written reason.",
        },
    ],
    "ai_disclosure": [
        {
            "slug": "ai-none-in-mvp",
            "title": "Where AI is used",
            "text": "No generative AI or LLM is used to judge, summarize, or rank papers in this version.",
        },
    ],
    "privacy": [
        {
            "slug": "privacy-minimal",
            "title": "Data we collect & what stays private",
            "text": "Email addresses and password hashes are never published or returned by public API endpoints.",
        },
    ],
}

RULES_V2 = {
    "access_and_roles": [
        {
            "slug": "access-verified-2fa",
            "title": "Registered, verified, 2FA-protected access",
            "text": "Only registered, email-verified users with two-step verification turned on can use the application. Visitors see only the home, sign-up, login, rules, and privacy pages.",
        },
        {
            "slug": "access-roles",
            "title": "Least-privilege roles",
            "text": "Roles are User, Moderator, and Admin. Moderator and Admin accounts must use an authenticator app (TOTP), and every action they take is logged publicly.",
        },
    ],
    "registration_and_passwords": [
        {
            "slug": "reg-rules",
            "title": "One account per person & email verification",
            "text": "Sign-up requires a name, email, password, and acceptance of these rules. Verification links are single use and expire in 30 minutes. Disposable and banned emails are refused. Auth endpoints never reveal whether an email is already registered.",
        },
        {
            "slug": "password-policy",
            "title": "Argon2id passwords",
            "text": "Passwords must be at least 12 characters (64+ allowed including spaces) with no forced symbol rules. Common/leaked passwords are rejected. Stored only as salted Argon2id hashes.",
        },
    ],
    "two_step_and_sessions": [
        {
            "slug": "two-fa-required",
            "title": "Two-step verification & recovery codes",
            "text": "Every account requires an authenticator app (TOTP) or single-use emailed code (5-minute expiry). Ten one-time recovery codes are shown once at setup and stored hashed.",
        },
        {
            "slug": "sessions-policy",
            "title": "Sessions, lockout & password reset",
            "text": "After 5 failed logins, a bot check is required; repeated failures lock attempts for 15 minutes. HttpOnly SameSite session cookies expire after 30 minutes of inactivity or 7 days total. Password reset links are single use, expire in 15 minutes, revoke all sessions, and never bypass 2FA.",
        },
    ],
    "bot_protection": [
        {
            "slug": "bot-and-limits",
            "title": "Bot checks, rate limits & new-account limits",
            "text": "Bot checks (Cloudflare Turnstile when configured) run on sign-up, password reset, and suspicious logins. Rate limits apply by account, IP, and device. New accounts have lower posting limits for their first 7 days. Scraping and bulk account creation are prohibited.",
        },
    ],
    "data_security_and_privacy": [
        {
            "slug": "privacy-controls",
            "title": "Data security, export & deletion",
            "text": "Only data needed to run the service is collected and it is never sold. Inputs are validated, queries are parameterized, and uploaded proof PDFs are type- and size-checked. Logs never contain passwords or codes. Users can download or delete their data.",
        },
    ],
    "three_alert_rule": [
        {
            "slug": "alert-rule",
            "title": "Wrong information & the three-alert rule",
            "text": "A flag alone never creates an alert. Moderators check factual claims against reliable sources. Alert 1 = Warning. Alert 2 = Final warning. Alert 3 = Posting frozen and permanent suspension after the 7-day appeal window closes or a different moderator rejects the appeal. A protected fingerprint of a banned email is kept after deletion only to enforce the ban.",
        },
    ],
    "verification": INITIAL_RULES_V1["verification"],
    "ranking": INITIAL_RULES_V1["ranking"],
    "moderation": [
        {
            "slug": "mod-spam-abuse",
            "title": "Published-rule moderation",
            "text": "Every restriction cites a published rule, includes a written reason, is logged publicly, and can be appealed to a different moderator.",
        },
    ],
    "ai_disclosure": INITIAL_RULES_V1["ai_disclosure"],
}


def seed_rules_if_empty(db: Session) -> None:
    if not db.query(RuleVersion).filter(RuleVersion.version == "1.0").first():
        db.add(
            RuleVersion(
                version="1.0",
                published_at="2026-12-25",
                summary="Initial published rules covering verification, ranking, moderation, AI disclosure, and privacy.",
                rules=INITIAL_RULES_V1,
            )
        )
    if not db.query(RuleVersion).filter(RuleVersion.version == "2.0").first():
        db.add(
            RuleVersion(
                version="2.0",
                published_at="2027-01-01",
                summary="Added mandatory 2FA, Argon2id passwords, session timeouts, bot protection, data export/deletion, and the three-alert rule.",
                rules=RULES_V2,
            )
        )
    db.commit()
