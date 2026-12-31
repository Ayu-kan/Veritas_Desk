from __future__ import annotations

import logging
from collections.abc import Generator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)

_is_sqlite = settings.database_url.startswith("sqlite")
_connect_args = {"check_same_thread": False} if _is_sqlite else {}

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=not _is_sqlite,
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    pass


def _migrate_sqlite_legacy_schema() -> None:
    """Idempotently add new columns on existing SQLite tables without dropping user/paper data."""
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        if "users" in tables:
            user_cols = {col["name"] for col in insp.get_columns("users")}
            additions = [
                ("email_verified", "BOOLEAN NOT NULL DEFAULT 0"),
                ("verification_token", "VARCHAR(128)"),
                ("verification_expires_at", "DATETIME"),
                ("accepted_rules_version", "VARCHAR(32)"),
                ("two_fa_enabled", "BOOLEAN NOT NULL DEFAULT 0"),
                ("two_fa_method", "VARCHAR(16)"),
                ("totp_secret", "VARCHAR(128)"),
                ("totp_last_counter", "INTEGER"),
                ("failed_login_attempts", "INTEGER NOT NULL DEFAULT 0"),
                ("locked_until", "DATETIME"),
                ("alert_count", "INTEGER NOT NULL DEFAULT 0"),
                ("posting_frozen", "BOOLEAN NOT NULL DEFAULT 0"),
                ("suspended_permanently", "BOOLEAN NOT NULL DEFAULT 0"),
            ]
            for col_name, col_def in additions:
                if col_name not in user_cols:
                    conn.execute(text(f"ALTER TABLE users ADD COLUMN {col_name} {col_def}"))
                    logger.info("Added users.%s column", col_name)

        if "comments" in tables:
            comment_cols = {col["name"] for col in insp.get_columns("comments")}
            if "paper_id" not in comment_cols:
                conn.execute(text("DROP TABLE comments"))
                logger.info("Replaced legacy claim-based comments table")

        if "papers" in tables:
            paper_cols = {col["name"] for col in insp.get_columns("papers")}
            if "abstract" not in paper_cols:
                conn.execute(text("ALTER TABLE papers ADD COLUMN abstract TEXT"))
            if "title_match_note" not in paper_cols:
                conn.execute(text("ALTER TABLE papers ADD COLUMN title_match_note TEXT"))


def init_db() -> None:
    if not _is_sqlite:
        try:
            with engine.begin() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        except Exception as exc:  # pragma: no cover - requires live pgvector
            logger.warning("Could not enable pgvector extension: %s", exc)
    else:
        _migrate_sqlite_legacy_schema()
    Base.metadata.create_all(bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
