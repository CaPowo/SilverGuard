"""Elder Thin-Client Device Namespace (/api/v1/elder/*)."""
from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.responses import ApiError, ok_response
from app.core.security import generate_device_token, get_current_device
from app.core.ttl_store import get_ttl_store
from app.models.entities import (
    AppAudit,
    Community,
    DeviceBinding,
    DeviceBindingLog,
    ElderDevice,
    RemoteCommand,
    SecurityEvent,
    User,
)
from app.schemas.device import (
    AppScanReq,
    BindCodeReq,
    DeviceHeartbeatReq,
    DeviceRegisterReq,
    WindowTelemetryReq,
    serialize_audit,
    serialize_command,
    serialize_device,
)
from app.services.detection_pipeline import analyze_app_static_pipeline
from app.services.dynamic_brain import evaluate_window_telemetry
from app.services.intelligence import (
    aggregate_threat_intelligence_from_audit,
    compute_cost_metrics,
    recalculate_device_health_score,
)
from app.services.policy_store import get_policy
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1/elder", tags=["Elder Device API (Thin Client)"])


async def _get_bound_guardian_profiles(db: AsyncSession, device_id: Any) -> tuple[list[str], str, str]:
    rows = (
        await db.execute(
            select(User.display_name, User.username, User.avatar_data)
            .join(DeviceBinding, DeviceBinding.user_id == User.id)
            .where(DeviceBinding.device_id == device_id, DeviceBinding.status == "ACTIVE")
            .order_by(DeviceBinding.bound_at.asc())
        )
    ).all()
    names = [((dn or un or "家人").strip()) for dn, un, _ in rows]
    primary_name = names[0] if names else ""
    primary_avatar = next((av for _, _, av in rows if (av or "").strip()), "")
    return names, primary_name, primary_avatar


@router.post("/register")
async def register_elder_device(req: DeviceRegisterReq, db: AsyncSession = Depends(get_db)) -> dict[str, Any]:
    device = (
        await db.execute(select(ElderDevice).where(ElderDevice.device_uid == req.device_uid.strip()))
    ).scalar_one_or_none()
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

    policy = get_policy()
    await get_ttl_store().set_device_online(
        str(device.id), device.guard_enabled, int(policy["device_heartbeat_ttl_seconds"])
    )
    bound_names, primary_name, primary_avatar = await _get_bound_guardian_profiles(db, device.id)
    return ok_response(
        {
            "device": serialize_device(device, online=True),
            "device_token": raw_token,
            "bound_guardian_count": len(bound_names),
            "bound_guardians": bound_names,
            "primary_guardian_name": primary_name,
            "primary_guardian_avatar": primary_avatar,
            "overlay_auto_action_seconds": int(policy.get("overlay_auto_action_seconds", 10)),
        }
    )


