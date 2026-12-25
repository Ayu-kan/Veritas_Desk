from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class HealthResponse(BaseModel):
    status: str
    service: str
    database: str
    live_providers_enabled: bool


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=8)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    role: str
    email_verified: bool
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut
    # Returned only in non-production environments so local dev can verify without SMTP.
    dev_verification_token: str | None = None


class VerifyPaperRequest(BaseModel):
    query: str = Field(min_length=3, max_length=1024)
    title: str | None = Field(default=None, max_length=512)
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = Field(default=None, max_length=255)
    use_live: bool | None = None


class VerificationCheckOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_name: str
    passed: bool
    matched_fields: list[str] = Field(default_factory=list)
    details: str
    evidence_url: str | None = None
    checked_at: datetime


class ProofVoteCreate(BaseModel):
    verdict: Literal["confirm", "dispute"]
    reason: str = Field(min_length=5, max_length=2000)
    evidence_url: HttpUrl | None = None


class ProofVoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    paper_id: int
    author_name: str
    verdict: str
    reason: str
    evidence_url: str | None = None
    status: str
    created_at: datetime


class ReviewCreate(BaseModel):
    topic: str = Field(min_length=2, max_length=200)
    relevance: Literal["relevant", "not_relevant"]
    reason: str = Field(min_length=5, max_length=2000)
    citation_url: HttpUrl | None = None


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    paper_id: int
    author_name: str
    topic: str
    relevance: str
    reason: str
    citation_url: str | None = None
    label: str
    is_hidden: bool
    created_at: datetime
    updated_at: datetime


class CommentCreate(BaseModel):
    body: str = Field(min_length=2, max_length=2000)
    parent_id: int | None = None


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    paper_id: int
    author_name: str
    parent_id: int | None = None
    body: str
    is_hidden: bool
    created_at: datetime


class PaperSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    identifier: str
    identifier_type: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    source_status: str
    last_checked_at: datetime
    relevant_count: int = 0
    not_relevant_count: int = 0
    review_count: int = 0


class SourceStatusBlock(BaseModel):
    identifier: str
    identifier_type: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    publisher: str | None = None
    published_date: str | None = None
    cited_references_count: int | None = None
    cited_references: list[str] = Field(default_factory=list)
    source_status: str
    source_status_reason: str
    genuineness_verdict: str = ""
    abstract: str | None = None
    title_match_note: str | None = None
    reading_instructions: list[str] = Field(default_factory=list)
    google_scholar_url: str
    exact_google_scholar_url: str | None = None
    proof_url: str | None = None
    pdf_filename: str | None = None
    pdf_sha256: str | None = None
    last_checked_at: datetime
    disclaimer: str = "Source verified means the record is genuine, not that its findings are scientifically proven."
    checks: list[VerificationCheckOut] = Field(default_factory=list)


class CommunityVotesBlock(BaseModel):
    relevant_count: int
    not_relevant_count: int
    review_count: int
    disclaimer: str = "Community votes reflect user-judged topic relevance only and never change the source status."


class DiscussionsBlock(BaseModel):
    proof_confirm_count: int
    proof_dispute_count: int
    open_disputes: list[ProofVoteOut] = Field(default_factory=list)
    proof_votes: list[ProofVoteOut] = Field(default_factory=list)
    reviews: list[ReviewOut] = Field(default_factory=list)
    comments: list[CommentOut] = Field(default_factory=list)


class PaperDetailOut(BaseModel):
    id: int
    source_status_block: SourceStatusBlock
    community_votes_block: CommunityVotesBlock
    discussions_block: DiscussionsBlock


class ReportCreate(BaseModel):
    target_type: Literal["paper", "review", "comment", "proof_vote"]
    target_id: int
    rule_slug: str = Field(min_length=2, max_length=64)
    reason: str = Field(min_length=5, max_length=2000)


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    target_type: str
    target_id: int
    rule_slug: str
    reason: str
    status: str
    created_at: datetime


class RuleVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version: str
    published_at: str
    summary: str
    rules: dict


class AppealCreate(BaseModel):
    action_id: int
    reason: str = Field(min_length=5, max_length=2000)


class AppealOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    action_id: int
    author_name: str
    reason: str
    status: str
    moderator_response: str | None = None
    created_at: datetime


class ModerationActionCreate(BaseModel):
    target_type: Literal["paper", "review", "comment", "proof_vote", "report"]
    target_id: int
    action: Literal[
        "hide_comment",
        "hide_review",
        "restore_item",
        "resolve_dispute",
        "dismiss_report",
        "uphold_report",
        "mark_unverified",
    ]
    rule_slug: str = Field(min_length=2, max_length=64)
    reason: str = Field(min_length=5, max_length=2000)


class ModerationActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    moderator_name: str
    target_type: str
    target_id: int
    action: str
    rule_slug: str
    reason: str
    created_at: datetime
    appeals: list[AppealOut] = Field(default_factory=list)


class AppealResolveRequest(BaseModel):
    status: Literal["upheld", "denied"]
    moderator_response: str = Field(min_length=5, max_length=2000)


class RelatedPaperOut(BaseModel):
    identifier: str
    title: str
    authors: list[str] = Field(default_factory=list)
    year: int | None = None
    venue: str | None = None
    source_status: str
    url: str
