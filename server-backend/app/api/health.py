"""System Health & Communities Dictionary Endpoints (/api/v1)."""
from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.responses import ok_response
from app.core.ttl_store import get_ttl_store
from app.ml.registry import model_registry
from app.models.entities import Community
from app.services.llm_gateway import count_active_llm_providers
from app.services.policy_store import get_policy

router = APIRouter(prefix="/api/v1", tags=["Public · System & Communities"])


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    db_ok = False
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    ttl_store = get_ttl_store()
    cache_ok = await ttl_store.ping()
    policy = get_policy()
    active_llm_cnt = await count_active_llm_providers(db) if db_ok else 0

    return ok_response(
        {
            "status": "ok" if (db_ok and cache_ok) else "degraded",
            "service": "SilverGuard Backend v1",
            "database_ok": db_ok,
            "cache_backend": ttl_store.backend_name,
            "cache_ok": cache_ok,
            "active_algorithm": model_registry.active_scorer.algorithm,
            "active_model_version": model_registry.active_scorer.model_version,
            "threshold_low": int(policy["ml_threshold_low"]),
            "threshold_high": int(policy["ml_threshold_high"]),
            "active_llm_provider_count": active_llm_cnt,
            "timestamp": time.time(),
        }
    )


@router.get("/communities")
async def list_communities(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rows = list((await db.execute(select(Community).order_by(Community.id.asc()))).scalars().all())
    return ok_response(
        {
            "items": [
                {"id": c.id, "code": c.code, "name": c.name, "city": c.city, "district": c.district}
                for c in rows
            ]
        }
    )
