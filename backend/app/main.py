from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, Query, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import SessionLocal, get_db, init_db
from app.logging_config import configure_logging
from app.models import (
    Appeal,
    Comment,
    ModerationAction,
    Paper,
    ProofVote,
    Report,
    Review,
    RuleVersion,
    User,
    VerificationCheck,
)
from app.schemas import (
    AppealCreate,
    AppealOut,
    AppealResolveRequest,
    AuthResponse,
    CommentCreate,
    CommentOut,
    CommunityVotesBlock,
    DiscussionsBlock,
    HealthResponse,
    LoginRequest,
    ModerationActionCreate,
    ModerationActionOut,
    PaperDetailOut,
    PaperSummaryOut,
    ProofVoteCreate,
    ProofVoteOut,
    RegisterRequest,
    RelatedPaperOut,
    ReportCreate,
    ReportOut,
    ReviewCreate,
    ReviewOut,
    RuleVersionOut,
    SourceStatusBlock,
    UserOut,
    VerificationCheckOut,
    VerifyEmailRequest,
    VerifyPaperRequest,
)
from app.security import (
    check_rate_limit,
    create_access_token,
    decode_access_token,
    generate_verification_token,
    hash_password,
    verify_password,
)
from app.services.rules_seed import seed_rules_if_empty
from app.services.verify import (
    build_reading_guide,
    detect_identifier,
    extract_identifier_from_pdf_bytes,
    find_related_papers,
    genuineness_verdict,
    make_google_scholar_url,
    verify_paper,
)

configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_rules_if_empty(db)
    logger.info("Database initialized and rules seeded")
    yield


app = FastAPI(title=settings.app_name, version="2.0.0", lifespan=lifespan)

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


def _enforce_rate_limit(request: Request, user: User | None = None, bucket: str = "general") -> None:
    ip = request.client.host if request.client else "unknown"
    key = f"{bucket}:{user.id if user else ip}"
    if not check_rate_limit(key):
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Please wait a minute and try again.")


def get_optional_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User | None:
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    payload = decode_access_token(authorization.split(" ", 1)[1].strip())
    if not payload:
        return None
    return db.query(User).filter(User.id == int(payload["sub"]), User.is_active.is_(True)).first()


def require_user(user: User | None = Depends(get_optional_user)) -> User:
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


def require_verified_user(user: User = Depends(require_user)) -> User:
    if not user.email_verified:
        raise HTTPException(status_code=403, detail="Please verify your email before contributing.")
    return user


def require_moderator(user: User = Depends(require_user)) -> User:
    if user.role != "moderator":
        raise HTTPException(status_code=403, detail="Moderator access required")
    return user


def _build_paper_detail(db: Session, paper_id: int) -> PaperDetailOut:
    paper = (
        db.query(Paper)
        .options(
            joinedload(Paper.checks),
            joinedload(Paper.proof_votes),
            joinedload(Paper.reviews),
            joinedload(Paper.comments),
        )
        .filter(Paper.id == paper_id)
        .first()
    )
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")

    visible_reviews = [r for r in paper.reviews if not r.is_hidden]
    relevant_count = sum(1 for r in visible_reviews if r.relevance == "relevant")
    not_relevant_count = sum(1 for r in visible_reviews if r.relevance == "not_relevant")
    open_disputes = [v for v in paper.proof_votes if v.verdict == "dispute" and v.status == "open"]

    return PaperDetailOut(
        id=paper.id,
        source_status_block=SourceStatusBlock(
            identifier=paper.identifier,
            identifier_type=paper.identifier_type,
            title=paper.title,
            authors=paper.authors,
            year=paper.year,
            venue=paper.venue,
            publisher=paper.publisher,
            published_date=paper.published_date,
            cited_references_count=paper.cited_references_count,
            cited_references=paper.cited_references,
            source_status=paper.source_status,
            source_status_reason=paper.source_status_reason,
            genuineness_verdict=genuineness_verdict(paper.source_status),
            abstract=paper.abstract,
            title_match_note=paper.title_match_note,
            reading_instructions=build_reading_guide(paper.source_status, paper.identifier_type),
            google_scholar_url=paper.google_scholar_url,
            exact_google_scholar_url=make_google_scholar_url(paper.title, exact=True),
            proof_url=paper.proof_url,
            pdf_filename=paper.pdf_filename,
            pdf_sha256=paper.pdf_sha256,
            last_checked_at=paper.last_checked_at,
            checks=[VerificationCheckOut.model_validate(c) for c in paper.checks],
        ),
        community_votes_block=CommunityVotesBlock(
            relevant_count=relevant_count,
            not_relevant_count=not_relevant_count,
            review_count=len(visible_reviews),
        ),
        discussions_block=DiscussionsBlock(
            proof_confirm_count=sum(1 for v in paper.proof_votes if v.verdict == "confirm"),
            proof_dispute_count=sum(1 for v in paper.proof_votes if v.verdict == "dispute"),
            open_disputes=[ProofVoteOut.model_validate(v) for v in open_disputes],
            proof_votes=[ProofVoteOut.model_validate(v) for v in paper.proof_votes],
            reviews=[ReviewOut.model_validate(r) for r in paper.reviews],
            comments=[CommentOut.model_validate(c) for c in paper.comments],
        ),
    )


