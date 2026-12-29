"""Child / Guardian User Endpoints (Strict Multi-User Row-Level Isolation via `device_bindings`)."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.security import get_current_user, verify_device_access
from app.core.ttl_store import get_ttl_store
from app.ml.registry import model_registry
from app.models.entities import (
    AppAudit,
    DeviceBinding,
    DeviceBindingLog,
    ElderDevice,
    RemoteCommand,
    SecurityEvent,
    User,
)
from app.schemas.binding import BindDeviceReq, RemoteCommandDispatchReq
from app.schemas.device import (
    serialize_audit,
    serialize_command,
    serialize_device,
    serialize_event,
)
from app.services.intelligence import compute_cost_metrics, recalculate_device_health_score
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api", tags=["Guardian Bindings & Device Control"])


@router.post("/bindings/bind")
async def bind_elder_device(
    req: BindDeviceReq,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Atomically consumes a 10-min TTL 6-digit bind code from Redis/TTLStore and persists binding in PostgreSQL."""
    ttl_store = get_ttl_store()
    code_data = await ttl_store.consume_bind_code(req.bind_code)
    if not code_data:
        raise HTTPException(status_code=400, detail="绑定码无效、已被使用或已过期（10分钟有效），请在长辈端重新生成")

    device_id = uuid.UUID(code_data["device_id"])
    device = await db.get(ElderDevice, device_id)
    if not device:
        raise HTTPException(status_code=404, detail="绑定码对应的长辈设备不存在")

    existing = (
        await db.execute(
            select(DeviceBinding).where(
                DeviceBinding.user_id == current_user.id,
                DeviceBinding.device_id == device.id,
            )
        )
    ).scalar_one_or_none()

    # Check if this device already has an OWNER
    owner_exists = (
        await db.execute(
            select(DeviceBinding).where(
                DeviceBinding.device_id == device.id,
                DeviceBinding.status == "ACTIVE",
                DeviceBinding.bind_role == "OWNER",
            )
        )
    ).scalar_one_or_none()

    if existing:
        existing.status = "ACTIVE"
        existing.relation_label = req.relation_label.strip()
        existing.bound_at = datetime.now(timezone.utc)
        binding = existing
    else:
        binding = DeviceBinding(
            user_id=current_user.id,
            device_id=device.id,
            relation_label=req.relation_label.strip(),
            bind_role="MEMBER" if owner_exists else "OWNER",
            status="ACTIVE",
        )
        db.add(binding)

    db.add(
        DeviceBindingLog(
            device_id=device.id,
            actor_user_id=current_user.id,
            action="BOUND",
            code_masked=f"{req.bind_code[:2]}**{req.bind_code[-2:]}",
            detail=f"用户 {current_user.username} 绑定长辈设备（备注：{req.relation_label.strip()}）",
        )
    )
    await db.flush()

    return {
        "ok": True,
        "binding": {
            "id": binding.id,
            "device_id": str(device.id),
            "relation_label": binding.relation_label,
            "bind_role": binding.bind_role,
            "elder_name": device.elder_name,
            "device_model": device.device_model,
        },
    }


