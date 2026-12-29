"""Elder Device Registration, Bind Code, Static Scan, Dynamic Events & Commands Schemas."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DeviceRegisterReq(BaseModel):
    device_uid: str = Field(..., min_length=4, max_length=128)
    elder_name: str = Field(default="家中长辈", max_length=64)
    device_model: str = Field(default="Android 手机", max_length=128)
    os_version: str = Field(default="", max_length=64)
    community_id: int | None = None


class BindCodeReq(BaseModel):
    force_refresh: bool = False


class DeviceHeartbeatReq(BaseModel):
    guard_enabled: bool = False
    device_model: str | None = None
    elder_name: str | None = None


class ScannedAppIn(BaseModel):
    package_name: str = Field(..., min_length=1, max_length=255)
    app_name: str = Field(..., min_length=1, max_length=128)
    version_name: str = ""
    installer_source: str = ""
    is_sideloaded: bool = False
    permissions: list[str] = Field(default_factory=list)
    sensitive_behaviors: list[str] = Field(default_factory=list)
    blacklist_hit: bool = False


class AppScanReq(BaseModel):
    apps: list[ScannedAppIn] = Field(..., min_length=1)


class DynamicEventReportReq(BaseModel):
    package_name: str = Field(..., min_length=1, max_length=255)
    app_name: str = Field(..., min_length=1, max_length=128)
    event_type: str = Field(..., pattern="^(AD_POPUP|ILLEGAL_JUMP|SETTINGS_HIJACK|BLOCKED_LAUNCH)$")
    captured_text: str = ""
    jump_chain: str = ""


class DeviceOut(BaseModel):
    id: uuid.UUID
    elder_name: str
    device_model: str
    os_version: str
    community_id: int | None = None
    guard_enabled: bool
    health_score: int
    last_seen_at: datetime
    online: bool = False


class AppAuditOut(BaseModel):
    id: int
    device_id: uuid.UUID
    package_name: str
    app_name: str
    version_name: str
    installer_source: str
    is_sideloaded: bool
    permissions: list[str]
    high_risk_perms: list[str]
    sensitive_behaviors: list[str]
    blacklist_hit: bool
    ml_score: int
    ml_algorithm: str
    ml_model_version: str
    feature_explanations: list[str]
    llm_triggered: bool
    cache_hit: bool
    risk_score: int
    risk_level: str
    analysis_engine: str
    summary: str
    mismatch_reason: str
    elder_speech: str
    child_advice: str
    control_status: str
    updated_at: datetime


class SecurityEventOut(BaseModel):
    id: int
    device_id: uuid.UUID
    package_name: str
    app_name: str
    event_type: str
    risk_level: str
    title: str
    captured_text: str
    jump_chain: str
    ai_analysis: str
    elder_speech: str
    analysis_engine: str
    handled: bool
    handled_at: datetime | None = None
    created_at: datetime


class RemoteCommandOut(BaseModel):
    id: int
    device_id: uuid.UUID
    sender_user_id: uuid.UUID | None = None
    command_type: str
    target_package: str
    target_app_name: str
    message: str
    status: str
    created_at: datetime
    acked_at: datetime | None = None


def serialize_device(dev: Any, online: bool = False) -> dict[str, Any]:
    return {
        "id": str(dev.id),
        "elder_name": dev.elder_name,
        "device_model": dev.device_model,
        "os_version": dev.os_version,
        "community_id": dev.community_id,
        "guard_enabled": bool(dev.guard_enabled),
        "health_score": int(dev.health_score),
        "last_seen_at": dev.last_seen_at.isoformat() if dev.last_seen_at else None,
        "online": online,
    }


def serialize_audit(a: Any) -> dict[str, Any]:
    return {
        "id": a.id,
        "device_id": str(a.device_id),
        "package_name": a.package_name,
        "app_name": a.app_name,
        "version_name": a.version_name,
        "installer_source": a.installer_source,
        "is_sideloaded": bool(a.is_sideloaded),
        "permissions": list(a.permissions or []),
        "high_risk_perms": list(a.high_risk_perms or []),
        "sensitive_behaviors": list(a.sensitive_behaviors or []),
        "blacklist_hit": bool(a.blacklist_hit),
        "ml_score": int(a.ml_score),
        "ml_algorithm": a.ml_algorithm,
        "ml_model_version": a.ml_model_version,
        "feature_explanations": list(a.feature_explanations or []),
        "llm_triggered": bool(a.llm_triggered),
        "cache_hit": bool(a.cache_hit),
        "risk_score": int(a.risk_score),
        "risk_level": a.risk_level,
        "analysis_engine": a.analysis_engine,
        "summary": a.summary,
        "mismatch_reason": a.mismatch_reason,
        "elder_speech": a.elder_speech,
        "child_advice": a.child_advice,
        "control_status": a.control_status,
        "updated_at": a.updated_at.isoformat() if a.updated_at else None,
    }


def serialize_event(e: Any) -> dict[str, Any]:
    return {
        "id": e.id,
        "device_id": str(e.device_id),
        "package_name": e.package_name,
        "app_name": e.app_name,
        "event_type": e.event_type,
        "risk_level": e.risk_level,
        "title": e.title,
        "captured_text": e.captured_text,
        "jump_chain": e.jump_chain,
        "ai_analysis": e.ai_analysis,
        "elder_speech": e.elder_speech,
        "analysis_engine": e.analysis_engine,
        "handled": bool(e.handled),
        "handled_at": e.handled_at.isoformat() if e.handled_at else None,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


def serialize_command(c: Any) -> dict[str, Any]:
    return {
        "id": c.id,
        "device_id": str(c.device_id),
        "sender_user_id": str(c.sender_user_id) if c.sender_user_id else None,
        "command_type": c.command_type,
        "target_package": c.target_package,
        "target_app_name": c.target_app_name,
        "message": c.message,
        "status": c.status,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "acked_at": c.acked_at.isoformat() if c.acked_at else None,
    }
