"""
Database-Backed Dynamic System Policy Store (`system_configs`).
All operational thresholds, TTLs, rate limits, and dynamic scam keywords are
live-editable by Global Admins without touching `.env` or restarting the server.
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.responses import ApiError
from app.models.entities import AdminAuditLog, SystemConfig

DEFAULT_STATIC_SYSTEM_PROMPT = (
    "你是专注保护中国老年人手机安全的反诈与移动安全专家。"
    "阶段一机器学习模型已提取 40 维双视角特征并对目标应用给出可疑评分，现交由你进行阶段二语义二次确认。"
    "请结合应用宣称功能与敏感权限/特征贡献，判断是否存在功能-权限语义背离（若为合理通信/工具类可降级防误报）。"
    "严格只输出一个 JSON 对象："
    '{"risk_score": 0-100整数, "risk_level": "SAFE|MEDIUM|HIGH|CRITICAL", '
    '"summary": "一句话风险结论(<=32字)", '
    '"mismatch_reason": "功能与权限语义背离分析报告(80-150字)", '
    '"elder_speech": "给老年人语音播报的大白话提醒(<=60字)", '
    '"child_advice": "给子女的具体处置建议(<=70字)"}'
)

DEFAULT_DYNAMIC_SYSTEM_PROMPT = (
    "你是老年人手机反诈专家。后端动态行为引擎捕获到可疑窗口遥测，请输出严格 JSON："
    '{"risk_level":"MEDIUM|HIGH|CRITICAL","title":"精炼告警标题(<=26字)",'
    '"ai_analysis":"专业反诈研判(60-120字)","elder_speech":"清晰温和适老语音提醒(<=55字)"}'
)

DEFAULT_POLICY: dict[str, Any] = {
    "ml_threshold_low": 35,
    "ml_threshold_high": 85,
    "auto_feedback_high_score": 80,
    "auto_feedback_low_score": 20,
    "bind_code_ttl_seconds": 600,
    "device_heartbeat_ttl_seconds": 45,
    "event_rate_limit_seconds": 6,
    "login_max_attempts": 5,
    "login_lock_seconds": 300,
    "bind_max_attempts_per_min": 5,
    "llm_enable_stage2": True,
    "llm_fallback_on_all_failed": True,
    "block_sideload_install": False,
    "auto_block_critical_apps": True,
    "overlay_auto_action_seconds": 10,
    "llm_temperature": 0.2,
    "llm_force_json_object": False,
    "llm_static_system_prompt": DEFAULT_STATIC_SYSTEM_PROMPT,
    "llm_dynamic_system_prompt": DEFAULT_DYNAMIC_SYSTEM_PROMPT,
    "popup_keywords": [
        "免费领鸡蛋", "土鸡蛋", "恭喜中大奖", "恭喜您中奖", "88元", "现金红包",
        "立即领取", "剩余名额", "跳过(", "一键清理病毒", "允许安装未知来源", "开启权限",
        "免费领", "领现金", "点击领取", "领红包", "成功提现", "免费提现", "提现到微信", "看视频领红包",
    ],
    "sensitive_settings_keywords": [
        "无障碍", "Accessibility", "未知来源", "安装未知应用", "悬浮窗",
        "在其他应用上层显示", "设备管理", "设备管理员", "默认主屏幕",
    ],
}

_POLICY_CACHE: dict[str, Any] = dict(DEFAULT_POLICY)


def get_policy() -> dict[str, Any]:
    return _POLICY_CACHE


async def load_policy_from_db(db: AsyncSession) -> dict[str, Any]:
    merged = dict(DEFAULT_POLICY)
    row = await db.get(SystemConfig, "runtime_policy")
    if row and isinstance(row.config_value, dict):
        for k, v in row.config_value.items():
            if k in DEFAULT_POLICY and v is not None:
                merged[k] = v
    else:
        db.add(
            SystemConfig(
                config_key="runtime_policy",
                config_value=merged,
                description="动态运营策略（双阈值、TTL、防爆破限流、LLM总开关及动态识别词库）",
            )
        )
        await db.flush()
    _POLICY_CACHE.clear()
    _POLICY_CACHE.update(merged)
    return _POLICY_CACHE


async def update_policy_in_db(
    db: AsyncSession,
    updates: dict[str, Any],
    admin_user_id: uuid.UUID | None = None,
) -> dict[str, Any]:
    before = dict(_POLICY_CACHE)
    candidate = dict(_POLICY_CACHE)

    for k, v in updates.items():
        if k in DEFAULT_POLICY and v is not None:
            candidate[k] = v

    if int(candidate["ml_threshold_low"]) >= int(candidate["ml_threshold_high"]):
        raise ApiError(400, "BAD_REQUEST", "低阈值 ml_threshold_low 必须严格小于高阈值 ml_threshold_high")
    if int(candidate["auto_feedback_low_score"]) >= int(candidate["auto_feedback_high_score"]):
        raise ApiError(400, "BAD_REQUEST", "回流低分阈值必须严格小于回流高分阈值")

    row = await db.get(SystemConfig, "runtime_policy")
    if row:
        row.config_value = candidate
    else:
        db.add(
            SystemConfig(
                config_key="runtime_policy",
                config_value=candidate,
                description="动态运营策略（双阈值、TTL、防爆破限流、LLM总开关及动态识别词库）",
            )
        )

    db.add(
        AdminAuditLog(
            admin_user_id=admin_user_id,
            action="UPDATE_CONFIG",
            target_type="system_configs",
            target_id="runtime_policy",
            before_state=before,
            after_state=candidate,
        )
    )
    await db.flush()
    _POLICY_CACHE.clear()
    _POLICY_CACHE.update(candidate)
    return dict(_POLICY_CACHE)
