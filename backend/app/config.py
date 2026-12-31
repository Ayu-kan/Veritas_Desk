from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv() -> None:
    """Load key=value pairs from backend/.env or repo-root .env without overriding process env."""
    backend_dir = Path(__file__).resolve().parents[1]
    for env_path in (backend_dir / ".env", backend_dir.parent / ".env"):
        if not env_path.is_file():
            continue
        for raw_line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val


_load_dotenv()


@dataclass(frozen=True)
class Settings:
    app_name: str = "Veritas Papers"
    environment: str = os.getenv("ENVIRONMENT", "development")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./evidence.db")
    secret_key: str = os.getenv("SECRET_KEY", "dev-insecure-secret-change-in-production")
    token_ttl_seconds: int = int(os.getenv("TOKEN_TTL_SECONDS", "86400"))
    cors_origins: list[str] = field(
        default_factory=lambda: [
            origin.strip()
            for origin in os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
            if origin.strip()
        ]
    )
    semantic_scholar_api_key: str = os.getenv("SEMANTIC_SCHOLAR_API_KEY", "")
    live_providers_enabled: bool = os.getenv("LIVE_PROVIDERS_ENABLED", "false").lower() == "true"
    provider_timeout_seconds: float = float(os.getenv("PROVIDER_TIMEOUT_SECONDS", "8.0"))
    rate_limit_per_minute: int = int(os.getenv("RATE_LIMIT_PER_MINUTE", "30"))
    turnstile_secret_key: str = os.getenv("TURNSTILE_SECRET_KEY", "")
    session_idle_minutes: int = int(os.getenv("SESSION_IDLE_MINUTES", "30"))
    session_max_days: int = int(os.getenv("SESSION_MAX_DAYS", "7"))
    cookie_secure: bool = os.getenv("COOKIE_SECURE", "false").lower() == "true" or os.getenv("ENVIRONMENT", "development") == "production"
    new_account_daily_limit: int = int(os.getenv("NEW_ACCOUNT_DAILY_LIMIT", "5"))
    log_level: str = os.getenv("LOG_LEVEL", "INFO")


settings = Settings()
