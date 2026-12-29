"""
Application Settings powered by pydantic-settings.
Loads from server-backend/.env and environment variables.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    cors_origins: str = "*"

    # Primary PostgreSQL 18 async URL
    database_url: str = "postgresql+asyncpg://silverguard_app:silverguard_dev@127.0.0.1:5432/silverguard"
    db_echo: bool = False

    # TTL store: "memory" for pure Windows local dev, "redis" for Redis 7 production
    cache_backend: str = "memory"
    redis_url: str = "redis://127.0.0.1:6379/0"

    # Security / JWT
    jwt_secret: str = "dev-only-change-in-production-silverguard-secret-key-2026"
    jwt_algorithm: str = "HS256"
    jwt_access_expire_minutes: int = 120
    jwt_refresh_expire_days: int = 14

    # TTL parameters (seconds)
    bind_code_ttl_seconds: int = 600
    device_heartbeat_ttl_seconds: int = 45
    event_rate_limit_ttl_seconds: int = 6
    llm_cache_ttl_seconds: int = 86400

    # Active-learning two-threshold ML/LLM funnel
    ml_threshold_low: int = 35
    ml_threshold_high: int = 85

    # Stage 2 LLM (OpenAI-compatible)
    llm_api_key: str = ""
    llm_base_url: str = "https://api.deepseek.com/v1"
    llm_model: str = "deepseek-chat"

    # Bootstrap seed values
    admin_init_username: str = "admin"
    admin_init_password: str = "SilverAdmin!2026"
    admin_init_display_name: str = "社区反诈全局管理员"
    default_community_code: str = "DEMO_001"
    default_community_name: str = "示范社区"

    # Model artifacts directory
    model_artifacts_dir: str = str(BACKEND_ROOT / "artifacts" / "models")

    @property
    def cors_origin_list(self) -> list[str]:
        raw = self.cors_origins.strip()
        if raw == "*":
            return ["*"]
        return [o.strip() for o in raw.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    os.makedirs(settings.model_artifacts_dir, exist_ok=True)
    return settings
