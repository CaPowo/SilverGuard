"""Global Admin Threat Intelligence, Multi-Provider LLM Pool, Dynamic Config & ML Schemas (v1)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CommunityCreateReq(BaseModel):
    code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=128)
    city: str = Field(default="", max_length=64)
    district: str = Field(default="", max_length=64)


class ThreatVerdictReq(BaseModel):
    community_verdict: str = Field(..., pattern="^(OBSERVING|CONFIRMED_ROGUE|FALSE_POSITIVE)$")
    note: str = ""


class LlmProviderCreateReq(BaseModel):
    name: str = Field(..., min_length=2, max_length=64)
    provider_type: str = Field(default="openai_compatible", pattern="^(openai_compatible|ollama)$")
    base_url: str = Field(..., min_length=8, max_length=255)
    model_name: str = Field(..., min_length=1, max_length=128)
    api_key: str = Field(default="", max_length=512)
    priority: int = Field(default=10, ge=1, le=100)
    timeout_seconds: int = Field(default=18, ge=3, le=120)
    daily_token_limit: int | None = Field(default=None, ge=1000)
    is_enabled: bool = True


class LlmProviderUpdateReq(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=64)
    provider_type: str | None = Field(default=None, pattern="^(openai_compatible|ollama)$")
    base_url: str | None = Field(default=None, min_length=8, max_length=255)
    model_name: str | None = Field(default=None, min_length=1, max_length=128)
    api_key: str | None = Field(default=None, max_length=512)
    priority: int | None = Field(default=None, ge=1, le=100)
    timeout_seconds: int | None = Field(default=None, ge=3, le=120)
    daily_token_limit: int | None = Field(default=None, ge=1000)
    is_enabled: bool | None = None


class LlmFetchModelsReq(BaseModel):
    base_url: str = Field(..., min_length=8, max_length=255)
    api_key: str = Field(default="", max_length=512)
    provider_type: str = Field(default="openai_compatible", pattern="^(openai_compatible|ollama)$")
    provider_id: int | None = None
    timeout_seconds: int = Field(default=15, ge=3, le=60)


class LlmPromptTestReq(BaseModel):
    scene: str = Field(default="static", pattern="^(static|dynamic)$")
    system_prompt: str = Field(..., min_length=10, max_length=4000)
    sample_input: dict[str, Any] = Field(default_factory=dict)
    provider_id: int | None = None
    temperature: float | None = Field(default=None, ge=0.0, le=1.5)
    force_json_object: bool | None = None


class DynamicConfigUpdateReq(BaseModel):
    ml_threshold_low: int | None = Field(default=None, ge=5, le=80)
    ml_threshold_high: int | None = Field(default=None, ge=15, le=98)
    auto_feedback_high_score: int | None = Field(default=None, ge=60, le=99)
    auto_feedback_low_score: int | None = Field(default=None, ge=1, le=40)
    bind_code_ttl_seconds: int | None = Field(default=None, ge=60, le=3600)
    device_heartbeat_ttl_seconds: int | None = Field(default=None, ge=15, le=300)
    event_rate_limit_seconds: int | None = Field(default=None, ge=1, le=60)
    login_max_attempts: int | None = Field(default=None, ge=3, le=20)
    login_lock_seconds: int | None = Field(default=None, ge=30, le=3600)
    bind_max_attempts_per_min: int | None = Field(default=None, ge=2, le=30)
    llm_enable_stage2: bool | None = None
    llm_fallback_on_all_failed: bool | None = None
    block_sideload_install: bool | None = None
    auto_block_critical_apps: bool | None = None
    overlay_auto_action_seconds: int | None = Field(default=None, ge=3, le=30)
    llm_temperature: float | None = Field(default=None, ge=0.0, le=1.5)
    llm_force_json_object: bool | None = None
    llm_static_system_prompt: str | None = Field(default=None, min_length=10, max_length=4000)
    llm_dynamic_system_prompt: str | None = Field(default=None, min_length=10, max_length=4000)
    popup_keywords: list[str] | None = None
    sensitive_settings_keywords: list[str] | None = None


class FeatureSampleCreateReq(BaseModel):
    package_name: str = Field(..., min_length=1, max_length=255)
    app_name: str = Field(..., min_length=1, max_length=128)
    permissions: list[str] = Field(default_factory=list)
    behaviors: list[str] = Field(default_factory=list)
    is_sideloaded: bool = False
    label: int = Field(..., ge=0, le=1)


class FeatureSampleBulkReq(BaseModel):
    samples: list[FeatureSampleCreateReq] = Field(..., min_length=1, max_length=500)


class TrainMlModelsReq(BaseModel):
    algorithms: list[str] = Field(
        default_factory=lambda: ["logistic_regression", "random_forest", "gbdt", "mlp"]
    )
    auto_activate_best: bool = True


class PredictPreviewReq(BaseModel):
    package_name: str = Field(..., min_length=1, max_length=255)
    app_name: str = Field(..., min_length=1, max_length=128)
    permissions: list[str] = Field(default_factory=list)
    behaviors: list[str] = Field(default_factory=list)
    is_sideloaded: bool = False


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
