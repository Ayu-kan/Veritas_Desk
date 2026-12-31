from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import (
    Cookie,
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database import SessionLocal, get_db, init_db
from app.logging_config import configure_logging
from app.models import (
    Alert,
    Appeal,
    BannedEmail,
    Comment,
    EmailOtp,
    ModerationAction,
    Paper,
    PasswordResetToken,
    ProofVote,
    RecoveryCode,
    Report,
    Review,
    RuleVersion,
    SecurityEvent,
    User,
    UserSession,
    VerificationCheck,
)
from app.schemas import (
    AlertAppealRequest,
    AlertCreate,
    AlertOut,
    AlertResolveRequest,
    AppealCreate,
    AppealOut,
    AppealResolveRequest,
    AuthResponse,
    ChangePasswordRequest,
    CommentCreate,
    CommentOut,
    CommunityVotesBlock,
    DeleteAccountRequest,
    DiscussionsBlock,
    ForgotPasswordRequest,
    HealthResponse,
    LoginRequest,
    ModerationActionCreate,
    ModerationActionOut,
    PaperDetailOut,
    PaperSummaryOut,
    ProofVoteCreate,
    ProofVoteOut,
    RegisterRequest,
    RegisterResponse,
    RelatedPaperOut,
    ReportCreate,
    ReportOut,
    ResetPasswordRequest,
    ReviewCreate,
    ReviewOut,
    RoleUpdateRequest,
    RuleVersionOut,
    SessionOut,
    SourceStatusBlock,
    TwoFactorConfirmRequest,
    TwoFactorConfirmResponse,
    TwoFactorSetupResponse,
    UserOut,
    VerificationCheckOut,
    VerifyEmailRequest,
    VerifyPaperRequest,
)
from app.security import (
    check_rate_limit,
    create_access_token,
    decode_access_token,
    fingerprint_email,
    generate_email_otp,
    generate_recovery_codes,
    generate_token,
    generate_totp_secret,
    hash_password,
    hash_token,
    is_disposable_email,
    make_totp_uri,
    validate_password_policy,
    verify_password,
    verify_totp_code,
    verify_turnstile,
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

SESSION_COOKIE_NAME = "veritas_session"
GENERIC_AUTH_MSG = "If an eligible account matches that email, further instructions have been sent."


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _log_event(db: Session, user_id: int | None, event_type: str, detail: str = "") -> None:
    db.add(SecurityEvent(user_id=user_id, event_type=event_type, detail=detail[:500]))


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed_rules_if_empty(db)
    logger.info("Database initialized and rules seeded")
    yield


app = FastAPI(title=settings.app_name, version="3.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error: %s", type(exc).__name__)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


def _enforce_rate_limit(request: Request, user: User | None = None, bucket: str = "general", limit: int | None = None) -> None:
    ip = request.client.host if request.client else "unknown"
    device = request.headers.get("x-device-id", "")[:64]
    key = f"{bucket}:{user.id if user else ip}:{device}"
    if not check_rate_limit(key, limit=limit):
        raise HTTPException(status_code=429, detail="Rate limit exceeded. Please wait and try again.")


def _enforce_new_account_limit(db: Session, user: User) -> None:
    created = _as_utc(user.created_at)
    if created and (_utcnow() - created) < timedelta(days=7):
        day_ago = _utcnow() - timedelta(days=1)
        count = (
            db.query(Comment).filter(Comment.user_id == user.id, Comment.created_at >= day_ago).count()
            + db.query(Review).filter(Review.user_id == user.id, Review.created_at >= day_ago).count()
            + db.query(ProofVote).filter(ProofVote.user_id == user.id, ProofVote.created_at >= day_ago).count()
        )
        if count >= settings.new_account_daily_limit:
            raise HTTPException(
                status_code=429,
                detail=f"New accounts (first 7 days) are limited to {settings.new_account_daily_limit} posts per day.",
            )


def _create_session(response: Response, request: Request, db: Session, user: User, device_id: str, device_label: str) -> str:
    raw = generate_token(32)
    now = _utcnow()
    sess = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw),
        device_id=device_id[:128] or "default",
        device_label=device_label[:200] or (request.headers.get("user-agent", "Browser")[:120]),
        ip_address=request.client.host if request.client else "unknown",
        last_active_at=now,
        expires_at=now + timedelta(days=settings.session_max_days),
    )
    db.add(sess)
    db.flush()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.session_max_days * 86400,
        path="/",
    )
    return create_access_token(user.id, user.role, session_id=sess.id)


