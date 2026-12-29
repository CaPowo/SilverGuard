"""Global Admin Dedicated ML Feature Library & Multi-Algorithm Model Registry Endpoints."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import require_admin
from app.ml.features import FEATURE_LABELS_ZH, FEATURE_NAMES
from app.ml.registry import model_registry
from app.ml.scorers import ALL_ALGORITHMS
from app.models.entities import AppFeatureSample, MlModelVersion, User
from app.schemas.admin import (
    FeatureSampleCreateReq,
    TrainMlModelsReq,
    serialize_model_version,
    serialize_sample,
)

router = APIRouter(prefix="/api/admin/ml", tags=["ML Feature Library & Model Registry"])


@router.get("/samples")
async def list_feature_samples(
    label: int | None = None,
    label_source: str | None = None,
    limit: int = 100,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    total = int((await db.execute(select(func.count(AppFeatureSample.id)))).scalar() or 0)
    rogue_cnt = int((await db.execute(select(func.count(AppFeatureSample.id)).where(AppFeatureSample.label == 1))).scalar() or 0)
    benign_cnt = total - rogue_cnt

    src_rows = (
        await db.execute(select(AppFeatureSample.label_source, func.count(AppFeatureSample.id)).group_by(AppFeatureSample.label_source))
    ).all()
    source_dist = {src: int(cnt) for src, cnt in src_rows}

    stmt = select(AppFeatureSample).order_by(AppFeatureSample.updated_at.desc())
    if label is not None:
        stmt = stmt.where(AppFeatureSample.label == label)
    if label_source:
        stmt = stmt.where(AppFeatureSample.label_source == label_source)
    samples = list((await db.execute(stmt.limit(min(limit, 300)))).scalars().all())

    return {
        "ok": True,
        "summary": {
            "total_samples": total,
            "rogue_samples": rogue_cnt,
            "benign_samples": benign_cnt,
            "source_distribution": source_dist,
            "feature_dim": len(FEATURE_NAMES),
            "feature_labels": FEATURE_LABELS_ZH,
        },
        "samples": [serialize_sample(s) for s in samples],
    }


@router.post("/samples")
async def add_feature_sample(
    req: FeatureSampleCreateReq,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Manually ingests a known rogue or benign app into the dedicated ML training library."""
    sample = await model_registry.upsert_feature_sample(
        db=db,
        package_name=req.package_name,
        app_name=req.app_name,
        permissions=req.permissions,
        behaviors=req.behaviors,
        is_sideloaded=req.is_sideloaded,
        label=req.label,
        label_source="ADMIN_CONFIRMED",
        sample_weight=1.00,
        is_verified=True,
    )
    return {"ok": True, "sample": serialize_sample(sample)}


@router.post("/train")
async def train_ml_models(
    req: TrainMlModelsReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Trains & benchmarks one or multiple ML algorithms (LR/RF/GBDT/MLP) on `app_feature_samples`."""
    try:
        res = await model_registry.train_and_register_models(
            db=db,
            algorithms=req.algorithms,
            admin_user_id=admin.id,
            auto_activate_best=req.auto_activate_best,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    return {
        "ok": True,
        "sample_count": res["sample_count"],
        "best_model_id": res["best_model_id"],
        "active_algorithm": model_registry.active_scorer.algorithm,
        "active_model_version": model_registry.active_scorer.model_version,
        "trained_models": [serialize_model_version(m) for m in res["trained_models"]],
    }


@router.get("/models")
async def list_ml_models(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = list((await db.execute(select(MlModelVersion).order_by(MlModelVersion.created_at.desc()))).scalars().all())
    return {
        "ok": True,
        "supported_algorithms": list(ALL_ALGORITHMS),
        "active_algorithm": model_registry.active_scorer.algorithm,
        "active_model_version": model_registry.active_scorer.model_version,
        "models": [serialize_model_version(m) for m in rows],
    }


@router.post("/models/{model_id}/activate")
async def activate_ml_model(
    model_id: int,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Zero-downtime hot-swap of active Stage-1 ML model."""
    try:
        model = await model_registry.activate_model(db, model_id, admin.id, log_action=True)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {
        "ok": True,
        "active_algorithm": model_registry.active_scorer.algorithm,
        "active_model_version": model_registry.active_scorer.model_version,
        "model": serialize_model_version(model),
    }