@router.post("/bind-code")
async def generate_bind_code(
    req: BindCodeReq = BindCodeReq(),
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ttl_sec = int(get_policy()["bind_code_ttl_seconds"])
    code, expires_in = await get_ttl_store().issue_bind_code(
        device_id=str(device.id),
        elder_name=device.elder_name,
        ttl_seconds=ttl_sec,
        force_refresh=req.force_refresh,
    )
    db.add(
        DeviceBindingLog(
            device_id=device.id,
            actor_user_id=None,
            action="CODE_GENERATED",
            code_masked=f"{code[:2]}**{code[-2:]}",
            detail=f"长辈端生成 6 位时效绑定码 (TTL={expires_in}s)",
        )
    )
    await db.flush()
    return ok_response({"bind_code": code, "expires_in": expires_in, "expires_at": int(time.time()) + expires_in})


@router.post("/heartbeat")
async def device_heartbeat(
    req: DeviceHeartbeatReq,
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    ttl_sec = int(get_policy()["device_heartbeat_ttl_seconds"])
    await get_ttl_store().set_device_online(str(device.id), req.guard_enabled, ttl_sec)

    state_changed = device.guard_enabled != req.guard_enabled
    device.guard_enabled = req.guard_enabled
    if req.device_model:
        device.device_model = req.device_model.strip()
    if req.elder_name:
        device.elder_name = req.elder_name.strip()
    device.last_seen_at = datetime.now(timezone.utc)
    await db.flush()

    audited_packages = list(
        (
            await db.execute(
                select(AppAudit.package_name).where(AppAudit.device_id == device.id)
            )
        )
        .scalars()
        .all()
    )
    blocked_packages = list(
        (
            await db.execute(
                select(AppAudit.package_name).where(
                    AppAudit.device_id == device.id,
                    AppAudit.control_status == "BLOCKED",
                )
            )
        )
        .scalars()
        .all()
    )
    trusted_packages = list(
        (
            await db.execute(
                select(AppAudit.package_name).where(
                    AppAudit.device_id == device.id,
                    AppAudit.control_status == "TRUSTED",
                )
            )
        )
        .scalars()
        .all()
    )

    if state_changed:
        await ws_manager.notify_device_guardians_and_admins(
            db, device.id, {"type": "STATUS_UPDATE", "device": serialize_device(device, online=True)}
        )

    bound_names, primary_name, primary_avatar = await _get_bound_guardian_profiles(db, device.id)
    policy = get_policy()
    return ok_response(
        {
            "online": True,
            "guard_enabled": bool(device.guard_enabled),
            "health_score": int(device.health_score),
            "audited_packages": audited_packages,
            "blocked_packages": blocked_packages,
            "trusted_packages": trusted_packages,
            "bound_guardian_count": len(bound_names),
            "bound_guardians": bound_names,
            "primary_guardian_name": primary_name,
            "primary_guardian_avatar": primary_avatar,
            "overlay_auto_action_seconds": int(policy.get("overlay_auto_action_seconds", 10)),
        }
    )


@router.post("/apps/scan")
async def upload_device_app_scan(
    req: AppScanReq,
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    saved_audits: list[AppAudit] = []
    high_risk_audits: list[AppAudit] = []
    auto_blocked_packages: list[str] = []
    auto_block_critical = bool(get_policy().get("auto_block_critical_apps", True))

    for app_in in req.apps:
        result = await analyze_app_static_pipeline(
            db=db,
            app_name=app_in.app_name,
            package_name=app_in.package_name,
            permissions=app_in.permissions,
            behaviors=app_in.sensitive_behaviors,
            is_sideloaded=app_in.is_sideloaded,
            blacklist_hit=app_in.blacklist_hit,
            signing_cert_sha256=app_in.signing_cert_sha256,
            is_system_app=app_in.is_system_app,
        )
        existing = (
            await db.execute(
                select(AppAudit).where(AppAudit.device_id == device.id, AppAudit.package_name == app_in.package_name)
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
        # Zero-tolerance post-install protection: automatically lock CRITICAL or high-confidence HIGH (>=75) non-system apps
        should_auto_block = (
            audit_obj.risk_level == "CRITICAL"
            or (audit_obj.risk_level == "HIGH" and int(audit_obj.risk_score) >= 75)
        )
        if (
            auto_block_critical
            and not app_in.is_system_app
            and should_auto_block
            and audit_obj.control_status != "TRUSTED"
        ):
            if audit_obj.control_status != "BLOCKED":
                audit_obj.control_status = "BLOCKED"
                auto_blocked_packages.append(audit_obj.package_name)

        await db.flush()
        saved_audits.append(audit_obj)

        if audit_obj.risk_level in ("HIGH", "CRITICAL") and audit_obj.control_status != "TRUSTED":
            high_risk_audits.append(audit_obj)
            await aggregate_threat_intelligence_from_audit(db, audit_obj)

    # Prune uninstalled apps during full scans, but NEVER wipe all audits on an empty [] payload
    # (OEM ROMs like Xiaomi HyperOS blank-pass getInstalledPackages() to [] when app-list permission is denied;
    # per-package reconciliation via DELETE /elder/apps/{pkg} handles uninstalls safely on those ROMs).
    removed_packages: list[str] = []
    if (req.full_scan and len(req.apps) > 0) or len(req.apps) >= 5:
        submitted_pkgs = {a.package_name for a in req.apps}
        existing_pkgs = list(
            (await db.execute(select(AppAudit.package_name).where(AppAudit.device_id == device.id))).scalars().all()
        )
        stale_pkgs = [p for p in existing_pkgs if p not in submitted_pkgs]
        if stale_pkgs:
            removed_packages = stale_pkgs
            await db.execute(
                delete(AppAudit).where(
                    AppAudit.device_id == device.id,
                    AppAudit.package_name.in_(stale_pkgs),
                )
            )
            await db.execute(
                update(SecurityEvent)
                .where(
                    SecurityEvent.device_id == device.id,
                    SecurityEvent.package_name.in_(stale_pkgs),
                    SecurityEvent.handled.is_(False),
                )
                .values(handled=True, handled_at=datetime.now(timezone.utc))
            )
            await db.flush()

    health_score = await recalculate_device_health_score(db, device.id)
    saved_audits.sort(key=lambda a: a.risk_score, reverse=True)
    cost_metrics = compute_cost_metrics(saved_audits)
    all_audited_packages = list(
        (await db.execute(select(AppAudit.package_name).where(AppAudit.device_id == device.id))).scalars().all()
    )
    all_blocked_packages = list(
        (
            await db.execute(
                select(AppAudit.package_name).where(
                    AppAudit.device_id == device.id,
                    AppAudit.control_status == "BLOCKED",
                )
            )
        )
        .scalars()
        .all()
    )

    await ws_manager.notify_device_guardians_and_admins(
        db,
        device.id,
        {
            "type": "SCAN_COMPLETED",
            "device_id": str(device.id),
            "health_score": health_score,
            "high_risk_count": len(high_risk_audits),
            "removed_packages": removed_packages,
            "cost_metrics": cost_metrics,
            "top_risk_app": serialize_audit(high_risk_audits[0]) if high_risk_audits else None,
        },
    )

    return ok_response(
        {
            "health_score": health_score,
            "high_risk_count": len(high_risk_audits),
            "auto_blocked_packages": auto_blocked_packages,
            "blocked_packages": all_blocked_packages,
            "audited_packages": all_audited_packages,
            "removed_packages": removed_packages,
            "cost_metrics": cost_metrics,
            "apps": [serialize_audit(a) for a in saved_audits],
        }
    )


@router.delete("/apps/{package_name}")
async def report_app_uninstalled(
    package_name: str,
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Called immediately on ACTION_PACKAGE_REMOVED so uninstalled apps vanish from Elder/Child/Web UIs live."""
    pkg = package_name.strip()
    existing = (
        await db.execute(
            select(AppAudit).where(AppAudit.device_id == device.id, AppAudit.package_name == pkg)
        )
    ).scalar_one_or_none()
    removed = False
    if existing:
        await db.delete(existing)
        removed = True
    await db.execute(
        update(SecurityEvent)
        .where(
            SecurityEvent.device_id == device.id,
            SecurityEvent.package_name == pkg,
            SecurityEvent.handled.is_(False),
        )
        .values(handled=True, handled_at=datetime.now(timezone.utc))
    )
    await db.flush()
    health_score = await recalculate_device_health_score(db, device.id)

    await ws_manager.notify_device_guardians_and_admins(
        db,
        device.id,
        {
            "type": "SCAN_COMPLETED",
            "device_id": str(device.id),
            "health_score": health_score,
            "removed_packages": [pkg] if removed else [],
        },
    )
    return ok_response({"removed": removed, "package_name": pkg, "health_score": health_score})


@router.post("/telemetry/window")
async def report_window_telemetry(
    req: WindowTelemetryReq,
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Thin-client raw foreground window telemetry -> 100% cloud dynamic brain -> returns actionable `directive`."""
    res = await evaluate_window_telemetry(
        db=db,
        device=device,
        package_name=req.package_name,
        app_name=req.app_name,
        class_name=req.class_name,
        visible_text=req.visible_text,
        client_jump_chain=req.jump_chain,
    )
    return ok_response(res)


@router.get("/commands/pending")
async def get_pending_commands(
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    # Auto-expire stale commands older than 24 hours per state machine spec
    expire_cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    await db.execute(
        update(RemoteCommand)
        .where(
            RemoteCommand.device_id == device.id,
            RemoteCommand.status.in_(["PENDING", "DELIVERED"]),
            RemoteCommand.created_at < expire_cutoff,
        )
        .values(status="EXPIRED")
    )
    rows = list(
        (
            await db.execute(
                select(RemoteCommand)
                .where(RemoteCommand.device_id == device.id, RemoteCommand.status.in_(["PENDING", "DELIVERED"]))
                .order_by(RemoteCommand.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    return ok_response({"items": [serialize_command(c) for c in rows]})


@router.post("/commands/{command_id}/ack")
async def ack_command(
    command_id: int,
    device: ElderDevice = Depends(get_current_device),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    cmd = await db.get(RemoteCommand, command_id)
    if not cmd or cmd.device_id != device.id:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "指令不存在或不属于当前设备")
    cmd.status = "ACKED"
    cmd.acked_at = datetime.now(timezone.utc)
    await db.flush()

    await ws_manager.notify_device_guardians_and_admins(
        db, device.id, {"type": "COMMAND_ACKED", "command_id": cmd.id, "device_id": str(device.id)}
    )
    return ok_response({"command": serialize_command(cmd)})