def _revoke_all_sessions(db: Session, user_id: int) -> None:
    db.query(UserSession).filter(UserSession.user_id == user_id, UserSession.is_revoked.is_(False)).update(
        {UserSession.is_revoked: True}
    )


def _consume_second_factor(db: Session, user: User, otp_code: str | None, recovery_code: str | None = None) -> bool:
    if recovery_code:
        r_hash = hash_token(recovery_code.strip().upper())
        rc = (
            db.query(RecoveryCode)
            .filter(RecoveryCode.user_id == user.id, RecoveryCode.code_hash == r_hash, RecoveryCode.used_at.is_(None))
            .first()
        )
        if rc:
            rc.used_at = _utcnow()
            _log_event(db, user.id, "recovery_code_used", "Single-use recovery code consumed")
            return True
        return False

    if not otp_code:
        return False
    if user.two_fa_method == "totp" and user.totp_secret:
        ctr = verify_totp_code(user.totp_secret, otp_code, last_used_counter=user.totp_last_counter)
        if ctr is not None:
            user.totp_last_counter = ctr
            return True
        return False

    c_hash = hash_token(otp_code.strip())
    otp = (
        db.query(EmailOtp)
        .filter(
            EmailOtp.user_id == user.id,
            EmailOtp.code_hash == c_hash,
            EmailOtp.used_at.is_(None),
            EmailOtp.expires_at >= _utcnow(),
        )
        .order_by(EmailOtp.id.desc())
        .first()
    )
    if otp:
        otp.used_at = _utcnow()
        return True
    return False


