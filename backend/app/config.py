from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    app_name: str = "Evidence Intelligence Platform"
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
    google_fact_check_api_key: str = os.getenv("GOOGLE_FACT_CHECK_API_KEY", "")
    semantic_scholar_api_key: str = os.getenv("SEMANTIC_SCHOLAR_API_KEY", "")
    web_search_api_url: str = os.getenv("WEB_SEARCH_API_URL", "")
    web_search_api_key: str = os.getenv("WEB_SEARCH_API_KEY", "")
    live_providers_enabled: bool = os.getenv("LIVE_PROVIDERS_ENABLED", "false").lower() == "true"
    provider_timeout_seconds: float = float(os.getenv("PROVIDER_TIMEOUT_SECONDS", "6.0"))
    redis_url: str = os.getenv("REDIS_URL", "")
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    # Embedding dimension kept compact for fast CPU cosine + pgvector compatibility.
    embedding_dim: int = int(os.getenv("EMBEDDING_DIM", "64"))


settings = Settings()