def _persist_verified_result(
    db: Session,
    result,
    *,
    proof_url: str | None = None,
    pdf_filename: str | None = None,
    pdf_sha256: str | None = None,
    submitted_by_id: int | None = None,
    keep_unverified_on_miss: bool = False,
) -> Paper:
    now = datetime.now(timezone.utc)
    paper = db.query(Paper).filter(Paper.identifier == result.identifier).first()
    status_val = result.source_status
    reason_val = result.source_status_reason
    if keep_unverified_on_miss and status_val == "not_found":
        status_val = "unverified"
        reason_val = "Uploaded with proof link, awaiting match against scholarly sources (Step 1)."

    if paper is None:
        paper = Paper(
            identifier=result.identifier,
            identifier_type="pdf" if pdf_filename else result.identifier_type,
            title=result.title,
            authors=result.authors,
            year=result.year,
            venue=result.venue,
            publisher=result.publisher,
            published_date=result.published_date,
            cited_references_count=result.cited_references_count,
            cited_references=result.cited_references,
            source_status=status_val,
            source_status_reason=reason_val,
            abstract=result.abstract,
            title_match_note=result.title_match_note,
            google_scholar_url=result.google_scholar_url,
            proof_url=proof_url,
            pdf_filename=pdf_filename,
            pdf_sha256=pdf_sha256,
            submitted_by_id=submitted_by_id,
            last_checked_at=now,
        )
        db.add(paper)
        db.flush()
    else:
        paper.title = result.title or paper.title
        paper.authors = result.authors or paper.authors
        paper.year = result.year or paper.year
        paper.venue = result.venue or paper.venue
        paper.publisher = result.publisher or paper.publisher
        paper.published_date = result.published_date or paper.published_date
        paper.cited_references_count = result.cited_references_count
        paper.cited_references = result.cited_references or paper.cited_references
        paper.source_status = status_val
        paper.source_status_reason = reason_val
        if result.abstract:
            paper.abstract = result.abstract
        paper.title_match_note = result.title_match_note
        paper.google_scholar_url = result.google_scholar_url
        if proof_url and not paper.proof_url:
            paper.proof_url = proof_url
        paper.last_checked_at = now
        db.query(VerificationCheck).filter(VerificationCheck.paper_id == paper.id).delete()

    for chk in result.checks:
        db.add(
            VerificationCheck(
                paper_id=paper.id,
                source_name=chk.source_name,
                passed=chk.passed,
                matched_fields=chk.matched_fields,
                details=chk.details,
                evidence_url=chk.evidence_url,
                checked_at=now,
            )
        )
    db.commit()
    return paper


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
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    _enforce_rate_limit(request, bucket="auth")
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email is already registered")
    v_token = generate_verification_token()
    user = User(
        email=email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        role="user",
        email_verified=False,
        verification_token=v_token,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    logger.info("Verification token issued for user %s", user.id)
    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        dev_verification_token=v_token if settings.environment != "production" else None,
    )


@app.post("/api/auth/verify-email", response_model=UserOut)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)) -> UserOut:
    user = db.query(User).filter(User.verification_token == payload.token).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or expired verification token")
    user.email_verified = True
    user.verification_token = None
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)) -> AuthResponse:
    _enforce_rate_limit(request, bucket="auth")
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_access_token(user.id, user.email, user.role)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(require_user)) -> UserOut:
    return UserOut.model_validate(user)