@router.get("/bindings/devices")
async def list_my_bound_devices(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Strictly returns ONLY elder devices actively bound to the logged-in user."""
    stmt = (
        select(DeviceBinding, ElderDevice)
        .join(ElderDevice, DeviceBinding.device_id == ElderDevice.id)
        .where(
            and_(
                DeviceBinding.user_id == current_user.id,
                DeviceBinding.status == "ACTIVE",
            )
        )
        .order_by(DeviceBinding.bound_at.desc())
    )
    rows = (await db.execute(stmt)).all()
    ttl_store = get_ttl_store()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

    items = []
    for binding, device in rows:
        online = bool(await ttl_store.get_device_online(str(device.id)))
        audits = list((await db.execute(select(AppAudit).where(AppAudit.device_id == device.id))).scalars().all())
        high_risk_cnt = sum(
            1 for a in audits if a.risk_level in ("HIGH", "CRITICAL") and a.control_status != "TRUSTED"
        )
        today_ev_cnt = len(
            list(
                (
                    await db.execute(
                        select(SecurityEvent.id).where(
                            SecurityEvent.device_id == device.id,
                            SecurityEvent.created_at >= cutoff,
                        )
                    )
                ).scalars().all()
            )
        )
        items.append(
            {
                "binding_id": binding.id,
                "device_id": str(device.id),
                "relation_label": binding.relation_label,
                "bind_role": binding.bind_role,
                "elder_name": device.elder_name,
                "device_model": device.device_model,
                "elder_online": online,
                "guard_enabled": bool(device.guard_enabled),
                "health_score": int(device.health_score),
                "high_risk_count": high_risk_cnt,
                "today_event_count": today_ev_cnt,
                "last_seen_at": device.last_seen_at.isoformat() if device.last_seen_at else None,
            }
        )

    return {"ok": True, "devices": items}


@router.delete("/bindings/{device_id}")
async def unbind_elder_device(
    device_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    binding = (
        await db.execute(
            select(DeviceBinding).where(
                DeviceBinding.user_id == current_user.id,
                DeviceBinding.device_id == device_id,
                DeviceBinding.status == "ACTIVE",
            )
        )
    ).scalar_one_or_none()
    if not binding:
        raise HTTPException(status_code=404, detail="未找到该设备的有效绑定记录")

    binding.status = "UNBOUND"
    db.add(
        DeviceBindingLog(
            device_id=device_id,
            actor_user_id=current_user.id,
            action="UNBOUND",
            code_masked="",
            detail=f"用户 {current_user.username} 解除设备绑定",
        )
    )
    await db.flush()
    return {"ok": True, "message": "已解除绑定"}


@router.get("/devices/{device_id}/overview")
async def get_device_overview(
    device_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Row-level RBAC enforced: returns 403 if normal user is not bound to `device_id`."""
    device = await verify_device_access(current_user, device_id, db, allow_admin=True)
    ttl_store = get_ttl_store()
    online = bool(await ttl_store.get_device_online(str(device.id)))

    audits = list(
        (
            await db.execute(
                select(AppAudit).where(AppAudit.device_id == device.id).order_by(AppAudit.risk_score.desc())
            )
        ).scalars().all()
    )
    events = list(
        (
            await db.execute(
                select(SecurityEvent)
                .where(SecurityEvent.device_id == device.id)
                .order_by(SecurityEvent.created_at.desc())
                .limit(50)
            )
        ).scalars().all()
    )

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    high_risk_apps = [a for a in audits if a.risk_level in ("HIGH", "CRITICAL") and a.control_status != "TRUSTED"]
    blocked_pkgs = [a.package_name for a in audits if a.control_status == "BLOCKED"]
    today_events = [e for e in events if (e.created_at.replace(tzinfo=timezone.utc) if e.created_at.tzinfo is None else e.created_at) >= cutoff]
    cost = compute_cost_metrics(audits)

    return {
        "ok": True,
        "device": serialize_device(device, online=online),
        "stats": {
            "total_apps": len(audits),
            "high_risk_count": len(high_risk_apps),
            "blocked_count": len(blocked_pkgs),
            "today_event_count": len(today_events),
            **cost,
        },
        "blocked_packages": blocked_pkgs,
        "apps": [serialize_audit(a) for a in audits],
        "events": [serialize_event(e) for e in events],
    }


@router.post("/devices/{device_id}/commands")
async def dispatch_remote_command(
    device_id: uuid.UUID,
    req: RemoteCommandDispatchReq,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Row-level RBAC enforced: dispatches VOICE_WARN / BLOCK_APP / TRUST_APP / TRIGGER_SCAN to elder device."""
    device = await verify_device_access(current_user, device_id, db, allow_admin=True)

    # Update control_status & feed Data Flywheel on BLOCK_APP / TRUST_APP
    if req.command_type in ("BLOCK_APP", "TRUST_APP") and req.target_package:
        new_status = "BLOCKED" if req.command_type == "BLOCK_APP" else "TRUSTED"
        audit = (
            await db.execute(
                select(AppAudit).where(
                    AppAudit.device_id == device.id,
                    AppAudit.package_name == req.target_package,
                )
            )
        ).scalar_one_or_none()
        if audit:
            audit.control_status = new_status
            await db.flush()
            # Data Flywheel: user feedback sample
            await model_registry.upsert_feature_sample(
                db=db,
                package_name=audit.package_name,
                app_name=audit.app_name,
                permissions=list(audit.permissions or []),
                behaviors=list(audit.sensitive_behaviors or []),
                is_sideloaded=bool(audit.is_sideloaded),
                label=1 if new_status == "BLOCKED" else 0,
                label_source="USER_FEEDBACK",
                sample_weight=0.70,
                is_verified=False,
            )
        await recalculate_device_health_score(db, device.id)

    cmd = RemoteCommand(
        device_id=device.id,
        sender_user_id=current_user.id,
        command_type=req.command_type,
        target_package=req.target_package,
        target_app_name=req.target_app_name,
        message=req.message,
        status="PENDING",
    )
    db.add(cmd)
    await db.flush()

    cmd_dict = serialize_command(cmd)
    delivered = await ws_manager.send_to_device(
        str(device.id),
        {"type": "REMOTE_COMMAND", "command": cmd_dict},
    )
    if delivered > 0:
        cmd.status = "DELIVERED"
        await db.flush()
        cmd_dict["status"] = "DELIVERED"

    return {"ok": True, "command": cmd_dict, "delivered_live": delivered > 0}


@router.post("/events/{event_id}/handle")
async def mark_event_handled(
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    event = await db.get(SecurityEvent, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="安全事件不存在")

    await verify_device_access(current_user, event.device_id, db, allow_admin=True)
    event.handled = True
    event.handled_by = current_user.id
    event.handled_at = datetime.now(timezone.utc)
    await db.flush()
    return {"ok": True, "event": serialize_event(event)}
