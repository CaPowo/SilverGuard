"""Global Admin Community Threat Intelligence, Audit Logs & Policy Endpoints (`role == ADMIN` only)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import require_admin
from app.core.ttl_store import get_ttl_store
from app.ml.registry import model_registry
from app.models.entities import (
    AdminAuditLog,
    AppAudit,
    ElderDevice,
    SecurityEvent,
    ThreatIntelligence,
    User,
)
from app.schemas.admin import (
    SystemPolicyUpdateReq,
    ThreatVerdictReq,
    serialize_threat,
)
from app.schemas.device import serialize_device, serialize_event
from app.services.detection_pipeline import public_policy_view, save_runtime_policy_to_db
from app.services.intelligence import build_admin_intelligence_overview

router = APIRouter(prefix="/api/admin", tags=["Global Admin Intelligence & Governance"])


@router.get("/intelligence/overview")
async def get_global_intelligence_overview(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    data = await build_admin_intelligence_overview(db)
    return {
        "ok": True,
        "platform_metrics": data["platform_metrics"],
        "cost_funnel_metrics": data["cost_funnel_metrics"],
        "event_type_breakdown": data["event_type_breakdown"],
        "top_threats": [serialize_threat(t) for t in data["top_threats"]],
        "recent_high_risk_events": [serialize_event(e) for e in data["recent_high_risk_events"]],
    }


@router.get("/intelligence/threats")
async def list_community_threats(
    verdict: str | None = None,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(ThreatIntelligence).order_by(
        ThreatIntelligence.affected_device_count.desc(),
        ThreatIntelligence.total_event_count.desc(),
    )
    if verdict:
        stmt = stmt.where(ThreatIntelligence.community_verdict == verdict)
    rows = list((await db.execute(stmt.limit(100))).scalars().all())
    return {"ok": True, "threats": [serialize_threat(t) for t in rows]}


@router.patch("/intelligence/threats/{package_name}")
async def update_community_threat_verdict(
    package_name: str,
    req: ThreatVerdictReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    intel = (
        await db.execute(select(ThreatIntelligence).where(ThreatIntelligence.package_name == package_name))
    ).scalar_one_or_none()
    if not intel:
        raise HTTPException(status_code=404, detail="威胁情报库中未找到该包名")

    old_verdict = intel.community_verdict
    intel.community_verdict = req.community_verdict
    intel.verified_by = admin.id
    if req.note.strip():
        intel.latest_ai_summary = req.note.strip()

    # Data Flywheel: feed gold-standard ADMIN_CONFIRMED label into `app_feature_samples`!
    if req.community_verdict in ("CONFIRMED_ROGUE", "FALSE_POSITIVE"):
        latest_audit = (
            await db.execute(
                select(AppAudit)
                .where(AppAudit.package_name == package_name)
                .order_by(AppAudit.updated_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if latest_audit:
            await model_registry.upsert_feature_sample(
                db=db,
                package_name=latest_audit.package_name,
                app_name=latest_audit.app_name,
                permissions=list(latest_audit.permissions or []),
                behaviors=list(latest_audit.sensitive_behaviors or []),
                is_sideloaded=bool(latest_audit.is_sideloaded),
                label=1 if req.community_verdict == "CONFIRMED_ROGUE" else 0,
                label_source="ADMIN_CONFIRMED",
                sample_weight=1.00,
                is_verified=True,
            )

    db.add(
        AdminAuditLog(
            admin_user_id=admin.id,
            action="VERDICT_THREAT",
            target_type="threat_intelligence",
            target_id=package_name,
            before_state={"community_verdict": old_verdict},
            after_state={"community_verdict": req.community_verdict, "note": req.note},
        )
    )
    await db.flush()
    return {"ok": True, "threat": serialize_threat(intel)}


@router.get("/devices")
async def list_all_devices(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = list((await db.execute(select(ElderDevice).order_by(ElderDevice.last_seen_at.desc()).limit(200))).scalars().all())
    ttl_store = get_ttl_store()
    items = []
    for d in rows:
        online = bool(await ttl_store.get_device_online(str(d.id)))
        items.append(serialize_device(d, online=online))
    return {"ok": True, "devices": items}


@router.get("/events")
async def list_all_events(
    event_type: str | None = None,
    risk_level: str | None = None,
    limit: int = 100,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = select(SecurityEvent).order_by(SecurityEvent.created_at.desc())
    if event_type:
        stmt = stmt.where(SecurityEvent.event_type == event_type)
    if risk_level:
        stmt = stmt.where(SecurityEvent.risk_level == risk_level)
    rows = list((await db.execute(stmt.limit(min(limit, 300)))).scalars().all())
    return {"ok": True, "events": [serialize_event(e) for e in rows]}


@router.get("/audit-logs")
async def list_admin_audit_logs(
    limit: int = 100,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = list(
        (await db.execute(select(AdminAuditLog).order_by(AdminAuditLog.created_at.desc()).limit(min(limit, 200)))).scalars().all()
    )
    return {
        "ok": True,
        "logs": [
            {
                "id": r.id,
                "admin_user_id": str(r.admin_user_id) if r.admin_user_id else None,
                "action": r.action,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "before_state": r.before_state,
                "after_state": r.after_state,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.get("/config")
async def get_system_policy(_admin: User = Depends(require_admin)) -> dict[str, Any]:
    return {"ok": True, "policy": public_policy_view()}


@router.post("/config")
async def update_system_policy(
    req: SystemPolicyUpdateReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    before = public_policy_view()
    after = await save_runtime_policy_to_db(
        db=db,
        threshold_low=req.threshold_low,
        threshold_high=req.threshold_high,
        llm_api_key=req.llm_api_key,
        llm_base_url=req.llm_base_url,
        llm_model=req.llm_model,
    )
    db.add(
        AdminAuditLog(
            admin_user_id=admin.id,
            action="UPDATE_CONFIG",
            target_type="system_configs",
            target_id="detection_policy",
            before_state=before,
            after_state=after,
        )
    )
    await db.flush()
    return {"ok": True, "policy": after}
