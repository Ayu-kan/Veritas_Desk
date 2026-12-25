from __future__ import annotations

import os
from dataclasses import dataclass, field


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
    log_level: str = os.getenv("LOG_LEVEL", "INFO")


settings = Settings()
