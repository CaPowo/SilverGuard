"""Global Admin Threat Intelligence, ML Feature Library & Config Schemas."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ThreatVerdictReq(BaseModel):
    community_verdict: str = Field(..., pattern="^(OBSERVING|CONFIRMED_ROGUE|FALSE_POSITIVE)$")
    note: str = ""


class FeatureSampleCreateReq(BaseModel):
    package_name: str = Field(..., min_length=1, max_length=255)
    app_name: str = Field(..., min_length=1, max_length=128)
    permissions: list[str] = Field(default_factory=list)
    behaviors: list[str] = Field(default_factory=list)
    is_sideloaded: bool = False
    label: int = Field(..., ge=0, le=1)


class TrainMlModelsReq(BaseModel):
    algorithms: list[str] = Field(
        default_factory=lambda: ["logistic_regression", "random_forest", "gbdt", "mlp"]
    )
    auto_activate_best: bool = True


class SystemPolicyUpdateReq(BaseModel):
    threshold_low: int | None = Field(default=None, ge=5, le=80)
    threshold_high: int | None = Field(default=None, ge=15, le=98)
    llm_api_key: str | None = None
    llm_base_url: str | None = None
    llm_model: str | None = None


def serialize_threat(t: Any) -> dict[str, Any]:
    return {
        "id": t.id,
        "package_name": t.package_name,
        "app_name": t.app_name,
        "affected_device_count": int(t.affected_device_count),
        "total_event_count": int(t.total_event_count),
        "avg_risk_score": float(t.avg_risk_score),
        "max_risk_level": t.max_risk_level,
        "common_high_risk_perms": list(t.common_high_risk_perms or []),
        "latest_ai_summary": t.latest_ai_summary,
        "community_verdict": t.community_verdict,
        "first_seen_at": t.first_seen_at.isoformat() if t.first_seen_at else None,
        "last_seen_at": t.last_seen_at.isoformat() if t.last_seen_at else None,
    }


def serialize_model_version(m: Any) -> dict[str, Any]:
    return {
        "id": m.id,
        "algorithm": m.algorithm,
        "version": m.version,
        "feature_schema_version": m.feature_schema_version,
        "training_sample_count": int(m.training_sample_count),
        "metrics": dict(m.metrics or {}),
        "feature_importances": dict(m.feature_importances or {}),
        "is_active": bool(m.is_active),
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


def serialize_sample(s: Any) -> dict[str, Any]:
    return {
        "id": s.id,
        "package_name": s.package_name,
        "app_name": s.app_name,
        "feature_schema_version": s.feature_schema_version,
        "is_sideloaded": bool(s.is_sideloaded),
        "label": int(s.label),
        "label_source": s.label_source,
        "sample_weight": float(s.sample_weight),
        "is_verified": bool(s.is_verified),
        "feature_vector": dict(s.feature_vector or {}),
        "updated_at": s.updated_at.isoformat() if s.updated_at else None,
    }
