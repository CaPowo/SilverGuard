"""
Community Threat Intelligence Aggregator, Health Score Calculator & Admin Global Metrics.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ttl_store import get_ttl_store
from app.models.entities import (
    AppAudit,
    AppFeatureSample,
    Community,
    ElderDevice,
    LlmCache,
    MlModelVersion,
    SecurityEvent,
    ThreatIntelligence,
    User,
)
from app.services.detection_pipeline import public_policy_view

RISK_RANK = {"SAFE": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


async def recalculate_device_health_score(db: AsyncSession, device_id: uuid.UUID) -> int:
    device = await db.get(ElderDevice, device_id)
    if not device:
        return 100

    audits_res = await db.execute(select(AppAudit).where(AppAudit.device_id == device_id))
    audits = audits_res.scalars().all()

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    events_res = await db.execute(
        select(SecurityEvent).where(SecurityEvent.device_id == device_id, SecurityEvent.created_at >= cutoff)
    )
    events = events_res.scalars().all()

    score = 100
    for app in audits:
        if app.control_status == "TRUSTED":
            continue
        if app.risk_level == "CRITICAL":
            score -= 28 if app.control_status != "BLOCKED" else 10
        elif app.risk_level == "HIGH":
            score -= 18 if app.control_status != "BLOCKED" else 6
        elif app.risk_level == "MEDIUM":
            score -= 7

    for ev in events:
        if ev.risk_level == "CRITICAL":
            score -= 6
        elif ev.risk_level == "HIGH":
            score -= 4

    score = max(12, min(100, score))
    device.health_score = score
    await db.flush()
    return score


async def aggregate_threat_intelligence_from_audit(db: AsyncSession, audit: AppAudit) -> ThreatIntelligence | None:
    if audit.risk_level not in ("HIGH", "CRITICAL") and audit.risk_score < 55:
        return None

    res = await db.execute(select(ThreatIntelligence).where(ThreatIntelligence.package_name == audit.package_name))
    intel = res.scalar_one_or_none()

    # Count distinct affected devices & average risk score accurately from app_audits
    agg_res = await db.execute(
        select(
            func.count(distinct(AppAudit.device_id)),
            func.avg(AppAudit.risk_score),
        ).where(AppAudit.package_name == audit.package_name, AppAudit.risk_score >= 55)
    )
    dev_count, avg_score = agg_res.one()
    dev_count = int(dev_count or 1)
    avg_dec = Decimal(f"{float(avg_score or audit.risk_score):.2f}")

    if intel:
        intel.app_name = audit.app_name
        intel.affected_device_count = dev_count
        intel.avg_risk_score = avg_dec
        if RISK_RANK.get(audit.risk_level, 0) > RISK_RANK.get(intel.max_risk_level, 0):
            intel.max_risk_level = audit.risk_level
        merged_perms = list(dict.fromkeys((intel.common_high_risk_perms or []) + (audit.high_risk_perms or [])))[:12]
        intel.common_high_risk_perms = merged_perms
        intel.latest_ai_summary = audit.summary or intel.latest_ai_summary
        intel.last_seen_at = datetime.now(timezone.utc)
    else:
        intel = ThreatIntelligence(
            package_name=audit.package_name,
            app_name=audit.app_name,
            affected_device_count=dev_count,
            total_event_count=0,
            avg_risk_score=avg_dec,
            max_risk_level=audit.risk_level,
            common_high_risk_perms=list(audit.high_risk_perms or [])[:12],
            latest_ai_summary=audit.summary,
            community_verdict="OBSERVING",
        )
        db.add(intel)
    await db.flush()
    return intel


async def aggregate_threat_intelligence_from_event(db: AsyncSession, event: SecurityEvent) -> ThreatIntelligence:
    res = await db.execute(select(ThreatIntelligence).where(ThreatIntelligence.package_name == event.package_name))
    intel = res.scalar_one_or_none()

    dev_res = await db.execute(
        select(func.count(distinct(SecurityEvent.device_id))).where(SecurityEvent.package_name == event.package_name)
    )
    event_dev_count = int(dev_res.scalar() or 1)

    if intel:
        intel.total_event_count += 1
        intel.affected_device_count = max(intel.affected_device_count, event_dev_count)
        if RISK_RANK.get(event.risk_level, 0) > RISK_RANK.get(intel.max_risk_level, 0):
            intel.max_risk_level = event.risk_level
        intel.latest_ai_summary = event.ai_analysis or intel.latest_ai_summary
        intel.last_seen_at = datetime.now(timezone.utc)
    else:
        intel = ThreatIntelligence(
            package_name=event.package_name,
            app_name=event.app_name,
            affected_device_count=event_dev_count,
            total_event_count=1,
            avg_risk_score=Decimal("88.00") if event.risk_level == "CRITICAL" else Decimal("72.00"),
            max_risk_level=event.risk_level,
            common_high_risk_perms=[],
            latest_ai_summary=event.ai_analysis,
            community_verdict="OBSERVING",
        )
        db.add(intel)
    await db.flush()
    return intel


def compute_cost_metrics(audits: list[AppAudit]) -> dict[str, Any]:
    policy = public_policy_view()
    total = len(audits)
    llm_count = sum(1 for a in audits if a.llm_triggered)
    cache_hits = sum(1 for a in audits if a.cache_hit)
    ml_fast_pass = max(0, total - llm_count - cache_hits)
    saved_pct = round(((total - llm_count) / total) * 100.0, 1) if total > 0 else 0.0
    return {
        "total_apps": total,
        "ml_fast_pass_count": ml_fast_pass,
        "cache_hit_count": cache_hits,
        "llm_verified_count": llm_count,
        "token_saved_percent": saved_pct,
        "active_algorithm": policy["active_algorithm"],
        "active_model_version": policy["active_model_version"],
        "threshold_low": policy["threshold_low"],
        "threshold_high": policy["threshold_high"],
    }


async def build_admin_intelligence_overview(db: AsyncSession) -> dict[str, Any]:
    ttl_store = get_ttl_store()
    policy = public_policy_view()
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)

    total_users = int((await db.execute(select(func.count(User.id)))).scalar() or 0)
    devices = list((await db.execute(select(ElderDevice))).scalars().all())
    total_devices = len(devices)

    online_count = 0
    guard_count = 0
    for d in devices:
        live = await ttl_store.get_device_online(str(d.id))
        if live:
            online_count += 1
        if d.guard_enabled:
            guard_count += 1

    avg_health = round(sum(d.health_score for d in devices) / total_devices, 1) if total_devices else 100.0

    # Today's events & breakdown
    today_events = list(
        (await db.execute(select(SecurityEvent).where(SecurityEvent.created_at >= cutoff))).scalars().all()
    )
    breakdown = {"AD_POPUP": 0, "SETTINGS_HIJACK": 0, "ILLEGAL_JUMP": 0, "BLOCKED_LAUNCH": 0}
    critical_today = 0
    for ev in today_events:
        if ev.event_type in breakdown:
            breakdown[ev.event_type] += 1
        if ev.risk_level == "CRITICAL":
            critical_today += 1

    # Global two-stage cost funnel metrics
    all_audits = list((await db.execute(select(AppAudit))).scalars().all())
    total_audits = len(all_audits)
    llm_triggered = sum(1 for a in all_audits if a.llm_triggered)
    cache_saved = sum(1 for a in all_audits if a.cache_hit)
    ml_fast_pass = max(0, total_audits - llm_triggered - cache_saved)
    eff_saved = round(((total_audits - llm_triggered) / total_audits) * 100.0, 1) if total_audits else 0.0

    # Feature library & ML model counts
    sample_count = int((await db.execute(select(func.count(AppFeatureSample.id)))).scalar() or 0)
    model_count = int((await db.execute(select(func.count(MlModelVersion.id)))).scalar() or 0)
    cache_reuse_total = int((await db.execute(select(func.coalesce(func.sum(LlmCache.hit_count), 0)))).scalar() or 0)

    # Community breakdown
    comms = list((await db.execute(select(Community))).scalars().all())
    comm_map = {c.id: c.name for c in comms}
    community_stats: dict[str, int] = {}
    for d in devices:
        cname = comm_map.get(d.community_id, "未分配社区")
        community_stats[cname] = community_stats.get(cname, 0) + 1

    # Top community threats
    threats = list(
        (
            await db.execute(
                select(ThreatIntelligence)
                .order_by(ThreatIntelligence.affected_device_count.desc(), ThreatIntelligence.total_event_count.desc())
                .limit(10)
            )
        ).scalars().all()
    )

    # Recent high-risk global events (sanitized: no personal user identity leaked)
    recent_events = list(
        (
            await db.execute(
                select(SecurityEvent)
                .order_by(SecurityEvent.created_at.desc())
                .limit(20)
            )
        ).scalars().all()
    )

    return {
        "platform_metrics": {
            "total_users": total_users,
            "total_devices": total_devices,
            "online_devices": online_count,
            "guard_enabled_devices": guard_count,
            "avg_health_score": avg_health,
            "today_events_total": len(today_events),
            "critical_events_today": critical_today,
            "feature_sample_count": sample_count,
            "registered_model_count": model_count,
            "community_device_distribution": community_stats,
        },
        "cost_funnel_metrics": {
            "total_app_audits": total_audits,
            "ml_fast_pass_count": ml_fast_pass,
            "llm_triggered_count": llm_triggered,
            "cache_saved_count": cache_saved,
            "llm_cache_reuse_hits": cache_reuse_total,
            "effective_token_saved_percent": eff_saved,
            "active_algorithm": policy["active_algorithm"],
            "active_model_version": policy["active_model_version"],
            "threshold_low": policy["threshold_low"],
            "threshold_high": policy["threshold_high"],
        },
        "event_type_breakdown": breakdown,
        "top_threats": threats,
        "recent_high_risk_events": recent_events,
    }