def get_optional_user(
    authorization: str | None = Header(default=None),
    veritas_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> User | None:
    now = _utcnow()
    idle_cutoff = now - timedelta(minutes=settings.session_idle_minutes)

    if authorization and authorization.lower().startswith("bearer "):
        payload = decode_access_token(authorization.split(" ", 1)[1].strip())
        if payload:
            sid = payload.get("sid")
            if sid is not None:
                sess = db.query(UserSession).filter(UserSession.id == int(sid), UserSession.is_revoked.is_(False)).first()
                if not sess or _as_utc(sess.expires_at) < now or _as_utc(sess.last_active_at) < idle_cutoff:
                    return None
                sess.last_active_at = now
                db.commit()
            return (
                db.query(User)
                .filter(User.id == int(payload["sub"]), User.is_active.is_(True), User.suspended_permanently.is_(False))
                .first()
            )
        return None

    if veritas_session:
        sess = (
            db.query(UserSession)
            .filter(UserSession.token_hash == hash_token(veritas_session), UserSession.is_revoked.is_(False))
            .first()
        )
        if sess:
            if _as_utc(sess.expires_at) < now or _as_utc(sess.last_active_at) < idle_cutoff:
                sess.is_revoked = True
                db.commit()
                return None
            sess.last_active_at = now
            user = db.query(User).filter(User.id == sess.user_id, User.is_active.is_(True), User.suspended_permanently.is_(False)).first()
            db.commit()
            return user
    return None


def require_user(user: User | None = Depends(get_optional_user)) -> User:
    if not user:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


def require_verified_2fa_user(user: User = Depends(require_user)) -> User:
    if user.suspended_permanently:
        raise HTTPException(status_code=403, detail="This account is permanently suspended.")
    if not user.email_verified:
        raise HTTPException(status_code=403, detail="Verify your email address first.")
    if not user.two_fa_enabled:
        raise HTTPException(status_code=403, detail="Enable two-step verification on /account before using the platform.")
    if user.role in {"moderator", "admin"} and user.two_fa_method != "totp":
        raise HTTPException(status_code=403, detail="Moderator and Admin accounts must use an authenticator app (TOTP).")
    return user


def require_posting_allowed(user: User = Depends(require_verified_2fa_user)) -> User:
    if user.posting_frozen:
        raise HTTPException(status_code=403, detail="Posting is frozen pending review of your third alert / appeal.")
    return user


def require_moderator(user: User = Depends(require_verified_2fa_user)) -> User:
    if user.role not in {"moderator", "admin"}:
        raise HTTPException(status_code=403, detail="Moderator access required")
    return user


def require_admin(user: User = Depends(require_verified_2fa_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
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
            relevant_count=sum(1 for r in visible_reviews if r.relevance == "relevant"),
            not_relevant_count=sum(1 for r in visible_reviews if r.relevance == "not_relevant"),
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
    now = _utcnow()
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


# --- Public Health & Rules ---

@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    db_kind = "sqlite" if settings.database_url.startswith("sqlite") else "postgresql"
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        database=db_kind,
        live_providers_enabled=settings.live_providers_enabled,
    )


@app.get("/api/rules", response_model=list[RuleVersionOut])
def list_rules(db: Session = Depends(get_db)) -> list[RuleVersionOut]:
    return [RuleVersionOut.model_validate(r) for r in db.query(RuleVersion).order_by(RuleVersion.id.desc()).all()]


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


# --- Registration, Auth, 2FA, Sessions & Recovery ---

@app.post("/api/auth/register", response_model=RegisterResponse, status_code=status.HTTP_201_CREATED)
async def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)) -> RegisterResponse:
    _enforce_rate_limit(request, bucket="auth", limit=15)
    if not payload.accepted_rules:
        raise HTTPException(status_code=400, detail="You must accept the published rules to register.")
    if not await verify_turnstile(payload.turnstile_token, request.client.host if request.client else None):
        raise HTTPException(status_code=400, detail="Bot check failed.")

    email = payload.email.strip().lower()
    if "@" not in email or is_disposable_email(email):
        raise HTTPException(status_code=400, detail="Disposable or invalid email addresses are not accepted.")

    pw_err = validate_password_policy(payload.password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)

    fp = fingerprint_email(email)
    if db.query(BannedEmail).filter(BannedEmail.email_fingerprint == fp).first():
        # Generic message so banned/existing status isn't leaked via enumeration.
        return RegisterResponse(message=GENERIC_AUTH_MSG)

    if db.query(User).filter(User.email == email).first():
        return RegisterResponse(message=GENERIC_AUTH_MSG)

    raw_token = generate_token(24)
    user = User(
        email=email,
        name=payload.name.strip(),
        password_hash=hash_password(payload.password),
        role="user",
        email_verified=False,
        verification_token=hash_token(raw_token),
        verification_expires_at=_utcnow() + timedelta(minutes=30),
        accepted_rules_version="2.0",
    )
    db.add(user)
    db.flush()
    _log_event(db, user.id, "register", "Account created; verification link issued (30m expiry)")
    db.commit()
    return RegisterResponse(
        message=GENERIC_AUTH_MSG,
        dev_verification_token=raw_token if settings.environment != "production" else None,
    )


