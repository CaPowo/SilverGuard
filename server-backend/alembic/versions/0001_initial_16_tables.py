"""Initial 16-table production schema for SilverGuard (PostgreSQL 18 + JSONB + Multi-Provider LLM Pool + ML Feature Library)

Revision ID: 0001_initial_16_tables
Revises:
Create Date: 2026-12-29 15:30:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_16_tables"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

JSONType = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    # 1. communities
    op.create_table(
        "communities",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("city", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("district", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )

    # 2. users
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False, server_default="USER"),
        sa.Column("community_id", sa.BigInteger(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('USER', 'ADMIN')", name="ck_users_role"),
        sa.ForeignKeyConstraint(["community_id"], ["communities.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
        sa.UniqueConstraint("phone"),
    )
    op.create_index("ix_users_username", "users", ["username"], unique=True)
    op.create_index("ix_users_community_id", "users", ["community_id"])

    # 3. user_sessions
    op.create_table(
        "user_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=128), nullable=False),
        sa.Column("client_type", sa.String(length=32), nullable=False, server_default="web"),
        sa.Column("is_revoked", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("refresh_token_hash"),
    )
    op.create_index("idx_user_sessions_user", "user_sessions", ["user_id", "is_revoked"])

    # 4. admin_audit_logs
    op.create_table(
        "admin_audit_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("admin_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("target_type", sa.String(length=64), nullable=False),
        sa.Column("target_id", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("before_state", JSONType, nullable=False),
        sa.Column("after_state", JSONType, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["admin_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_admin_audit_time", "admin_audit_logs", ["created_at"])

    # 5. elder_devices
    op.create_table(
        "elder_devices",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("device_uid", sa.String(length=128), nullable=False),
        sa.Column("device_token_hash", sa.String(length=128), nullable=False),
        sa.Column("elder_name", sa.String(length=64), nullable=False, server_default="家中长辈"),
        sa.Column("device_model", sa.String(length=128), nullable=False, server_default="Android 设备"),
        sa.Column("os_version", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("community_id", sa.BigInteger(), nullable=True),
        sa.Column("guard_enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("health_score", sa.SmallInteger(), nullable=False, server_default="100"),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("health_score >= 0 AND health_score <= 100", name="ck_elder_health_score"),
        sa.ForeignKeyConstraint(["community_id"], ["communities.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("device_uid"),
    )
    op.create_index("idx_elder_devices_community", "elder_devices", ["community_id"])

    # 6. device_bindings
    op.create_table(
        "device_bindings",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("device_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("relation_label", sa.String(length=64), nullable=False, server_default="长辈手机"),
        sa.Column("bind_role", sa.String(length=16), nullable=False, server_default="OWNER"),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="ACTIVE"),
        sa.Column("bound_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("bind_role IN ('OWNER', 'MEMBER')", name="ck_binding_role"),
        sa.CheckConstraint("status IN ('ACTIVE', 'UNBOUND')", name="ck_binding_status"),
        sa.ForeignKeyConstraint(["device_id"], ["elder_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "device_id", name="uq_binding_user_device"),
    )
    op.create_index("idx_bindings_user_active", "device_bindings", ["user_id", "status"])
    op.create_index("idx_bindings_device_active", "device_bindings", ["device_id", "status"])

    # 7. device_binding_logs
    op.create_table(
        "device_binding_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("device_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("code_masked", sa.String(length=16), nullable=False, server_default=""),
        sa.Column("detail", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["device_id"], ["elder_devices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_binding_logs_device_time", "device_binding_logs", ["device_id", "created_at"])

    # 8. app_audits
    op.create_table(
        "app_audits",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("device_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("package_name", sa.String(length=255), nullable=False),
        sa.Column("app_name", sa.String(length=128), nullable=False),
        sa.Column("version_name", sa.String(length=64), nullable=False, server_default=""),
        sa.Column("installer_source", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("is_sideloaded", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("permissions", JSONType, nullable=False),
        sa.Column("high_risk_perms", JSONType, nullable=False),
        sa.Column("sensitive_behaviors", JSONType, nullable=False),
        sa.Column("blacklist_hit", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("ml_score", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("ml_algorithm", sa.String(length=32), nullable=False, server_default="rule_tree"),
        sa.Column("ml_model_version", sa.String(length=64), nullable=False, server_default="rule-tree-v1"),
        sa.Column("feature_explanations", JSONType, nullable=False),
        sa.Column("llm_triggered", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("risk_score", sa.SmallInteger(), nullable=False, server_default="0"),
        sa.Column("risk_level", sa.String(length=16), nullable=False, server_default="SAFE"),
        sa.Column("analysis_engine", sa.String(length=64), nullable=False, server_default="rule_tree (0-token)"),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("mismatch_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("elder_speech", sa.Text(), nullable=False, server_default=""),
        sa.Column("child_advice", sa.Text(), nullable=False, server_default=""),
        sa.Column("control_status", sa.String(length=16), nullable=False, server_default="NORMAL"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("risk_level IN ('SAFE', 'MEDIUM', 'HIGH', 'CRITICAL')", name="ck_app_audit_risk_level"),
        sa.CheckConstraint("control_status IN ('NORMAL', 'BLOCKED', 'TRUSTED')", name="ck_app_audit_control_status"),
        sa.ForeignKeyConstraint(["device_id"], ["elder_devices.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("device_id", "package_name", name="uq_app_audit_device_pkg"),
    )
    op.create_index("idx_app_audits_device_risk", "app_audits", ["device_id", "risk_score"])
    op.create_index("idx_app_audits_pkg", "app_audits", ["package_name"])

    # 9. security_events
    op.create_table(
        "security_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("device_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("package_name", sa.String(length=255), nullable=False),
        sa.Column("app_name", sa.String(length=128), nullable=False),
        sa.Column("event_type", sa.String(length=32), nullable=False),
        sa.Column("risk_level", sa.String(length=16), nullable=False, server_default="HIGH"),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("captured_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("jump_chain", sa.Text(), nullable=False, server_default=""),
        sa.Column("ai_analysis", sa.Text(), nullable=False, server_default=""),
        sa.Column("elder_speech", sa.Text(), nullable=False, server_default=""),
        sa.Column("analysis_engine", sa.String(length=64), nullable=False, server_default="rule-tree+semantic-fallback"),
        sa.Column("handled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("handled_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "event_type IN ('AD_POPUP', 'ILLEGAL_JUMP', 'SETTINGS_HIJACK', 'BLOCKED_LAUNCH')",
            name="ck_sec_event_type",
        ),
        sa.CheckConstraint("risk_level IN ('MEDIUM', 'HIGH', 'CRITICAL')", name="ck_sec_event_risk"),
        sa.ForeignKeyConstraint(["device_id"], ["elder_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["handled_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_events_device_time", "security_events", ["device_id", "created_at"])
    op.create_index("idx_events_global_time", "security_events", ["created_at"])
    op.create_index("idx_events_pkg", "security_events", ["package_name"])

    # 10. remote_commands
    op.create_table(
        "remote_commands",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("device_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sender_user_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("command_type", sa.String(length=32), nullable=False),
        sa.Column("target_package", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("target_app_name", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("message", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(length=16), nullable=False, server_default="PENDING"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("acked_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "command_type IN ('VOICE_WARN', 'BLOCK_APP', 'TRUST_APP', 'TRIGGER_SCAN')",
            name="ck_cmd_type",
        ),
        sa.CheckConstraint("status IN ('PENDING', 'DELIVERED', 'ACKED', 'EXPIRED')", name="ck_cmd_status"),
        sa.ForeignKeyConstraint(["device_id"], ["elder_devices.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["sender_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_commands_device_status", "remote_commands", ["device_id", "status", "created_at"])

    # 11. threat_intelligence
    op.create_table(
        "threat_intelligence",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("package_name", sa.String(length=255), nullable=False),
        sa.Column("app_name", sa.String(length=128), nullable=False),
        sa.Column("affected_device_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_event_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("avg_risk_score", sa.Numeric(precision=5, scale=2), nullable=False, server_default="0"),
        sa.Column("max_risk_level", sa.String(length=16), nullable=False, server_default="MEDIUM"),
        sa.Column("common_high_risk_perms", JSONType, nullable=False),
        sa.Column("latest_ai_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("community_verdict", sa.String(length=24), nullable=False, server_default="OBSERVING"),
        sa.Column("verified_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "community_verdict IN ('OBSERVING', 'CONFIRMED_ROGUE', 'FALSE_POSITIVE')",
            name="ck_threat_verdict",
        ),
        sa.ForeignKeyConstraint(["verified_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("package_name"),
    )
    op.create_index("idx_threat_intel_rank", "threat_intelligence", ["affected_device_count", "total_event_count"])

    # 12. app_feature_samples
    op.create_table(
        "app_feature_samples",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("sample_hash", sa.String(length=64), nullable=False),
        sa.Column("package_name", sa.String(length=255), nullable=False),
        sa.Column("app_name", sa.String(length=128), nullable=False),
        sa.Column("feature_schema_version", sa.String(length=16), nullable=False, server_default="v1"),
        sa.Column("feature_vector", JSONType, nullable=False),
        sa.Column("raw_permissions", JSONType, nullable=False),
        sa.Column("raw_behaviors", JSONType, nullable=False),
        sa.Column("is_sideloaded", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("label", sa.SmallInteger(), nullable=False),
        sa.Column("label_source", sa.String(length=32), nullable=False, server_default="SEED_CORPUS"),
        sa.Column("sample_weight", sa.Numeric(precision=4, scale=2), nullable=False, server_default="1.00"),
        sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("label IN (0, 1)", name="ck_feature_sample_label"),
        sa.CheckConstraint(
            "label_source IN ('SEED_CORPUS', 'LLM_VERIFIED', 'ADMIN_CONFIRMED', 'USER_FEEDBACK')",
            name="ck_feature_sample_source",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("sample_hash"),
    )
    op.create_index("ix_app_feature_samples_package_name", "app_feature_samples", ["package_name"])
    op.create_index("idx_feature_samples_label_source", "app_feature_samples", ["label", "label_source"])

    # 13. ml_model_versions
    op.create_table(
        "ml_model_versions",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("algorithm", sa.String(length=32), nullable=False),
        sa.Column("version", sa.String(length=64), nullable=False),
        sa.Column("feature_schema_version", sa.String(length=16), nullable=False, server_default="v1"),
        sa.Column("training_sample_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metrics", JSONType, nullable=False),
        sa.Column("feature_importances", JSONType, nullable=False),
        sa.Column("artifact_path", sa.String(length=512), nullable=False, server_default=""),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("trained_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "algorithm IN ('rule_tree', 'logistic_regression', 'random_forest', 'gbdt', 'mlp')",
            name="ck_ml_algorithm",
        ),
        sa.ForeignKeyConstraint(["trained_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version"),
    )
    op.create_index("idx_ml_models_active", "ml_model_versions", ["is_active"])

    # 14. llm_providers (Multi-Provider Failover & Quota Pool)
    op.create_table(
        "llm_providers",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("provider_type", sa.String(length=32), nullable=False, server_default="openai_compatible"),
        sa.Column("base_url", sa.String(length=255), nullable=False),
        sa.Column("model_name", sa.String(length=128), nullable=False),
        sa.Column("api_key_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("priority", sa.SmallInteger(), nullable=False, server_default="10"),
        sa.Column("timeout_seconds", sa.SmallInteger(), nullable=False, server_default="18"),
        sa.Column("daily_token_limit", sa.Integer(), nullable=True),
        sa.Column("daily_tokens_used", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("daily_calls_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quota_date", sa.Date(), nullable=False, server_default=sa.func.current_date()),
        sa.Column("total_failures", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cooldown_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=False, server_default=""),
        sa.Column("is_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("provider_type IN ('openai_compatible', 'ollama')", name="ck_llm_provider_type"),
        sa.CheckConstraint("priority >= 1 AND priority <= 100", name="ck_llm_provider_priority"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("idx_llm_providers_routing", "llm_providers", ["is_enabled", "priority"])

    # 15. llm_cache
    op.create_table(
        "llm_cache",
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("package_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("app_name", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("model_name", sa.String(length=64), nullable=False),
        sa.Column("response_json", JSONType, nullable=False),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("last_hit_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("cache_key"),
    )

    # 16. system_configs
    op.create_table(
        "system_configs",
        sa.Column("config_key", sa.String(length=64), nullable=False),
        sa.Column("config_value", JSONType, nullable=False),
        sa.Column("description", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("config_key"),
    )


def downgrade() -> None:
    for table in (
        "system_configs",
        "llm_cache",
        "llm_providers",
        "ml_model_versions",
        "app_feature_samples",
        "threat_intelligence",
        "remote_commands",
        "security_events",
        "app_audits",
        "device_binding_logs",
        "device_bindings",
        "elder_devices",
        "admin_audit_logs",
        "user_sessions",
        "users",
        "communities",
    ):
        op.drop_table(table)
