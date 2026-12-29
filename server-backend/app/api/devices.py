"""Elder Device Endpoints (X-Device-Id + X-Device-Token authenticated)."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_db
from app.core.security import generate_device_token, get_current_device
from app.core.ttl_store import get_ttl_store
from app.models.entities import (
    AppAudit,
    Community,
    DeviceBindingLog,
    ElderDevice,
    RemoteCommand,
    SecurityEvent,
)
from app.schemas.device import (
    AppScanReq,
    BindCodeReq,
    DeviceHeartbeatReq,
    DeviceRegisterReq,
    DynamicEventReportReq,
    serialize_audit,
    serialize_command,
    serialize_device,
    serialize_event,
)
from app.services.detection_pipeline import (
    analyze_app_static_pipeline,
    analyze_dynamic_event_pipeline,
)
from app.services.intelligence import (
    aggregate_threat_intelligence_from_audit,
    aggregate_threat_intelligence_from_event,
    compute_cost_metrics,
    recalculate_device_health_score,
)
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/devices", tags=["Elder Device API"])


@router.post("/register")
async def register_elder_device(req: DeviceRegisterReq, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    """Registers a new elder device or rotates token for an existing device_uid."""
    res = await db.execute(select(ElderDevice).where(ElderDevice.device_uid == req.device_uid.strip()))
    device = res.scalar_one_or_none()
    raw_token, token_hash = generate_device_token()

    comm_id = req.community_id
    if comm_id is None:
        default_comm = (await db.execute(select(Community).order_by(Community.id.asc()))).scalars().first()
        comm_id = default_comm.id if default_comm else None

    if device:
        device.device_token_hash = token_hash
        device.elder_name = req.elder_name.strip() or device.elder_name
        device.device_model = req.device_model.strip() or device.device_model
        device.os_version = req.os_version.strip() or device.os_version
        if req.community_id is not None:
            device.community_id = req.community_id
        device.last_seen_at = datetime.now(timezone.utc)
    else:
        device = ElderDevice(
            device_uid=req.device_uid.strip(),
            device_token_hash=token_hash,
            elder_name=req.elder_name.strip() or "家中长辈",
            device_model=req.device_model.strip() or "Android 手机",
            os_version=req.os_version.strip(),
            community_id=comm_id,
            guard_enabled=False,
            health_score=100,
        )
        db.add(device)
    await db.flush()

    ttl_store = get_ttl_store()
    await ttl_store.set_device_online(str(device.id), device.guard_enabled, get_settings().device_heartbeat_ttl_seconds)

    return {
        "ok": True,
        "device": serialize_device(device, online=True),
        "device_token": raw_token,
    }


@router.post("/bind-code")
async def generate_bind_code(
    req: BindCodeReq = BindCodeReq(),
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Generates a 10-minute TTL (600s) one-time 6-digit family bind code stored in TTLStore/Redis."""
    settings = get_settings()
    ttl_store = get_ttl_store()
    code, expires_in = await ttl_store.issue_bind_code(
        device_id=str(device.id),
        elder_name=device.elder_name,
        ttl_seconds=settings.bind_code_ttl_seconds,
        force_refresh=req.force_refresh,
    )

    masked = f"{code[:2]}**{code[-2:]}"
    db.add(
        DeviceBindingLog(
            device_id=device.id,
            actor_user_id=None,
            action="CODE_GENERATED",
            code_masked=masked,
            detail=f"长辈端生成 6 位时效绑定码 (TTL={expires_in}s)",
        )
    )
    await db.flush()

    return {
        "ok": True,
        "bind_code": code,
        "expires_in": expires_in,
        "expires_at": int(time.time()) + expires_in,
    }