@app.post("/api/auth/verify-email", response_model=UserOut)
def verify_email(payload: VerifyEmailRequest, db: Session = Depends(get_db)) -> UserOut:
    t_hash = hash_token(payload.token)
    user = db.query(User).filter(User.verification_token == t_hash).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid or already-used verification link.")
    if user.verification_expires_at and _as_utc(user.verification_expires_at) < _utcnow():
        raise HTTPException(status_code=400, detail="Verification link expired (30-minute limit).")
    user.email_verified = True
    user.verification_token = None
    user.verification_expires_at = None
    _log_event(db, user.id, "email_verified", "Email verified via single-use link")
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@app.post("/api/auth/login", response_model=AuthResponse)
async def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> AuthResponse:
    _enforce_rate_limit(request, bucket="login", limit=20)
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if user.suspended_permanently:
        raise HTTPException(status_code=403, detail="This account is permanently suspended.")

    now = _utcnow()
    if user.locked_until and _as_utc(user.locked_until) > now:
        raise HTTPException(status_code=429, detail="Too many failed attempts. Try again in 15 minutes.")

    if user.failed_login_attempts >= 5:
        if not await verify_turnstile(payload.turnstile_token, request.client.host if request.client else None):
            return AuthResponse(status="bot_check_required", message="Bot check required after repeated failed logins.")

    ok, needs_rehash = verify_password(payload.password, user.password_hash)
    if not ok:
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= 8:
            user.locked_until = now + timedelta(minutes=15)
            _log_event(db, user.id, "account_locked", "Locked for 15 minutes after repeated failed logins")
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    if needs_rehash:
        user.password_hash = hash_password(payload.password)

    if not user.email_verified:
        raise HTTPException(status_code=403, detail="Verify your email before signing in.")

    device_id = (payload.device_id or request.headers.get("x-device-id") or "default")[:128]
    device_label = (payload.device_label or request.headers.get("user-agent") or "Browser")[:200]

    # Issue a session so user can complete mandatory 2FA setup if not yet enabled.
    if not user.two_fa_enabled:
        user.failed_login_attempts = 0
        user.locked_until = None
        token = _create_session(response, request, db, user, device_id, device_label)
        _log_event(db, user.id, "login_2fa_setup_required", "Signed in to complete mandatory 2FA setup")
        db.commit()
        return AuthResponse(
            status="2fa_setup_required",
            message="Please enable two-step verification before using the platform.",
            access_token=token,
            user=UserOut.model_validate(user),
        )

    # 2FA is enabled: require code (or recovery code).
    if not payload.otp_code and not payload.recovery_code:
        dev_otp = None
        if user.two_fa_method == "email":
            code = generate_email_otp()
            db.add(EmailOtp(user_id=user.id, code_hash=hash_token(code), purpose="login", expires_at=now + timedelta(minutes=5)))
            db.commit()
            dev_otp = code if settings.environment != "production" else None
        return AuthResponse(
            status="2fa_required",
            message="Enter your 6-digit two-step verification code or a recovery code.",
            dev_email_otp=dev_otp,
        )

    if not _consume_second_factor(db, user, payload.otp_code, payload.recovery_code):
        user.failed_login_attempts += 1
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid or expired verification code.")

    user.failed_login_attempts = 0
    user.locked_until = None
    token = _create_session(response, request, db, user, device_id, device_label)
    _log_event(db, user.id, "login_success", f"Login from device {device_id[:16]}")
    db.commit()
    return AuthResponse(status="authenticated", access_token=token, user=UserOut.model_validate(user))


@app.post("/api/auth/logout")
def logout(
    response: Response,
    veritas_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> dict:
    if veritas_session:
        sess = db.query(UserSession).filter(UserSession.token_hash == hash_token(veritas_session)).first()
        if sess:
            sess.is_revoked = True
            db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"ok": True}


@app.post("/api/auth/forgot-password")
async def forgot_password(payload: ForgotPasswordRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    _enforce_rate_limit(request, bucket="reset", limit=10)
    if not await verify_turnstile(payload.turnstile_token, request.client.host if request.client else None):
        raise HTTPException(status_code=400, detail="Bot check failed.")
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    dev_token = None
    if user and not user.suspended_permanently:
        raw = generate_token(24)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw),
                expires_at=_utcnow() + timedelta(minutes=15),
            )
        )
        _log_event(db, user.id, "password_reset_requested", "Reset link issued (15m expiry)")
        db.commit()
        dev_token = raw if settings.environment != "production" else None
    return {"message": GENERIC_AUTH_MSG, "dev_reset_token": dev_token}


