"""
Role-Aware Authenticated WebSocket Connection Hub.
Strictly enforces multi-user isolation:
  - Device connections receive ONLY commands targeting their own device_id.
  - Normal USER connections receive ONLY events/status for devices bound in `device_bindings`.
  - ADMIN connections subscribe to global sanitized threat intelligence updates.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from fastapi import WebSocket
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import DeviceBinding


class GuardianWSManager:
    def __init__(self) -> None:
        self.device_sockets: dict[str, set[WebSocket]] = {}
        self.user_sockets: dict[str, set[WebSocket]] = {}
        self.admin_sockets: set[WebSocket] = set()

    async def connect_device(self, device_id: str, ws: WebSocket) -> None:
        await ws.accept()
        self.device_sockets.setdefault(device_id, set()).add(ws)

    def disconnect_device(self, device_id: str, ws: WebSocket) -> None:
        conns = self.device_sockets.get(device_id)
        if conns:
            conns.discard(ws)
            if not conns:
                self.device_sockets.pop(device_id, None)

    async def connect_user(self, user_id: str, role: str, ws: WebSocket) -> None:
        await ws.accept()
        self.user_sockets.setdefault(user_id, set()).add(ws)
        if role == "ADMIN":
            self.admin_sockets.add(ws)

    def disconnect_user(self, user_id: str, ws: WebSocket) -> None:
        conns = self.user_sockets.get(user_id)
        if conns:
            conns.discard(ws)
            if not conns:
                self.user_sockets.pop(user_id, None)
        self.admin_sockets.discard(ws)

    async def _send_set(self, sockets: set[WebSocket], payload: dict[str, Any]) -> int:
        raw = json.dumps(payload, ensure_ascii=False, default=str)
        sent = 0
        dead: list[WebSocket] = []
        for ws in list(sockets):
            try:
                await ws.send_text(raw)
                sent += 1
            except Exception:
                dead.append(ws)
        for ws in dead:
            sockets.discard(ws)
        return sent

    async def send_to_device(self, device_id: str, payload: dict[str, Any]) -> int:
        conns = self.device_sockets.get(device_id)
        if not conns:
            return 0
        return await self._send_set(conns, payload)

    async def notify_device_guardians_and_admins(
        self,
        db: AsyncSession,
        device_id: uuid.UUID,
        payload: dict[str, Any],
        admin_payload: dict[str, Any] | None = None,
    ) -> dict[str, int]:
        """Broadcasts event ONLY to users actively bound to `device_id`, plus global ADMIN sockets."""
        res = await db.execute(
            select(DeviceBinding.user_id).where(
                and_(DeviceBinding.device_id == device_id, DeviceBinding.status == "ACTIVE")
            )
        )
        bound_user_ids = [str(uid) for uid in res.scalars().all()]

        user_sent = 0
        for uid in bound_user_ids:
            conns = self.user_sockets.get(uid)
            if conns:
                user_sent += await self._send_set(conns, payload)

        admin_sent = 0
        if self.admin_sockets:
            admin_sent = await self._send_set(self.admin_sockets, admin_payload or payload)

        return {"guardian_notified": user_sent, "admin_notified": admin_sent}


ws_manager = GuardianWSManager()