@router.post("/heartbeat")
async def device_heartbeat(
    req: DeviceHeartbeatReq,
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    settings = get_settings()
    ttl_store = get_ttl_store()
    await ttl_store.set_device_online(str(device.id), req.guard_enabled, settings.device_heartbeat_ttl_seconds)

    state_changed = device.guard_enabled != req.guard_enabled
    device.guard_enabled = req.guard_enabled
    if req.device_model:
        device.device_model = req.device_model.strip()
    if req.elder_name:
        device.elder_name = req.elder_name.strip()
    device.last_seen_at = datetime.now(timezone.utc)
    await db.flush()

    blocked_res = await db.execute(
        select(AppAudit.package_name).where(
            AppAudit.device_id == device.id,
            AppAudit.control_status == "BLOCKED",
        )
    )
    blocked_packages = list(blocked_res.scalars().all())

    if state_changed:
        await ws_manager.notify_device_guardians_and_admins(
            db,
            device.id,
            {"type": "STATUS_UPDATE", "device": serialize_device(device, online=True)},
        )

    return {
        "ok": True,
        "online": True,
        "guard_enabled": bool(device.guard_enabled),
        "health_score": int(device.health_score),
        "blocked_packages": blocked_packages,
    }


@router.post("/apps/scan")
async def upload_device_app_scan(
    req: AppScanReq,
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    saved_audits: list[AppAudit] = []
    high_risk_audits: list[AppAudit] = []

    for app_in in req.apps:
        result = await analyze_app_static_pipeline(
            db=db,
            app_name=app_in.app_name,
            package_name=app_in.package_name,
            permissions=app_in.permissions,
            behaviors=app_in.sensitive_behaviors,
            is_sideloaded=app_in.is_sideloaded,
        )

        existing = (
            await db.execute(
                select(AppAudit).where(
                    AppAudit.device_id == device.id,
                    AppAudit.package_name == app_in.package_name,
                )
            )
        ).scalar_one_or_none()

        if existing:
            existing.app_name = app_in.app_name
            existing.version_name = app_in.version_name
            existing.installer_source = app_in.installer_source
            existing.is_sideloaded = app_in.is_sideloaded
            existing.permissions = list(app_in.permissions)
            existing.high_risk_perms = list(result["high_risk_perms"])
            existing.sensitive_behaviors = list(app_in.sensitive_behaviors)
            existing.blacklist_hit = app_in.blacklist_hit
            existing.ml_score = int(result["ml_score"])
            existing.ml_algorithm = str(result["ml_algorithm"])
            existing.ml_model_version = str(result["ml_model_version"])
            existing.feature_explanations = list(result["feature_explanations"])
            existing.llm_triggered = bool(result["llm_triggered"])
            existing.cache_hit = bool(result["cache_hit"])
            existing.risk_score = int(result["risk_score"])
            existing.risk_level = str(result["risk_level"])
            existing.analysis_engine = str(result["analysis_engine"])
            existing.summary = str(result["summary"])
            existing.mismatch_reason = str(result["mismatch_reason"])
            existing.elder_speech = str(result["elder_speech"])
            existing.child_advice = str(result["child_advice"])
            existing.updated_at = datetime.now(timezone.utc)
            audit_obj = existing
        else:
            audit_obj = AppAudit(
                device_id=device.id,
                package_name=app_in.package_name,
                app_name=app_in.app_name,
                version_name=app_in.version_name,
                installer_source=app_in.installer_source,
                is_sideloaded=app_in.is_sideloaded,
                permissions=list(app_in.permissions),
                high_risk_perms=list(result["high_risk_perms"]),
                sensitive_behaviors=list(app_in.sensitive_behaviors),
                blacklist_hit=app_in.blacklist_hit,
                ml_score=int(result["ml_score"]),
                ml_algorithm=str(result["ml_algorithm"]),
                ml_model_version=str(result["ml_model_version"]),
                feature_explanations=list(result["feature_explanations"]),
                llm_triggered=bool(result["llm_triggered"]),
                cache_hit=bool(result["cache_hit"]),
                risk_score=int(result["risk_score"]),
                risk_level=str(result["risk_level"]),
                analysis_engine=str(result["analysis_engine"]),
                summary=str(result["summary"]),
                mismatch_reason=str(result["mismatch_reason"]),
                elder_speech=str(result["elder_speech"]),
                child_advice=str(result["child_advice"]),
                control_status="NORMAL",
            )
            db.add(audit_obj)
        await db.flush()
        saved_audits.append(audit_obj)

        if audit_obj.risk_level in ("HIGH", "CRITICAL") and audit_obj.control_status != "TRUSTED":
            high_risk_audits.append(audit_obj)
            await aggregate_threat_intelligence_from_audit(db, audit_obj)

    health_score = await recalculate_device_health_score(db, device.id)
    saved_audits.sort(key=lambda a: a.risk_score, reverse=True)
    cost_metrics = compute_cost_metrics(saved_audits)

    payload = {
        "type": "SCAN_COMPLETED",
        "device_id": str(device.id),
        "health_score": health_score,
        "high_risk_count": len(high_risk_audits),
        "cost_metrics": cost_metrics,
        "top_risk_app": serialize_audit(high_risk_audits[0]) if high_risk_audits else None,
    }
    await ws_manager.notify_device_guardians_and_admins(db, device.id, payload)

    return {
        "ok": True,
        "health_score": health_score,
        "high_risk_count": len(high_risk_audits),
        "cost_metrics": cost_metrics,
        "apps": [serialize_audit(a) for a in saved_audits],
    }


@router.post("/events/report")
async def report_dynamic_event(
    req: DynamicEventReportReq,
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Reports real-time rogue behavior detected by AccessibilityService (with 6s TTL debounce)."""
    settings = get_settings()
    ttl_store = get_ttl_store()
    allowed = await ttl_store.acquire_event_throttle(
        str(device.id), req.package_name, req.event_type, settings.event_rate_limit_ttl_seconds
    )
    if not allowed:
        return {"ok": True, "throttled": True, "event": None, "health_score": int(device.health_score)}

    ai_res = await analyze_dynamic_event_pipeline(
        app_name=req.app_name,
        package_name=req.package_name,
        event_type=req.event_type,
        captured_text=req.captured_text,
        jump_chain=req.jump_chain,
    )

    event = SecurityEvent(
        device_id=device.id,
        package_name=req.package_name,
        app_name=req.app_name,
        event_type=req.event_type,
        risk_level=ai_res["risk_level"],
        title=ai_res["title"],
        captured_text=req.captured_text,
        jump_chain=req.jump_chain,
        ai_analysis=ai_res["ai_analysis"],
        elder_speech=ai_res["elder_speech"],
        analysis_engine=ai_res["analysis_engine"],
        handled=False,
    )
    db.add(event)
    await db.flush()

    await aggregate_threat_intelligence_from_event(db, event)
    health_score = await recalculate_device_health_score(db, device.id)

    ev_dict = serialize_event(event)
    notify_counts = await ws_manager.notify_device_guardians_and_admins(
        db,
        device.id,
        payload={"type": "NEW_EVENT", "device_id": str(device.id), "event": ev_dict, "health_score": health_score},
        admin_payload={
            "type": "ADMIN_THREAT_UPDATE",
            "event": {
                "id": event.id,
                "package_name": event.package_name,
                "app_name": event.app_name,
                "event_type": event.event_type,
                "risk_level": event.risk_level,
                "title": event.title,
                "created_at": event.created_at.isoformat(),
            },
        },
    )

    return {
        "ok": True,
        "throttled": False,
        "event": ev_dict,
        "health_score": health_score,
        **notify_counts,
    }


@router.get("/commands/pending")
async def get_pending_commands(
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = list(
        (
            await db.execute(
                select(RemoteCommand)
                .where(RemoteCommand.device_id == device.id, RemoteCommand.status.in_(["PENDING", "DELIVERED"]))
                .order_by(RemoteCommand.created_at.asc())
            )
        ).scalars().all()
    )
    return {"ok": True, "commands": [serialize_command(c) for c in rows]}


@router.post("/commands/{command_id}/ack")
async def ack_command(
    command_id: int,
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    cmd = await db.get(RemoteCommand, command_id)
    if not cmd or cmd.device_id != device.id:
        raise HTTPException(status_code=404, detail="指令不存在或不属于当前设备")
    cmd.status = "ACKED"
    cmd.acked_at = datetime.now(timezone.utc)
    await db.flush()

    await ws_manager.notify_device_guardians_and_admins(
        db,
        device.id,
        {"type": "COMMAND_ACKED", "command_id": cmd.id, "device_id": str(device.id)},
    )
    return {"ok": True, "command": serialize_command(cmd)}