@app.post("/api/auth/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)) -> dict:
    pw_err = validate_password_policy(payload.new_password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)
    rec = (
        db.query(PasswordResetToken)
        .filter(
            PasswordResetToken.token_hash == hash_token(payload.token),
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at >= _utcnow(),
        )
        .first()
    )
    if not rec:
        raise HTTPException(status_code=400, detail="Invalid or expired reset link.")
    user = db.query(User).filter(User.id == rec.user_id).first()
    if not user:
        raise HTTPException(status_code=400, detail="Invalid reset link.")
    rec.used_at = _utcnow()
    user.password_hash = hash_password(payload.new_password)
    _revoke_all_sessions(db, user.id)
    _log_event(db, user.id, "password_reset_completed", "Password updated and all sessions revoked; 2FA remains enforced")
    db.commit()
    return {"message": "Password updated. All devices signed out; sign in again with two-step verification."}


@app.get("/api/auth/me", response_model=UserOut)
def me(user: User = Depends(require_user)) -> UserOut:
    return UserOut.model_validate(user)


# --- Two-Factor Setup & Account Controls ---

@app.post("/api/account/2fa/setup", response_model=TwoFactorSetupResponse)
def setup_2fa(
    method: Literal["totp", "email"] = Query(default="totp"),
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> TwoFactorSetupResponse:
    if user.role in {"moderator", "admin"} and method != "totp":
        raise HTTPException(status_code=400, detail="Moderator and Admin accounts must use an authenticator app (TOTP).")
    if method == "totp":
        secret = generate_totp_secret()
        user.totp_secret = secret
        db.commit()
        return TwoFactorSetupResponse(method="totp", secret=secret, otpauth_uri=make_totp_uri(secret, user.email))

    code = generate_email_otp()
    db.add(EmailOtp(user_id=user.id, code_hash=hash_token(code), purpose="setup", expires_at=_utcnow() + timedelta(minutes=5)))
    db.commit()
    return TwoFactorSetupResponse(
        method="email",
        dev_email_code=code if settings.environment != "production" else None,
    )


@app.post("/api/account/2fa/confirm", response_model=TwoFactorConfirmResponse)
def confirm_2fa(
    payload: TwoFactorConfirmRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> TwoFactorConfirmResponse:
    if payload.method == "totp":
        if not user.totp_secret:
            raise HTTPException(status_code=400, detail="Start TOTP setup first.")
        ctr = verify_totp_code(user.totp_secret, payload.code, last_used_counter=user.totp_last_counter)
        if ctr is None:
            raise HTTPException(status_code=400, detail="Invalid authenticator code.")
        user.totp_last_counter = ctr
    else:
        otp = (
            db.query(EmailOtp)
            .filter(
                EmailOtp.user_id == user.id,
                EmailOtp.code_hash == hash_token(payload.code.strip()),
                EmailOtp.used_at.is_(None),
                EmailOtp.expires_at >= _utcnow(),
            )
            .first()
        )
        if not otp:
            raise HTTPException(status_code=400, detail="Invalid or expired email code.")
        otp.used_at = _utcnow()

    user.two_fa_enabled = True
    user.two_fa_method = payload.method
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user.id).delete()
    codes = generate_recovery_codes(10)
    for c in codes:
        db.add(RecoveryCode(user_id=user.id, code_hash=hash_token(c)))
    _log_event(db, user.id, "2fa_enabled", f"2FA enabled via {payload.method}")
    db.commit()
    return TwoFactorConfirmResponse(enabled=True, method=payload.method, recovery_codes=codes)


@app.get("/api/account/sessions", response_model=list[SessionOut])
def list_sessions(db: Session = Depends(get_db), user: User = Depends(require_user)) -> list[SessionOut]:
    rows = (
        db.query(UserSession)
        .filter(UserSession.user_id == user.id, UserSession.is_revoked.is_(False))
        .order_by(UserSession.last_active_at.desc())
        .all()
    )
    return [SessionOut.model_validate(s) for s in rows]


@app.delete("/api/account/sessions/{session_id}")
def revoke_session(session_id: int, db: Session = Depends(get_db), user: User = Depends(require_user)) -> dict:
    sess = db.query(UserSession).filter(UserSession.id == session_id, UserSession.user_id == user.id).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found")
    sess.is_revoked = True
    _log_event(db, user.id, "session_revoked", f"Revoked session #{session_id}")
    db.commit()
    return {"ok": True}


@app.post("/api/account/change-password")
def change_password(payload: ChangePasswordRequest, db: Session = Depends(get_db), user: User = Depends(require_verified_2fa_user)) -> dict:
    ok, _ = verify_password(payload.current_password, user.password_hash)
    if not ok:
        raise HTTPException(status_code=401, detail="Current password is incorrect.")
    if not _consume_second_factor(db, user, payload.otp_code):
        raise HTTPException(status_code=401, detail="Valid two-step verification code required.")
    pw_err = validate_password_policy(payload.new_password)
    if pw_err:
        raise HTTPException(status_code=400, detail=pw_err)
    user.password_hash = hash_password(payload.new_password)
    _revoke_all_sessions(db, user.id)
    _log_event(db, user.id, "password_changed", "Password changed; all sessions revoked")
    db.commit()
    return {"ok": True}


@app.get("/api/account/alerts", response_model=list[AlertOut])
def my_alerts(db: Session = Depends(get_db), user: User = Depends(require_user)) -> list[AlertOut]:
    rows = db.query(Alert).filter(Alert.user_id == user.id).order_by(Alert.created_at.desc()).all()
    return [AlertOut.model_validate(a) for a in rows]


@app.post("/api/account/alerts/{alert_id}/appeal", response_model=AlertOut)
def appeal_alert(
    alert_id: int,
    payload: AlertAppealRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> AlertOut:
    alert = db.query(Alert).filter(Alert.id == alert_id, Alert.user_id == user.id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    if alert.status != "active":
        raise HTTPException(status_code=400, detail="Alert cannot be appealed in its current status.")
    if _as_utc(alert.appeal_deadline) < _utcnow():
        raise HTTPException(status_code=400, detail="The 7-day appeal window has closed.")
    alert.status = "appealed"
    alert.appeal_reason = payload.reason.strip()
    _log_event(db, user.id, "alert_appealed", f"Appealed alert #{alert.alert_number}")
    db.commit()
    db.refresh(alert)
    return AlertOut.model_validate(alert)


@app.get("/api/account/export")
def export_my_data(db: Session = Depends(get_db), user: User = Depends(require_user)) -> dict:
    return {
        "user": {
            "id": user.id,
            "name": user.name,
            "role": user.role,
            "email_verified": user.email_verified,
            "two_fa_enabled": user.two_fa_enabled,
            "created_at": user.created_at.isoformat(),
        },
        "reviews": [ReviewOut.model_validate(r).model_dump(mode="json") for r in db.query(Review).filter(Review.user_id == user.id).all()],
        "comments": [CommentOut.model_validate(c).model_dump(mode="json") for c in db.query(Comment).filter(Comment.user_id == user.id).all()],
        "proof_votes": [ProofVoteOut.model_validate(v).model_dump(mode="json") for v in db.query(ProofVote).filter(ProofVote.user_id == user.id).all()],
        "alerts": [AlertOut.model_validate(a).model_dump(mode="json") for a in db.query(Alert).filter(Alert.user_id == user.id).all()],
    }


@app.delete("/api/account")
def delete_my_account(
    payload: DeleteAccountRequest,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(require_verified_2fa_user),
) -> dict:
    ok, _ = verify_password(payload.password, user.password_hash)
    if not ok or not _consume_second_factor(db, user, payload.otp_code):
        raise HTTPException(status_code=401, detail="Password and valid 2FA code required to delete account.")
    if user.alert_count >= 3 or user.suspended_permanently:
        fp = fingerprint_email(user.email)
        if not db.query(BannedEmail).filter(BannedEmail.email_fingerprint == fp).first():
            db.add(BannedEmail(email_fingerprint=fp, reason="Retained ban fingerprint after account deletion."))
    db.delete(user)
    db.commit()
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"deleted": True}


# --- Paper Verification (Requires Verified + 2FA User) ---

@app.post("/api/papers/verify", response_model=PaperDetailOut, status_code=status.HTTP_201_CREATED)
async def verify_paper_endpoint(
    payload: VerifyPaperRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_verified_2fa_user),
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
    paper = _persist_verified_result(db, result, submitted_by_id=user.id)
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
    user: User = Depends(require_posting_allowed),
) -> PaperDetailOut:
    _enforce_rate_limit(request, user=user, bucket="upload", limit=10)
    _enforce_new_account_limit(db, user)
    pdf_filename = None
    pdf_sha = None
    lookup_query = proof_url.strip()

    if file is not None and file.filename:
        raw = await file.read()
        if len(raw) > 15 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="PDF exceeds 15 MB limit.")
        if not raw.startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail="Only valid PDF files are accepted.")
        pdf_filename = file.filename[:255]
        extracted_id, _, pdf_sha = extract_identifier_from_pdf_bytes(raw)
        if detect_identifier(lookup_query)[1] not in {"doi", "arxiv"} and extracted_id:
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
    user: User = Depends(require_verified_2fa_user),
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
    _: User = Depends(require_verified_2fa_user),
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
def get_paper(paper_id: int, db: Session = Depends(get_db), _: User = Depends(require_verified_2fa_user)) -> PaperDetailOut:
    return _build_paper_detail(db, paper_id)