@app.post("/api/papers/verify", response_model=PaperDetailOut, status_code=status.HTTP_201_CREATED)
async def verify_paper_endpoint(
    payload: VerifyPaperRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> PaperDetailOut:
    _enforce_rate_limit(request, user=user, bucket="verify")
    result = await verify_paper(
        payload.query,
        expected_title=payload.title,
        expected_authors=payload.authors,
        expected_year=payload.year,
        expected_venue=payload.venue,
        use_live=payload.use_live,
    )
    paper = _persist_verified_result(db, result, submitted_by_id=user.id if user else None)
    return _build_paper_detail(db, paper.id)


@app.post("/api/papers/upload", response_model=PaperDetailOut, status_code=status.HTTP_201_CREATED)
async def upload_paper_endpoint(
    request: Request,
    proof_url: str = Form(..., min_length=5, max_length=1024),
    title: str = Form(default="", max_length=512),
    authors: str = Form(default=""),
    year: int | None = Form(default=None),
    venue: str = Form(default="", max_length=255),
    use_live: bool | None = Form(default=None),
    file: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(require_verified_user),
) -> PaperDetailOut:
    _enforce_rate_limit(request, user=user, bucket="upload")
    if not proof_url.strip():
        raise HTTPException(status_code=400, detail="Every upload must include a verifiable source link or identifier.")

    pdf_filename = None
    pdf_sha = None
    lookup_query = proof_url.strip()

    if file is not None and file.filename:
        raw = await file.read()
        if len(raw) > 15 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="PDF exceeds 15 MB limit.")
        pdf_filename = file.filename[:255]
        extracted_id, _, pdf_sha = extract_identifier_from_pdf_bytes(raw)
        if not detect_identifier(lookup_query)[1] in {"doi", "arxiv"} and extracted_id:
            lookup_query = extracted_id

    author_list = [a.strip() for a in authors.split(",") if a.strip()]
    result = await verify_paper(
        lookup_query,
        expected_title=title.strip() or None,
        expected_authors=author_list,
        expected_year=year,
        expected_venue=venue.strip() or None,
        use_live=use_live,
    )
    paper = _persist_verified_result(
        db,
        result,
        proof_url=proof_url.strip(),
        pdf_filename=pdf_filename,
        pdf_sha256=pdf_sha,
        submitted_by_id=user.id,
        keep_unverified_on_miss=True,
    )
    return _build_paper_detail(db, paper.id)


