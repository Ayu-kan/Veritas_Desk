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
    password: str = Field(min_length=12, max_length=128)
    accepted_rules: bool = False
    turnstile_token: str | None = None


class RegisterResponse(BaseModel):
    message: str
    dev_verification_token: str | None = None


class LoginRequest(BaseModel):
    email: str
    password: str
    otp_code: str | None = None
    recovery_code: str | None = None
    device_id: str | None = None
    device_label: str | None = None
    turnstile_token: str | None = None


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=8)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    turnstile_token: str | None = None


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=8)
    new_password: str = Field(min_length=12, max_length=128)


class TwoFactorSetupResponse(BaseModel):
    method: str
    secret: str | None = None
    otpauth_uri: str | None = None
    dev_email_code: str | None = None


class TwoFactorConfirmRequest(BaseModel):
    method: Literal["totp", "email"]
    code: str = Field(min_length=6, max_length=8)


class TwoFactorConfirmResponse(BaseModel):
    enabled: bool
    method: str
    recovery_codes: list[str]


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=12, max_length=128)
    otp_code: str


class DeleteAccountRequest(BaseModel):
    password: str
    otp_code: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    role: str
    email_verified: bool
    two_fa_enabled: bool
    two_fa_method: str | None = None
    alert_count: int
    posting_frozen: bool
    suspended_permanently: bool
    created_at: datetime


class AuthResponse(BaseModel):
    status: Literal["authenticated", "2fa_required", "2fa_setup_required", "bot_check_required"] = "authenticated"
    message: str = "Signed in."
    access_token: str | None = None
    token_type: str = "bearer"
    user: UserOut | None = None
    dev_email_otp: str | None = None


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    device_id: str
    device_label: str
    ip_address: str
    created_at: datetime
    last_active_at: datetime
    expires_at: datetime


class AlertCreate(BaseModel):
    user_id: int
    target_type: Literal["paper", "review", "comment", "proof_vote"]
    target_id: int
    reason: str = Field(min_length=5, max_length=2000)
    evidence_url: HttpUrl


class AlertAppealRequest(BaseModel):
    reason: str = Field(min_length=5, max_length=2000)


class AlertResolveRequest(BaseModel):
    decision: Literal["overturned", "final"]
    response: str = Field(min_length=5, max_length=2000)


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    moderator_id: int
    target_type: str
    target_id: int
    alert_number: int
    reason: str
    evidence_url: str
    status: str
    appeal_reason: str | None = None
    appeal_moderator_id: int | None = None
    appeal_response: str | None = None
    appeal_deadline: datetime
    created_at: datetime


class RoleUpdateRequest(BaseModel):
    role: Literal["user", "moderator", "admin"]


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
