"""Authenticated Role-Aware WebSocket Hub (/ws/v1/*) with Real-Time Thin-Client Telemetry."""
from __future__ import annotations

import hmac
import json
import time
import uuid

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select, update

from app.core.db import get_session_factory
from app.core.security import decode_access_token, sha256_hex
from app.models.entities import ElderDevice, RemoteCommand, User
from app.schemas.device import serialize_command
from app.services.dynamic_brain import evaluate_window_telemetry
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["WebSocket Hub v1"])


@router.websocket("/ws/v1/device/{device_id}")
async def device_ws_endpoint(
    websocket: WebSocket,
    device_id: str,
    device_token: str = Query(...),
) -> None:
    try:
        dev_uuid = uuid.UUID(device_id)
    except Exception:
        await websocket.close(code=1008)
        return

    factory = get_session_factory()
    async with factory() as db:
        device = await db.get(ElderDevice, dev_uuid)
        if not device or not hmac.compare_digest(device.device_token_hash, sha256_hex(device_token.strip())):
            await websocket.close(code=1008)
            return

        pending = list(
            (
                await db.execute(
                    select(RemoteCommand)
                    .where(RemoteCommand.device_id == dev_uuid, RemoteCommand.status.in_(["PENDING", "DELIVERED"]))
                    .order_by(RemoteCommand.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        pending_payloads = [serialize_command(c) for c in pending]

    await ws_manager.connect_device(device_id, websocket)
    try:
        delivered_ids: list[int] = []
        for cmd in pending_payloads:
            await websocket.send_text(json.dumps({"type": "REMOTE_COMMAND", "command": cmd}, ensure_ascii=False))
            if cmd.get("status") == "PENDING" and cmd.get("id") is not None:
                delivered_ids.append(int(cmd["id"]))

        if delivered_ids:
            async with factory() as db:
                await db.execute(
                    update(RemoteCommand)
                    .where(RemoteCommand.id.in_(delivered_ids), RemoteCommand.status == "PENDING")
                    .values(status="DELIVERED")
                )
                await db.commit()

        while True:
            raw = await websocket.receive_text()
            if raw == "ping":
                await websocket.send_text(json.dumps({"type": "PONG", "ts": time.time()}))
                continue

            # Thin-client real-time window telemetry over WebSocket -> instant cloud directive!
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            if isinstance(msg, dict) and msg.get("type") == "TELEMETRY_WINDOW":
                async with factory() as db:
                    dev_obj = await db.get(ElderDevice, dev_uuid)
                    if dev_obj:
                        result = await evaluate_window_telemetry(
                            db=db,
                            device=dev_obj,
                            package_name=str(msg.get("package_name", "")),
                            app_name=str(msg.get("app_name", "")),
                            class_name=str(msg.get("class_name", "")),
                            visible_text=str(msg.get("visible_text", "")),
                            client_jump_chain=str(msg.get("jump_chain", "")),
                        )
                        await db.commit()
                        await websocket.send_text(
                            json.dumps(
                                {
                                    "type": "DIRECTIVE",
                                    "throttled": result["throttled"],
                                    "detected_event_type": result["detected_event_type"],
                                    "directive": result["directive"],
                                },
                                ensure_ascii=False,
                            )
                        )
    except (WebSocketDisconnect, Exception):
        ws_manager.disconnect_device(device_id, websocket)


@router.websocket("/ws/v1/user")
async def user_ws_endpoint(
    websocket: WebSocket,
    token: str = Query(...),
) -> None:
    try:
        payload = decode_access_token(token)
        user_id = uuid.UUID(payload["sub"])
    except Exception:
        await websocket.close(code=1008)
        return

    factory = get_session_factory()
    async with factory() as db:
        user = await db.get(User, user_id)
        if not user or not user.is_active:
            await websocket.close(code=1008)
            return
        role = user.role

    uid_str = str(user_id)
    await ws_manager.connect_user(uid_str, role, websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            if raw == "ping":
                await websocket.send_text(json.dumps({"type": "PONG", "ts": time.time()}))
    except (WebSocketDisconnect, Exception):
        ws_manager.disconnect_user(uid_str, websocket)