@app.get("/api/papers/{paper_id}/related", response_model=list[RelatedPaperOut])
async def get_related_papers(
    paper_id: int,
    use_live: bool | None = Query(default=None),
    limit: int = Query(default=5, ge=1, le=10),
    db: Session = Depends(get_db),
    _: User = Depends(require_verified_2fa_user),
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
    user: User = Depends(require_posting_allowed),
) -> ProofVoteOut:
    _enforce_rate_limit(request, user=user, bucket="write")
    _enforce_new_account_limit(db, user)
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
    user: User = Depends(require_posting_allowed),
) -> ReviewOut:
    _enforce_rate_limit(request, user=user, bucket="write")
    _enforce_new_account_limit(db, user)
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
    user: User = Depends(require_posting_allowed),
) -> CommentOut:
    _enforce_rate_limit(request, user=user, bucket="write")
    _enforce_new_account_limit(db, user)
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
    user: User = Depends(require_verified_2fa_user),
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


@app.post("/api/appeals", response_model=AppealOut, status_code=status.HTTP_201_CREATED)
def create_appeal(
    payload: AppealCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_verified_2fa_user),
) -> AppealOut:
    action = db.query(ModerationAction).filter(ModerationAction.id == payload.action_id).first()
    if not action:
        raise HTTPException(status_code=404, detail="Moderation action not found")
    appeal = Appeal(action_id=action.id, user_id=user.id, author_name=user.name, reason=payload.reason.strip(), status="open")
    db.add(appeal)
    db.commit()
    db.refresh(appeal)
    return AppealOut.model_validate(appeal)


