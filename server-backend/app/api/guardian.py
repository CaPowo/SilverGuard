"""Guardian (Child User) Namespace (/api/v1/guardian/*) — Strict Row-Level RBAC Isolation."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import and_, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.responses import ApiError, ok_response, paginate_dict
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
from app.schemas.binding import BindDeviceReq, RemoteCommandDispatchReq, UpdateBindingReq
from app.schemas.device import (
    serialize_audit,
    serialize_command,
    serialize_device,
    serialize_event,
)
from app.services.intelligence import compute_cost_metrics, recalculate_device_health_score
from app.services.policy_store import get_policy
from app.services.ws_manager import ws_manager

router = APIRouter(prefix="/api/v1/guardian", tags=["Guardian API (Multi-User Isolated)"])


@router.post("/bindings")
async def bind_elder_device(
    req: BindDeviceReq,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    policy = get_policy()
    ttl_store = get_ttl_store()

    allowed, retry_after = await ttl_store.check_and_record_bind_attempt(
        str(current_user.id), int(policy["bind_max_attempts_per_min"])
    )
    if not allowed:
        raise ApiError(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "BIND_RATE_LIMITED",
            f"绑定尝试过于频繁，请 {retry_after} 秒后再试",
            data={"retry_after_seconds": retry_after},
        )

    code_data = await ttl_store.consume_bind_code(req.bind_code)
    if not code_data:
        raise ApiError(
            400,
            "BIND_CODE_EXPIRED_OR_INVALID",
            "绑定码无效、已被使用或已过期，请在长辈端重新生成",
        )

    device = await db.get(ElderDevice, uuid.UUID(code_data["device_id"]))
    if not device:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "绑定码对应的长辈设备不存在")

    existing = (
        await db.execute(
            select(DeviceBinding).where(
                DeviceBinding.user_id == current_user.id,
                DeviceBinding.device_id == device.id,
            )
        )
    ).scalar_one_or_none()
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

    bound_rows = (
        await db.execute(
            select(User.display_name, User.username, User.avatar_data)
            .join(DeviceBinding, DeviceBinding.user_id == User.id)
            .where(DeviceBinding.device_id == device.id, DeviceBinding.status == "ACTIVE")
            .order_by(DeviceBinding.bound_at.asc())
        )
    ).all()
    bound_names = [((dn or un or "家人").strip()) for dn, un, _ in bound_rows]
    primary_name = bound_names[0] if bound_names else ""
    primary_avatar = next((av for _, _, av in bound_rows if (av or "").strip()), "")
    await ws_manager.send_to_device(
        str(device.id),
        {
            "type": "BINDING_UPDATED",
            "bound_guardian_count": len(bound_names),
            "bound_guardians": bound_names,
            "primary_guardian_name": primary_name,
            "primary_guardian_avatar": primary_avatar,
        },
    )

    return ok_response(
        {
            "binding": {
                "id": binding.id,
                "device_id": str(device.id),
                "relation_label": binding.relation_label,
                "bind_role": binding.bind_role,
                "elder_name": device.elder_name,
                "device_model": device.device_model,
            }
        }
    )


@router.get("/devices")
async def list_my_bound_devices(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    stmt = (
        select(DeviceBinding, ElderDevice)
        .join(ElderDevice, DeviceBinding.device_id == ElderDevice.id)
        .where(and_(DeviceBinding.user_id == current_user.id, DeviceBinding.status == "ACTIVE"))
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
        today_ev_cnt = int(
            (
                await db.execute(
                    select(func.count(SecurityEvent.id)).where(
                        SecurityEvent.device_id == device.id, SecurityEvent.created_at >= cutoff
                    )
                )
            ).scalar()
            or 0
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
    return ok_response({"items": items})


@router.patch("/bindings/{device_id}")
async def update_binding_label(
    device_id: uuid.UUID,
    req: UpdateBindingReq,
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
        raise ApiError(404, "RESOURCE_NOT_FOUND", "未找到该设备的有效绑定记录")
    binding.relation_label = req.relation_label.strip()
    await db.flush()
    return ok_response(
        {"binding_id": binding.id, "device_id": str(device_id), "relation_label": binding.relation_label}
    )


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
        raise ApiError(404, "RESOURCE_NOT_FOUND", "未找到该设备的有效绑定记录")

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

    bound_rows = (
        await db.execute(
            select(User.display_name, User.username, User.avatar_data)
            .join(DeviceBinding, DeviceBinding.user_id == User.id)
            .where(DeviceBinding.device_id == device_id, DeviceBinding.status == "ACTIVE")
            .order_by(DeviceBinding.bound_at.asc())
        )
    ).all()
    bound_names = [((dn or un or "家人").strip()) for dn, un, _ in bound_rows]
    primary_name = bound_names[0] if bound_names else ""
    primary_avatar = next((av for _, _, av in bound_rows if (av or "").strip()), "")
    await ws_manager.send_to_device(
        str(device_id),
        {
            "type": "BINDING_UPDATED",
            "bound_guardian_count": len(bound_names),
            "bound_guardians": bound_names,
            "primary_guardian_name": primary_name,
            "primary_guardian_avatar": primary_avatar,
        },
    )
    return ok_response({"unbound": True}, message="已解除绑定")


@router.get("/devices/{device_id}/overview")
async def get_device_overview(
    device_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    device = await verify_device_access(current_user, device_id, db, allow_admin=True)
    online = bool(await get_ttl_store().get_device_online(str(device.id)))

    audits = list(
        (await db.execute(select(AppAudit).where(AppAudit.device_id == device.id).order_by(AppAudit.risk_score.desc())))
        .scalars()
        .all()
    )
    events = list(
        (
            await db.execute(
                select(SecurityEvent)
                .where(SecurityEvent.device_id == device.id)
                .order_by(SecurityEvent.created_at.desc())
                .limit(50)
            )
        )
        .scalars()
        .all()
    )

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    high_risk_apps = [a for a in audits if a.risk_level in ("HIGH", "CRITICAL") and a.control_status != "TRUSTED"]
    blocked_pkgs = [a.package_name for a in audits if a.control_status == "BLOCKED"]
    today_events = [
        e for e in events if (e.created_at.replace(tzinfo=timezone.utc) if e.created_at.tzinfo is None else e.created_at) >= cutoff
    ]
    cost = compute_cost_metrics(audits)

    return ok_response(
        {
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
    )


@router.get("/devices/{device_id}/binding-logs")
async def list_device_binding_logs(
    device_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    await verify_device_access(current_user, device_id, db, allow_admin=True)
    total = int(
        (await db.execute(select(func.count(DeviceBindingLog.id)).where(DeviceBindingLog.device_id == device_id))).scalar()
        or 0
    )
    rows = list(
        (
            await db.execute(
                select(DeviceBindingLog)
                .where(DeviceBindingLog.device_id == device_id)
                .order_by(DeviceBindingLog.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    items = [
        {
            "id": r.id,
            "action": r.action,
            "actor_user_id": str(r.actor_user_id) if r.actor_user_id else None,
            "code_masked": r.code_masked,
            "detail": r.detail,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    return ok_response(paginate_dict(items, page, page_size, total))


@router.post("/devices/{device_id}/commands")
async def dispatch_remote_command(
    device_id: uuid.UUID,
    req: RemoteCommandDispatchReq,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    device = await verify_device_access(current_user, device_id, db, allow_admin=True)

    if req.command_type in ("BLOCK_APP", "TRUST_APP") and req.target_package:
        new_status = "BLOCKED" if req.command_type == "BLOCK_APP" else "TRUSTED"
        audit = (
            await db.execute(
                select(AppAudit).where(AppAudit.device_id == device.id, AppAudit.package_name == req.target_package)
            )
        ).scalar_one_or_none()
        if audit:
            audit.control_status = new_status
            await db.flush()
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
        if new_status == "TRUSTED":
            past_evs = (
                await db.execute(
                    select(SecurityEvent).where(
                        SecurityEvent.device_id == device.id,
                        SecurityEvent.package_name == req.target_package,
                        SecurityEvent.handled.is_(False),
                    )
                )
            ).scalars().all()
            for ev in past_evs:
                ev.handled = True
                ev.handled_by = current_user.id
                ev.handled_at = datetime.now(timezone.utc)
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
        {"type": "REMOTE_COMMAND", "command": cmd_dict, "health_score": int(device.health_score)},
    )
    if delivered > 0:
        cmd.status = "DELIVERED"
        await db.flush()
        cmd_dict["status"] = "DELIVERED"

    return ok_response({"command": cmd_dict, "delivered_live": delivered > 0})


@router.post("/events/{event_id}/handle")
async def mark_event_handled(
    event_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    event = await db.get(SecurityEvent, event_id)
    if not event:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "安全事件不存在")
    await verify_device_access(current_user, event.device_id, db, allow_admin=True)
    event.handled = True
    event.handled_by = current_user.id
    event.handled_at = datetime.now(timezone.utc)
    await db.flush()
    return ok_response({"event": serialize_event(event)})


@router.delete("/devices/{device_id}/apps/{package_name}")
async def remove_device_app_audit(
    device_id: uuid.UUID,
    package_name: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Allow bound guardian (or admin) to clear an already-uninstalled app record manually."""
    device = await verify_device_access(current_user, device_id, db, allow_admin=True)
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
        .values(handled=True, handled_by=current_user.id, handled_at=datetime.now(timezone.utc))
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
    await ws_manager.send_to_device(
        str(device.id),
        {
            "type": "APP_REMOVED",
            "package_name": pkg,
            "health_score": health_score,
        },
    )
    return ok_response({"removed": removed, "package_name": pkg, "health_score": health_score})
