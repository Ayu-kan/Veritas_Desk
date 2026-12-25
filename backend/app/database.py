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
    """Bring v1 SQLite tables (users, comments) in line with v2 models without losing existing users/papers."""
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    with engine.begin() as conn:
        if "users" in tables:
            user_cols = {col["name"] for col in insp.get_columns("users")}
            if "email_verified" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN email_verified BOOLEAN NOT NULL DEFAULT 0"))
                logger.info("Added users.email_verified column")
            if "verification_token" not in user_cols:
                conn.execute(text("ALTER TABLE users ADD COLUMN verification_token VARCHAR(128)"))
                logger.info("Added users.verification_token column")

        if "comments" in tables:
            comment_cols = {col["name"] for col in insp.get_columns("comments")}
            if "paper_id" not in comment_cols:
                # Old v1 comments table referenced claim_id; replace so v2 paper comments work.
                conn.execute(text("DROP TABLE comments"))
                logger.info("Replaced legacy claim-based comments table with paper-based comments table")

        if "papers" in tables:
            paper_cols = {col["name"] for col in insp.get_columns("papers")}
            if "abstract" not in paper_cols:
                conn.execute(text("ALTER TABLE papers ADD COLUMN abstract TEXT"))
                logger.info("Added papers.abstract column")
            if "title_match_note" not in paper_cols:
                conn.execute(text("ALTER TABLE papers ADD COLUMN title_match_note TEXT"))
                logger.info("Added papers.title_match_note column")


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
