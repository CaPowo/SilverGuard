"""Health Check & Communities Dictionary Endpoints."""
from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.ttl_store import get_ttl_store
from app.models.entities import Community
from app.services.detection_pipeline import public_policy_view

router = APIRouter(prefix="/api", tags=["System & Communities"])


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
    policy = public_policy_view()

    return {
        "ok": db_ok and cache_ok,
        "status": "ok" if (db_ok and cache_ok) else "degraded",
        "service": "SilverGuard Backend",
        "database_ok": db_ok,
        "cache_backend": ttl_store.backend_name,
        "cache_ok": cache_ok,
        **policy,
        "timestamp": time.time(),
    }


@router.get("/communities")
async def list_communities(db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    rows = list((await db.execute(select(Community).order_by(Community.id.asc()))).scalars().all())
    return {
        "ok": True,
        "communities": [
            {"id": c.id, "code": c.code, "name": c.name, "city": c.city, "district": c.district}
            for c in rows
        ],
    }