# --- Moderator & Three-Alert Rule ---

@app.get("/api/moderator/queue")
def moderator_queue(db: Session = Depends(get_db), _: User = Depends(require_moderator)) -> dict:
    return {
        "reports": [ReportOut.model_validate(r) for r in db.query(Report).filter(Report.status == "open").all()],
        "disputes": [ProofVoteOut.model_validate(d) for d in db.query(ProofVote).filter(ProofVote.verdict == "dispute", ProofVote.status == "open").all()],
        "appeals": [AppealOut.model_validate(a) for a in db.query(Appeal).filter(Appeal.status == "open").all()],
        "alert_appeals": [AlertOut.model_validate(a) for a in db.query(Alert).filter(Alert.status == "appealed").all()],
    }


@app.post("/api/moderator/alerts", response_model=AlertOut, status_code=status.HTTP_201_CREATED)
def issue_alert(
    payload: AlertCreate,
    db: Session = Depends(get_db),
    mod: User = Depends(require_moderator),
) -> AlertOut:
    target_user = db.query(User).filter(User.id == payload.user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="Target user not found.")
    next_num = min(3, target_user.alert_count + 1)
    target_user.alert_count = next_num
    if next_num == 3:
        target_user.posting_frozen = True

    alert = Alert(
        user_id=target_user.id,
        moderator_id=mod.id,
        target_type=payload.target_type,
        target_id=payload.target_id,
        alert_number=next_num,
        reason=payload.reason.strip(),
        evidence_url=str(payload.evidence_url),
        status="active",
        appeal_deadline=_utcnow() + timedelta(days=7),
    )
    db.add(alert)
    db.add(
        ModerationAction(
            moderator_id=mod.id,
            moderator_name=mod.name,
            target_type=payload.target_type,
            target_id=payload.target_id,
            affected_user_id=target_user.id,
            action=f"alert_{next_num}",
            rule_slug="alert-rule",
            reason=f"Alert #{next_num}: {payload.reason.strip()} (evidence: {payload.evidence_url})",
        )
    )
    _log_event(db, target_user.id, f"alert_{next_num}_issued", f"Issued by moderator #{mod.id}")
    db.commit()
    db.refresh(alert)
    return AlertOut.model_validate(alert)


