from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import get_db, init_db
from app.logging_config import configure_logging
from app.models import Claim, Comment, Evidence, ResearchReport, SearchHistory, Source, User
from app.schemas import (
    AuthResponse,
    CollectSourcesRequest,
    CommentCreate,
    CommentOut,
    HealthResponse,
    LoginRequest,
    RegisterRequest,
    ResearchReportOut,
    ResearchReportSummaryOut,
    ResearchRequest,
    SearchHistoryOut,
    SourceOut,
    UserOut,
)
from app.security import create_access_token, decode_access_token, hash_password, verify_password
from app.services.search import search_providers
from app.services.workflow import _upsert_source, run_research_workflow

configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    logger.info("Database initialized")
    yield


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


def get_optional_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token)
    if not payload:
        return None
    return db.query(User).filter(User.id == int(payload["sub"]), User.is_active.is_(True)).first()


def _load_report(db: Session, report_id: int) -> ResearchReport | None:
    return (
        db.query(ResearchReport)
        .options(
            joinedload(ResearchReport.claims)
            .joinedload(Claim.evidence_items)
            .joinedload(Evidence.source),
            joinedload(ResearchReport.claims).joinedload(Claim.comments),
        )
        .filter(ResearchReport.id == report_id)
        .first()
    )


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    db_kind = "sqlite" if settings.database_url.startswith("sqlite") else "postgresql"
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        database=db_kind,
        live_providers_enabled=settings.live_providers_enabled,
    )


@app.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email is already registered")
    user = User(email=email, name=payload.name.strip(), password_hash=hash_password(payload.password))
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthResponse:
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@app.get("/api/auth/me", response_model=UserOut)
def me(user: User | None = Depends(get_optional_user)) -> UserOut:
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return UserOut.model_validate(user)


@app.post("/api/research", response_model=ResearchReportOut, status_code=status.HTTP_201_CREATED)
async def create_research_report(
    payload: ResearchRequest,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> ResearchReportOut:
    report = await run_research_workflow(
        db=db,
        query=payload.query,
        providers=payload.providers,
        max_sources=payload.max_sources,
        use_live=payload.use_live,
        owner_id=user.id if user else None,
    )
    loaded = _load_report(db, report.id)
    assert loaded is not None
    return ResearchReportOut.model_validate(loaded)


@app.get("/api/reports", response_model=list[ResearchReportSummaryOut])
def list_reports(
    saved_only: bool = Query(default=False),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[ResearchReportSummaryOut]:
    query = db.query(ResearchReport)
    if saved_only:
        query = query.filter(ResearchReport.is_saved.is_(True))
    rows = query.order_by(ResearchReport.created_at.desc()).limit(limit).all()
    return [ResearchReportSummaryOut.model_validate(r) for r in rows]


@app.get("/api/reports/{report_id}", response_model=ResearchReportOut)
def get_report(report_id: int, db: Session = Depends(get_db)) -> ResearchReportOut:
    report = _load_report(db, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return ResearchReportOut.model_validate(report)


@app.post("/api/reports/{report_id}/save", response_model=ResearchReportSummaryOut)
def toggle_save_report(report_id: int, db: Session = Depends(get_db)) -> ResearchReportSummaryOut:
    report = db.query(ResearchReport).filter(ResearchReport.id == report_id).first()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    report.is_saved = not report.is_saved
    db.commit()
    db.refresh(report)
    return ResearchReportSummaryOut.model_validate(report)


@app.get("/api/reports/{report_id}/export")
def export_report(
    report_id: int,
    fmt: str = Query(default="markdown", pattern="^(markdown|json)$"),
    db: Session = Depends(get_db),
):
    report = _load_report(db, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if fmt == "json":
        return ResearchReportOut.model_validate(report)

    lines = [
        f"# Research Report: {report.query}",
        "",
        f"- **Verdict:** {report.overall_verdict}",
        f"- **Confidence:** {int(report.confidence * 100)}%",
        f"- **Contradiction detected:** {'Yes' if report.contradiction_detected else 'No'}",
        f"- **Providers:** {', '.join(report.providers_used)}",
        f"- **Latency:** {report.latency_ms} ms",
        "",
        "## Summary",
        report.summary,
        "",
    ]
    if report.uncertainty_notes:
        lines.append("## Uncertainty Notes")
        for note in report.uncertainty_notes:
            lines.append(f"- {note}")
        lines.append("")

    lines.append("## Claims & Evidence")
    for claim in report.claims:
        lines.append(f"### {claim.text}")
        lines.append(f"**Verdict:** {claim.verdict} ({int(claim.confidence * 100)}%) — {claim.rationale}")
        for ev in claim.evidence_items:
            lines.append(
                f"- {ev.citation_label} **{ev.stance}** — [{ev.source.title}]({ev.source.url}) "
                f"({ev.source.provider}, quality {ev.source.quality_score}): \"{ev.excerpt}\""
            )
        lines.append("")
    return PlainTextResponse("\n".join(lines), media_type="text/markdown")


@app.post("/api/sources/collect", response_model=list[SourceOut])
async def collect_sources(payload: CollectSourcesRequest, db: Session = Depends(get_db)) -> list[SourceOut]:
    raw_sources, _, _ = await search_providers(
        payload.query, providers=payload.providers, max_sources=payload.max_sources, use_live=payload.use_live
    )
    persisted = [_upsert_source(db, raw) for raw in raw_sources]
    db.commit()
    return [SourceOut.model_validate(s) for s in persisted]


@app.get("/api/sources/{source_id}", response_model=SourceOut)
def get_source(source_id: int, db: Session = Depends(get_db)) -> SourceOut:
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="Source not found")
    return SourceOut.model_validate(source)


@app.get("/api/history", response_model=list[SearchHistoryOut])
def get_history(limit: int = Query(default=30, ge=1, le=100), db: Session = Depends(get_db)) -> list[SearchHistoryOut]:
    rows = db.query(SearchHistory).order_by(SearchHistory.created_at.desc()).limit(limit).all()
    return [SearchHistoryOut.model_validate(r) for r in rows]


@app.post("/api/claims/{claim_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(
    claim_id: int,
    payload: CommentCreate,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> CommentOut:
    claim = db.query(Claim).filter(Claim.id == claim_id).first()
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")
    comment = Comment(
        claim_id=claim_id,
        author_id=user.id if user else None,
        author_name=user.name if user else payload.author_name.strip() or "Anonymous",
        body=payload.body.strip(),
        submitted_url=str(payload.submitted_url) if payload.submitted_url else None,
        stance=payload.stance,
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return CommentOut.model_validate(comment)
