"""
Infrastructure Bootstrap Settings (.env only).
Operational knobs (ML thresholds, TTLs, rate limits) live in PostgreSQL `system_configs`.
Multi-provider LLM keys & routing live encrypted in PostgreSQL `llm_providers`.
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

    # Primary PostgreSQL 18 async connection
    database_url: str = "postgresql+asyncpg://silverguard_app:silverguard_dev@127.0.0.1:5432/silverguard"
    db_echo: bool = False

    # Pluggable TTL backend ("memory" for pure Windows dev, "redis" for Redis 7 prod)
    cache_backend: str = "memory"
    redis_url: str = "redis://127.0.0.1:6379/0"

    # Cryptographic bootstrap secrets
    jwt_secret: str = "dev-only-change-in-production-silverguard-jwt-secret-2026"
    app_master_key: str = "dev-only-change-in-production-silverguard-master-key-2026"
    jwt_algorithm: str = "HS256"
    jwt_access_expire_minutes: int = 120
    jwt_refresh_expire_days: int = 14

    # First-boot seed defaults
    admin_init_username: str = "admin"
    admin_init_password: str = "SilverAdmin!2026"
    admin_init_display_name: str = "社区反诈全局管理员"
    default_community_code: str = "DEMO_001"
    default_community_name: str = "示范社区"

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