@app.post("/api/moderator/alerts/{alert_id}/resolve", response_model=AlertOut)
def resolve_alert_appeal(
    alert_id: int,
    payload: AlertResolveRequest,
    db: Session = Depends(get_db),
    mod: User = Depends(require_moderator),
) -> AlertOut:
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    if alert.moderator_id == mod.id:
        raise HTTPException(status_code=403, detail="A different moderator must review this appeal.")
    target_user = db.query(User).filter(User.id == alert.user_id).first()
    alert.status = payload.decision
    alert.appeal_moderator_id = mod.id
    alert.appeal_response = payload.response.strip()

    if target_user:
        if payload.decision == "overturned":
            target_user.alert_count = max(0, target_user.alert_count - 1)
            if target_user.alert_count < 3:
                target_user.posting_frozen = False
        elif payload.decision == "final" and alert.alert_number >= 3:
            target_user.suspended_permanently = True
            target_user.posting_frozen = True
            _revoke_all_sessions(db, target_user.id)
            fp = fingerprint_email(target_user.email)
            if not db.query(BannedEmail).filter(BannedEmail.email_fingerprint == fp).first():
                db.add(BannedEmail(email_fingerprint=fp, reason="Permanent suspension after third confirmed alert."))

    db.add(
        ModerationAction(
            moderator_id=mod.id,
            moderator_name=mod.name,
            target_type=alert.target_type,
            target_id=alert.target_id,
            affected_user_id=alert.user_id,
            action=f"alert_appeal_{payload.decision}",
            rule_slug="alert-rule",
            reason=payload.response.strip(),
        )
    )
    db.commit()
    db.refresh(alert)
    return AlertOut.model_validate(alert)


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
        model = Comment if payload.target_type == "comment" else Review if payload.target_type == "review" else None
        if model:
            item = db.query(model).filter(model.id == payload.target_id).first()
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


# --- Admin Role Management ---

@app.post("/api/admin/users/{user_id}/role", response_model=UserOut)
def update_user_role(
    user_id: int,
    payload: RoleUpdateRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> UserOut:
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    target.role = payload.role
    _log_event(db, target.id, "role_changed", f"Role set to {payload.role} by admin #{admin.id}")
    db.commit()
    db.refresh(target)
    return UserOut.model_validate(target)