@app.post("/api/papers/{paper_id}/recheck", response_model=PaperDetailOut)
async def recheck_paper(
    paper_id: int,
    request: Request,
    use_live: bool | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User | None = Depends(get_optional_user),
) -> PaperDetailOut:
    _enforce_rate_limit(request, user=user, bucket="verify")
    paper = db.query(Paper).filter(Paper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")
    result = await verify_paper(
        paper.proof_url or paper.identifier,
        expected_title=paper.title,
        expected_authors=paper.authors,
        expected_year=paper.year,
        expected_venue=paper.venue,
        use_live=use_live,
    )
    _persist_verified_result(db, result)
    return _build_paper_detail(db, paper.id)


@app.get("/api/papers", response_model=list[PaperSummaryOut])
def list_papers(
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[PaperSummaryOut]:
    query = db.query(Paper).options(joinedload(Paper.reviews))
    if q.strip():
        like = f"%{q.strip()}%"
        query = query.filter((Paper.title.ilike(like)) | (Paper.identifier.ilike(like)))
    rows = query.order_by(Paper.last_checked_at.desc()).limit(limit).all()
    out: list[PaperSummaryOut] = []
    for p in rows:
        visible = [r for r in p.reviews if not r.is_hidden]
        out.append(
            PaperSummaryOut(
                id=p.id,
                identifier=p.identifier,
                identifier_type=p.identifier_type,
                title=p.title,
                authors=p.authors,
                year=p.year,
                venue=p.venue,
                source_status=p.source_status,
                last_checked_at=p.last_checked_at,
                relevant_count=sum(1 for r in visible if r.relevance == "relevant"),
                not_relevant_count=sum(1 for r in visible if r.relevance == "not_relevant"),
                review_count=len(visible),
            )
        )
    return out


@app.get("/api/papers/{paper_id}", response_model=PaperDetailOut)
def get_paper(paper_id: int, db: Session = Depends(get_db)) -> PaperDetailOut:
    return _build_paper_detail(db, paper_id)


@app.get("/api/papers/{paper_id}/related", response_model=list[RelatedPaperOut])
async def get_related_papers(
    paper_id: int,
    use_live: bool | None = Query(default=None),
    limit: int = Query(default=5, ge=1, le=10),
    db: Session = Depends(get_db),
) -> list[RelatedPaperOut]:
    paper = db.query(Paper).filter(Paper.id == paper_id).first()
    if not paper:
        raise HTTPException(status_code=404, detail="Paper not found")
    topic = paper.title if paper.title and not paper.title.startswith("http") else paper.identifier
    items = await find_related_papers(topic, exclude_identifier=paper.identifier, limit=limit, use_live=use_live)
    return [RelatedPaperOut(**item) for item in items]


@app.post("/api/papers/{paper_id}/proof-votes", response_model=ProofVoteOut, status_code=status.HTTP_201_CREATED)
def submit_proof_vote(
    paper_id: int,
    payload: ProofVoteCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_verified_user),
) -> ProofVoteOut:
    _enforce_rate_limit(request, user=user, bucket="write")
    if not db.query(Paper).filter(Paper.id == paper_id).first():
        raise HTTPException(status_code=404, detail="Paper not found")
    existing = db.query(ProofVote).filter(ProofVote.paper_id == paper_id, ProofVote.user_id == user.id).first()
    if existing:
        existing.verdict = payload.verdict
        existing.reason = payload.reason.strip()
        existing.evidence_url = str(payload.evidence_url) if payload.evidence_url else None
        existing.status = "open"
        vote = existing
    else:
        vote = ProofVote(
            paper_id=paper_id,
            user_id=user.id,
            author_name=user.name,
            verdict=payload.verdict,
            reason=payload.reason.strip(),
            evidence_url=str(payload.evidence_url) if payload.evidence_url else None,
            status="open",
        )
        db.add(vote)
    db.commit()
    db.refresh(vote)
    return ProofVoteOut.model_validate(vote)


@app.post("/api/papers/{paper_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
def submit_review(
    paper_id: int,
    payload: ReviewCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_verified_user),
) -> ReviewOut:
    _enforce_rate_limit(request, user=user, bucket="write")
    if not db.query(Paper).filter(Paper.id == paper_id).first():
        raise HTTPException(status_code=404, detail="Paper not found")
    citation = str(payload.citation_url) if payload.citation_url else None
    label = "citation_backed" if citation else "opinion"

    existing = db.query(Review).filter(Review.paper_id == paper_id, Review.user_id == user.id).first()
    if existing:
        existing.topic = payload.topic.strip()
        existing.relevance = payload.relevance
        existing.reason = payload.reason.strip()
        existing.citation_url = citation
        existing.label = label
        review = existing
    else:
        review = Review(
            paper_id=paper_id,
            user_id=user.id,
            author_name=user.name,
            topic=payload.topic.strip(),
            relevance=payload.relevance,
            reason=payload.reason.strip(),
            citation_url=citation,
            label=label,
        )
        db.add(review)
    db.commit()
    db.refresh(review)
    return ReviewOut.model_validate(review)


@app.post("/api/papers/{paper_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def submit_comment(
    paper_id: int,
    payload: CommentCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_verified_user),
) -> CommentOut:
    _enforce_rate_limit(request, user=user, bucket="write")
    if not db.query(Paper).filter(Paper.id == paper_id).first():
        raise HTTPException(status_code=404, detail="Paper not found")
    if payload.parent_id is not None:
        parent = db.query(Comment).filter(Comment.id == payload.parent_id, Comment.paper_id == paper_id).first()
        if not parent:
            raise HTTPException(status_code=404, detail="Parent comment not found")
        if parent.parent_id is not None:
            raise HTTPException(status_code=400, detail="Only one reply level is supported.")
    comment = Comment(
        paper_id=paper_id,
        user_id=user.id,
        author_name=user.name,
        parent_id=payload.parent_id,
        body=payload.body.strip(),
    )
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return CommentOut.model_validate(comment)


@app.post("/api/reports", response_model=ReportOut, status_code=status.HTTP_201_CREATED)
def create_report(
    payload: ReportCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_verified_user),
) -> ReportOut:
    _enforce_rate_limit(request, user=user, bucket="write")
    rep = Report(
        target_type=payload.target_type,
        target_id=payload.target_id,
        reporter_id=user.id,
        rule_slug=payload.rule_slug.strip(),
        reason=payload.reason.strip(),
        status="open",
    )
    db.add(rep)
    db.commit()
    db.refresh(rep)
    return ReportOut.model_validate(rep)


@app.get("/api/rules", response_model=list[RuleVersionOut])
def list_rules(db: Session = Depends(get_db)) -> list[RuleVersionOut]:
    rows = db.query(RuleVersion).order_by(RuleVersion.id.desc()).all()
    return [RuleVersionOut.model_validate(r) for r in rows]


@app.get("/api/moderation-log", response_model=list[ModerationActionOut])
def get_moderation_log(db: Session = Depends(get_db)) -> list[ModerationActionOut]:
    rows = (
        db.query(ModerationAction)
        .options(joinedload(ModerationAction.appeals))
        .order_by(ModerationAction.created_at.desc())
        .limit(100)
        .all()
    )
    return [ModerationActionOut.model_validate(r) for r in rows]


