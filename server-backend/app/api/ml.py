"""Global Admin Dedicated ML Feature Library, Multi-Algorithm Training & 5-Model Sandbox (/api/v1/admin/ml/*)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.responses import ApiError, ok_response, paginate_dict
from app.core.security import require_admin
from app.ml.features import FEATURE_LABELS_ZH, FEATURE_NAMES
from app.ml.registry import model_registry
from app.ml.scorers import ALL_ALGORITHMS
from app.models.entities import AdminAuditLog, AppFeatureSample, MlModelVersion, User
from app.schemas.admin import (
    FeatureSampleBulkReq,
    FeatureSampleCreateReq,
    PredictPreviewReq,
    TrainMlModelsReq,
    serialize_model_version,
    serialize_sample,
)

router = APIRouter(prefix="/api/v1/admin/ml", tags=["Global Admin · ML Feature Library & Registry"])


@router.get("/samples")
async def list_feature_samples(
    label: int | None = None,
    label_source: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    total_all = int((await db.execute(select(func.count(AppFeatureSample.id)))).scalar() or 0)
    rogue_cnt = int((await db.execute(select(func.count(AppFeatureSample.id)).where(AppFeatureSample.label == 1))).scalar() or 0)
    src_rows = (
        await db.execute(select(AppFeatureSample.label_source, func.count(AppFeatureSample.id)).group_by(AppFeatureSample.label_source))
    ).all()

    base = select(AppFeatureSample)
    cnt_q = select(func.count(AppFeatureSample.id))
    if label is not None:
        base = base.where(AppFeatureSample.label == label)
        cnt_q = cnt_q.where(AppFeatureSample.label == label)
    if label_source:
        base = base.where(AppFeatureSample.label_source == label_source)
        cnt_q = cnt_q.where(AppFeatureSample.label_source == label_source)

    filtered_total = int((await db.execute(cnt_q)).scalar() or 0)
    samples = list(
        (await db.execute(base.order_by(AppFeatureSample.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)))
        .scalars()
        .all()
    )

    paged = paginate_dict([serialize_sample(s) for s in samples], page, page_size, filtered_total)
    return ok_response(
        {
            "summary": {
                "total_samples": total_all,
                "rogue_samples": rogue_cnt,
                "benign_samples": total_all - rogue_cnt,
                "source_distribution": {src: int(cnt) for src, cnt in src_rows},
                "feature_dim": len(FEATURE_NAMES),
                "feature_labels": FEATURE_LABELS_ZH,
            },
            **paged,
        }
    )


@router.post("/samples")
async def add_feature_sample(
    req: FeatureSampleCreateReq,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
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
    return ok_response({"sample": serialize_sample(sample)})


@router.post("/samples/bulk")
async def bulk_import_feature_samples(
    req: FeatureSampleBulkReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    imported = 0
    for item in req.samples:
        await model_registry.upsert_feature_sample(
            db=db,
            package_name=item.package_name,
            app_name=item.app_name,
            permissions=item.permissions,
            behaviors=item.behaviors,
            is_sideloaded=item.is_sideloaded,
            label=item.label,
            label_source="ADMIN_CONFIRMED",
            sample_weight=1.00,
            is_verified=True,
        )
        imported += 1

    db.add(
        AdminAuditLog(
            admin_user_id=admin.id,
            action="BULK_IMPORT_SAMPLES",
            target_type="app_feature_samples",
            target_id=str(imported),
            before_state={},
            after_state={"imported_count": imported},
        )
    )
    await db.flush()
    return ok_response({"imported_count": imported}, message=f"已批量导入 {imported} 条特征样本")


@router.post("/train")
async def train_ml_models(
    req: TrainMlModelsReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        res = await model_registry.train_and_register_models(
            db=db,
            algorithms=req.algorithms,
            admin_user_id=admin.id,
            auto_activate_best=req.auto_activate_best,
        )
    except ValueError as exc:
        raise ApiError(400, "ML_INSUFFICIENT_SAMPLES", str(exc))

    return ok_response(
        {
            "sample_count": res["sample_count"],
            "best_model_id": res["best_model_id"],
            "active_algorithm": model_registry.active_scorer.algorithm,
            "active_model_version": model_registry.active_scorer.model_version,
            "trained_models": [serialize_model_version(m) for m in res["trained_models"]],
        }
    )


@router.get("/models")
async def list_ml_models(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = list((await db.execute(select(MlModelVersion).order_by(MlModelVersion.created_at.desc()))).scalars().all())
    return ok_response(
        {
            "supported_algorithms": list(ALL_ALGORITHMS),
            "active_algorithm": model_registry.active_scorer.algorithm,
            "active_model_version": model_registry.active_scorer.model_version,
            "items": [serialize_model_version(m) for m in rows],
        }
    )


@router.post("/models/{model_id}/activate")
async def activate_ml_model(
    model_id: int,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    try:
        model = await model_registry.activate_model(db, model_id, admin.id, log_action=True)
    except ValueError as exc:
        raise ApiError(404, "RESOURCE_NOT_FOUND", str(exc))
    return ok_response(
        {
            "active_algorithm": model_registry.active_scorer.algorithm,
            "active_model_version": model_registry.active_scorer.model_version,
            "model": serialize_model_version(model),
        }
    )


@router.post("/predict-preview")
async def predict_preview_sandbox(
    req: PredictPreviewReq,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Side-by-side 5-algorithm sandbox comparison for any app profile."""
    res = await model_registry.predict_preview_all_models(
        db=db,
        app_name=req.app_name,
        package_name=req.package_name,
        permissions=req.permissions,
        behaviors=req.behaviors,
        is_sideloaded=req.is_sideloaded,
    )
    return ok_response(res)
