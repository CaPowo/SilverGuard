"""
SilverGuard 16-Table Production Relational Schema (SQLAlchemy 2.0 Async).
Uses PostgreSQL JSONB + native UUID in production while maintaining full dialect portability for async test suites.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base

JSONType = JSON().with_variant(JSONB(), "postgresql")
BigIntPK = BigInteger().with_variant(Integer(), "sqlite")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# =====================================================================
# Domain A: Identity, Communities & Audit (4 Tables)
# =====================================================================


class Community(Base):
    __tablename__ = "communities"

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    city: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    district: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('USER', 'ADMIN')", name="ck_users_role"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(64), nullable=False)
    avatar_data: Mapped[str] = mapped_column(Text, nullable=False, default="")
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="USER")
    community_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("communities.id", ondelete="SET NULL"), nullable=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class UserSession(Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        Index("idx_user_sessions_user", "user_id", "is_revoked"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    client_type: Mapped[str] = mapped_column(String(32), nullable=False, default="web")
    is_revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AdminAuditLog(Base):
    __tablename__ = "admin_audit_logs"
    __table_args__ = (
        Index("idx_admin_audit_time", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    admin_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    target_type: Mapped[str] = mapped_column(String(64), nullable=False)
    target_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    before_state: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    after_state: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


# =====================================================================
# Domain B: Elder Devices & Multi-User Family Bindings (3 Tables)
# =====================================================================


class ElderDevice(Base):
    __tablename__ = "elder_devices"
    __table_args__ = (
        CheckConstraint("health_score >= 0 AND health_score <= 100", name="ck_elder_health_score"),
        Index("idx_elder_devices_community", "community_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_uid: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    device_token_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    elder_name: Mapped[str] = mapped_column(String(64), nullable=False, default="家中长辈")
    device_model: Mapped[str] = mapped_column(String(128), nullable=False, default="Android 设备")
    os_version: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    community_id: Mapped[int | None] = mapped_column(
        BigIntPK, ForeignKey("communities.id", ondelete="SET NULL"), nullable=True
    )
    guard_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    health_score: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=100)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class DeviceBinding(Base):
    __tablename__ = "device_bindings"
    __table_args__ = (
        UniqueConstraint("user_id", "device_id", name="uq_binding_user_device"),
        CheckConstraint("bind_role IN ('OWNER', 'MEMBER')", name="ck_binding_role"),
        CheckConstraint("status IN ('ACTIVE', 'UNBOUND')", name="ck_binding_status"),
        Index("idx_bindings_user_active", "user_id", "status"),
        Index("idx_bindings_device_active", "device_id", "status"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("elder_devices.id", ondelete="CASCADE"), nullable=False
    )
    relation_label: Mapped[str] = mapped_column(String(64), nullable=False, default="长辈手机")
    bind_role: Mapped[str] = mapped_column(String(16), nullable=False, default="OWNER")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="ACTIVE")
    bound_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class DeviceBindingLog(Base):
    __tablename__ = "device_binding_logs"
    __table_args__ = (
        Index("idx_binding_logs_device_time", "device_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("elder_devices.id", ondelete="CASCADE"), nullable=False
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(32), nullable=False)  # CODE_GENERATED | BOUND | UNBOUND
    code_masked: Mapped[str] = mapped_column(String(16), nullable=False, default="")
    detail: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


# =====================================================================
# Domain C: Device Audits, Dynamic Security Events & Commands (3 Tables)
# =====================================================================


class AppAudit(Base):
    __tablename__ = "app_audits"
    __table_args__ = (
        UniqueConstraint("device_id", "package_name", name="uq_app_audit_device_pkg"),
        CheckConstraint("risk_level IN ('SAFE', 'MEDIUM', 'HIGH', 'CRITICAL')", name="ck_app_audit_risk_level"),
        CheckConstraint("control_status IN ('NORMAL', 'BLOCKED', 'TRUSTED')", name="ck_app_audit_control_status"),
        Index("idx_app_audits_device_risk", "device_id", "risk_score"),
        Index("idx_app_audits_pkg", "package_name"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("elder_devices.id", ondelete="CASCADE"), nullable=False
    )
    package_name: Mapped[str] = mapped_column(String(255), nullable=False)
    app_name: Mapped[str] = mapped_column(String(128), nullable=False)
    version_name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    installer_source: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    is_sideloaded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    permissions: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    high_risk_perms: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    sensitive_behaviors: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    blacklist_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ml_score: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    ml_algorithm: Mapped[str] = mapped_column(String(32), nullable=False, default="rule_tree")
    ml_model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="rule-tree-v1")
    feature_explanations: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    llm_triggered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    risk_score: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=0)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="SAFE")
    analysis_engine: Mapped[str] = mapped_column(String(64), nullable=False, default="rule_tree (0-token)")
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    mismatch_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    elder_speech: Mapped[str] = mapped_column(Text, nullable=False, default="")
    child_advice: Mapped[str] = mapped_column(Text, nullable=False, default="")
    control_status: Mapped[str] = mapped_column(String(16), nullable=False, default="NORMAL")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class SecurityEvent(Base):
    __tablename__ = "security_events"
    __table_args__ = (
        CheckConstraint(
            "event_type IN ('AD_POPUP', 'ILLEGAL_JUMP', 'SETTINGS_HIJACK', 'BLOCKED_LAUNCH', 'INSTALL_BLOCKED')",
            name="ck_sec_event_type",
        ),
        CheckConstraint("risk_level IN ('MEDIUM', 'HIGH', 'CRITICAL')", name="ck_sec_event_risk"),
        Index("idx_events_device_time", "device_id", "created_at"),
        Index("idx_events_global_time", "created_at"),
        Index("idx_events_pkg", "package_name"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("elder_devices.id", ondelete="CASCADE"), nullable=False
    )
    package_name: Mapped[str] = mapped_column(String(255), nullable=False)
    app_name: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="HIGH")
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    captured_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    jump_chain: Mapped[str] = mapped_column(Text, nullable=False, default="")
    ai_analysis: Mapped[str] = mapped_column(Text, nullable=False, default="")
    elder_speech: Mapped[str] = mapped_column(Text, nullable=False, default="")
    analysis_engine: Mapped[str] = mapped_column(String(64), nullable=False, default="rule-tree+semantic-fallback")
    handled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    handled_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    handled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class RemoteCommand(Base):
    __tablename__ = "remote_commands"
    __table_args__ = (
        CheckConstraint(
            "command_type IN ('VOICE_WARN', 'BLOCK_APP', 'TRUST_APP', 'TRIGGER_SCAN')",
            name="ck_cmd_type",
        ),
        CheckConstraint(
            "status IN ('PENDING', 'DELIVERED', 'ACKED', 'EXPIRED')",
            name="ck_cmd_status",
        ),
        Index("idx_commands_device_status", "device_id", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    device_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("elder_devices.id", ondelete="CASCADE"), nullable=False
    )
    sender_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    command_type: Mapped[str] = mapped_column(String(32), nullable=False)
    target_package: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    target_app_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    acked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# =====================================================================
# Domain D: Threat Intelligence, ML Feature Library & Registry (5 Tables)
# =====================================================================


class ThreatIntelligence(Base):
    __tablename__ = "threat_intelligence"
    __table_args__ = (
        CheckConstraint(
            "community_verdict IN ('OBSERVING', 'CONFIRMED_ROGUE', 'FALSE_POSITIVE')",
            name="ck_threat_verdict",
        ),
        Index("idx_threat_intel_rank", "affected_device_count", "total_event_count"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    package_name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    app_name: Mapped[str] = mapped_column(String(128), nullable=False)
    affected_device_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_event_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_risk_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=Decimal("0.00"))
    max_risk_level: Mapped[str] = mapped_column(String(16), nullable=False, default="MEDIUM")
    common_high_risk_perms: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    latest_ai_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    community_verdict: Mapped[str] = mapped_column(String(24), nullable=False, default="OBSERVING")
    verified_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AppFeatureSample(Base):
    """Dedicated ML Training Feature Corpus (Data Flywheel)."""

    __tablename__ = "app_feature_samples"
    __table_args__ = (
        CheckConstraint("label IN (0, 1)", name="ck_feature_sample_label"),
        CheckConstraint(
            "label_source IN ('PUBLIC_DATASET', 'SEED_CORPUS', 'LLM_VERIFIED', 'ADMIN_CONFIRMED', 'USER_FEEDBACK')",
            name="ck_feature_sample_source",
        ),
        Index("idx_feature_samples_label_source", "label", "label_source"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    sample_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    package_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    app_name: Mapped[str] = mapped_column(String(128), nullable=False)
    feature_schema_version: Mapped[str] = mapped_column(String(16), nullable=False, default="v2")
    feature_vector: Mapped[dict[str, float]] = mapped_column(JSONType, nullable=False, default=dict)
    raw_permissions: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    raw_behaviors: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    is_sideloaded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    label: Mapped[int] = mapped_column(SmallInteger, nullable=False)  # 0=BENIGN, 1=ROGUE
    label_source: Mapped[str] = mapped_column(String(32), nullable=False, default="SEED_CORPUS")
    sample_weight: Mapped[Decimal] = mapped_column(Numeric(4, 2), nullable=False, default=Decimal("1.00"))
    is_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class MlModelVersion(Base):
    """Registered ML Classifier Artifacts & Benchmark Metrics."""

    __tablename__ = "ml_model_versions"
    __table_args__ = (
        CheckConstraint(
            "algorithm IN ('rule_tree', 'logistic_regression', 'random_forest', 'gbdt', 'mlp')",
            name="ck_ml_algorithm",
        ),
        Index("idx_ml_models_active", "is_active"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    algorithm: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    feature_schema_version: Mapped[str] = mapped_column(String(16), nullable=False, default="v2")
    training_sample_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    feature_importances: Mapped[dict[str, float]] = mapped_column(JSONType, nullable=False, default=dict)
    artifact_path: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    trained_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class LlmProvider(Base):
    """Multi-Provider Encrypted LLM Failover & Quota Pool (16th table)."""

    __tablename__ = "llm_providers"
    __table_args__ = (
        CheckConstraint("provider_type IN ('openai_compatible', 'ollama')", name="ck_llm_provider_type"),
        CheckConstraint("priority >= 1 AND priority <= 100", name="ck_llm_provider_priority"),
        Index("idx_llm_providers_routing", "is_enabled", "priority"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    provider_type: Mapped[str] = mapped_column(String(32), nullable=False, default="openai_compatible")
    base_url: Mapped[str] = mapped_column(String(255), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    api_key_encrypted: Mapped[str] = mapped_column(Text, nullable=False, default="")
    priority: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=10)
    timeout_seconds: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=18)
    daily_token_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    daily_tokens_used: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    daily_calls_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    quota_date: Mapped[date] = mapped_column(Date, nullable=False, default=lambda: datetime.now(timezone.utc).date())
    total_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cooldown_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class LlmCache(Base):
    """L2 Persistent Cross-Community LLM Verification Cache."""

    __tablename__ = "llm_cache"

    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    package_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    app_name: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    response_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    hit_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_hit_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class SystemConfig(Base):
    """Persistent Dynamic System Policy & Threshold Settings."""

    __tablename__ = "system_configs"

    config_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    config_value: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    description: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