@app.post("/api/appeals", response_model=AppealOut, status_code=status.HTTP_201_CREATED)
def create_appeal(
    payload: AppealCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_verified_user),
) -> AppealOut:
    action = db.query(ModerationAction).filter(ModerationAction.id == payload.action_id).first()
    if not action:
        raise HTTPException(status_code=404, detail="Moderation action not found")
    appeal = Appeal(
        action_id=action.id,
        user_id=user.id,
        author_name=user.name,
        reason=payload.reason.strip(),
        status="open",
    )
    db.add(appeal)
    db.commit()
    db.refresh(appeal)
    return AppealOut.model_validate(appeal)


@app.get("/api/moderator/queue")
def moderator_queue(
    db: Session = Depends(get_db),
    _: User = Depends(require_moderator),
) -> dict:
    open_reports = db.query(Report).filter(Report.status == "open").order_by(Report.created_at.asc()).all()
    open_disputes = db.query(ProofVote).filter(ProofVote.verdict == "dispute", ProofVote.status == "open").all()
    open_appeals = db.query(Appeal).filter(Appeal.status == "open").all()
    return {
        "reports": [ReportOut.model_validate(r) for r in open_reports],
        "disputes": [ProofVoteOut.model_validate(d) for d in open_disputes],
        "appeals": [AppealOut.model_validate(a) for a in open_appeals],
    }


@app.post("/api/moderator/actions", response_model=ModerationActionOut, status_code=status.HTTP_201_CREATED)
def take_moderation_action(
    payload: ModerationActionCreate,
    db: Session = Depends(get_db),
    mod: User = Depends(require_moderator),
) -> ModerationActionOut:
    affected_user_id: int | None = None
    if payload.action == "hide_comment" and payload.target_type == "comment":
        item = db.query(Comment).filter(Comment.id == payload.target_id).first()
        if item:
            item.is_hidden = True
            affected_user_id = item.user_id
    elif payload.action == "hide_review" and payload.target_type == "review":
        item = db.query(Review).filter(Review.id == payload.target_id).first()
        if item:
            item.is_hidden = True
            affected_user_id = item.user_id
    elif payload.action == "restore_item":
        if payload.target_type == "comment":
            item = db.query(Comment).filter(Comment.id == payload.target_id).first()
            if item:
                item.is_hidden = False
                affected_user_id = item.user_id
        elif payload.target_type == "review":
            item = db.query(Review).filter(Review.id == payload.target_id).first()
            if item:
                item.is_hidden = False
                affected_user_id = item.user_id
    elif payload.action == "resolve_dispute" and payload.target_type == "proof_vote":
        item = db.query(ProofVote).filter(ProofVote.id == payload.target_id).first()
        if item:
            item.status = "resolved"
            affected_user_id = item.user_id
    elif payload.action in {"dismiss_report", "uphold_report"} and payload.target_type == "report":
        item = db.query(Report).filter(Report.id == payload.target_id).first()
        if item:
            item.status = "dismissed" if payload.action == "dismiss_report" else "resolved"
            affected_user_id = item.reporter_id
    elif payload.action == "mark_unverified" and payload.target_type == "paper":
        item = db.query(Paper).filter(Paper.id == payload.target_id).first()
        if item:
            item.source_status = "unverified"
            item.source_status_reason = f"Marked unverified by moderator under rule {payload.rule_slug}: {payload.reason}"
            affected_user_id = item.submitted_by_id

    action = ModerationAction(
        moderator_id=mod.id,
        moderator_name=mod.name,
        target_type=payload.target_type,
        target_id=payload.target_id,
        affected_user_id=affected_user_id,
        action=payload.action,
        rule_slug=payload.rule_slug.strip(),
        reason=payload.reason.strip(),
    )
    db.add(action)
    db.commit()
    db.refresh(action)
    return ModerationActionOut.model_validate(action)


@app.post("/api/moderator/appeals/{appeal_id}", response_model=AppealOut)
def resolve_appeal(
    appeal_id: int,
    payload: AppealResolveRequest,
    db: Session = Depends(get_db),
    _: User = Depends(require_moderator),
) -> AppealOut:
    appeal = db.query(Appeal).filter(Appeal.id == appeal_id).first()
    if not appeal:
        raise HTTPException(status_code=404, detail="Appeal not found")
    appeal.status = payload.status
    appeal.moderator_response = payload.moderator_response.strip()
    db.commit()
    db.refresh(appeal)
    return AppealOut.model_validate(appeal)
