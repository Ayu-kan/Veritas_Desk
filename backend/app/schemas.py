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


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    name: str
    role: str
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ResearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=1200)
    providers: list[str] | None = None
    max_sources: int = Field(default=8, ge=1, le=20)
    use_live: bool | None = None


class SourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    url: str
    canonical_url: str
    domain: str
    provider: str
    source_type: str
    published_at: str | None = None
    authors: list[str] = Field(default_factory=list)
    snippet: str
    content: str
    quality_score: float
    quality_reasons: list[str] = Field(default_factory=list)
    created_at: datetime


class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    claim_id: int
    source_id: int
    stance: Literal["SUPPORTS", "REFUTES", "NOT_ENOUGH_INFO"]
    excerpt: str
    vector_score: float
    keyword_score: float
    hybrid_score: float
    rerank_score: float
    citation_label: str
    source: SourceOut


class CommentCreate(BaseModel):
    body: str = Field(min_length=2, max_length=2000)
    author_name: str = Field(default="Anonymous", max_length=120)
    submitted_url: HttpUrl | None = None
    stance: Literal["NOTE", "SUPPORTS", "REFUTES"] = "NOTE"


class CommentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    claim_id: int
    author_name: str
    body: str
    submitted_url: str | None = None
    stance: str
    created_at: datetime


class ClaimOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    report_id: int
    text: str
    verdict: str
    confidence: float
    rationale: str
    uncertainty_note: str | None = None
    evidence_items: list[EvidenceOut] = Field(default_factory=list)
    comments: list[CommentOut] = Field(default_factory=list)


class ResearchReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    query: str
    normalized_query: str
    sub_queries: list[str] = Field(default_factory=list)
    summary: str
    overall_verdict: str
    confidence: float
    uncertainty_notes: list[str] = Field(default_factory=list)
    contradiction_detected: bool
    retry_count: int
    latency_ms: float
    estimated_cost_usd: float
    workflow_trace: list[dict] = Field(default_factory=list)
    providers_used: list[str] = Field(default_factory=list)
    is_saved: bool
    created_at: datetime
    claims: list[ClaimOut] = Field(default_factory=list)


class ResearchReportSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    query: str
    overall_verdict: str
    confidence: float
    contradiction_detected: bool
    is_saved: bool
    latency_ms: float
    created_at: datetime


class SearchHistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    query: str
    report_id: int | None = None
    verdict: str
    created_at: datetime


class CollectSourcesRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    providers: list[str] | None = None
    max_sources: int = Field(default=6, ge=1, le=20)
    use_live: bool | None = None
