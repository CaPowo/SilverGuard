"""
100% Cloud-Side Dynamic Behavior Brain (Thin-Client Telemetry -> Cloud Classification -> Directive Dispatch).
The Elder Android App contains ZERO detection rules or keyword lists; it sends raw foreground window telemetry
to `evaluate_window_telemetry()`, and this module decides:
  - NOOP
  - SHOW_WARNING_OVERLAY (AD_POPUP / ILLEGAL_JUMP)
  - FORCE_HOME_AND_WARN  (BLOCKED_LAUNCH / SETTINGS_HIJACK)
"""
from __future__ import annotations

import json
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ttl_store import get_ttl_store
from app.ml.features import TRUSTED_PACKAGE_PREFIXES
from app.models.entities import AppAudit, ElderDevice, SecurityEvent
from app.schemas.device import serialize_event
from app.services.intelligence import (
    aggregate_threat_intelligence_from_event,
    recalculate_device_health_score,
)
from app.services.llm_gateway import call_llm_with_failover
from app.services.policy_store import get_policy
from app.services.ws_manager import ws_manager

LAUNCHER_OR_SYSTEM_IGNORE = (
    "edu.hdu.silverguard",
    "com.android.systemui",
    "com.google.android.apps.nexuslauncher",
    "com.android.launcher",
    "com.miui.home",
    "com.huawei.android.launcher",
)

SETTINGS_OR_INSTALLER_PACKAGES = (
    "com.android.settings",
    "com.android.packageinstaller",
    "com.google.android.packageinstaller",
)

BROWSER_OR_INSTALLER_HINTS = (
    "packageinstaller",
    "chrome",
    "browser",
    "fakedownload",
    "download",
)


def _is_trusted_or_system(pkg: str) -> bool:
    p = (pkg or "").lower()
    if any(p.startswith(x) for x in LAUNCHER_OR_SYSTEM_IGNORE):
        return True
    if any(p.startswith(x) for x in TRUSTED_PACKAGE_PREFIXES):
        return True
    return False


def _noop_result(health_score: int, throttled: bool = False) -> dict[str, Any]:
    return {
        "throttled": throttled,
        "detected_event_type": None,
        "health_score": health_score,
        "directive": {
            "action": "NOOP",
            "risk_level": "SAFE",
            "title": "",
            "message": "",
            "elder_speech": "",
            "event_id": None,
        },
        "event": None,
    }


async def _enrich_dynamic_event(
    db: AsyncSession,
    app_name: str,
    package_name: str,
    event_type: str,
    visible_text: str,
    jump_chain: str,
) -> dict[str, Any]:
    if event_type == "BLOCKED_LAUNCH":
        return {
            "risk_level": "HIGH",
            "title": f"已自动拦截黑名单应用：{app_name}",
            "ai_analysis": f"长辈端打开了已被子女拉黑的高危应用《{app_name}》（{package_name}），云端大脑已立即下发强制退回桌面指令（0 Token）。",
            "elder_speech": f"“{app_name}”已经被您的子女标记为危险软件，守护盾已帮您安全关闭。",
            "analysis_engine": "cloud-blacklist-guard (0-token)",
        }

    if event_type == "SETTINGS_HIJACK":
        fallback = {
            "risk_level": "CRITICAL",
            "title": f"拦截设置劫持诱导：{app_name} 引导进入系统敏感设置",
            "ai_analysis": (
                f"【云端动态大脑判定】监测到《{app_name}》将长辈强制引导至系统高危设置页面（链路：{jump_chain}），"
                f"捕获界面文案：「{visible_text[:140]}」。流氓软件常借领福利话术诱骗开启无障碍或允许安装未知应用，已下发强制退回桌面指令。"
            ),
            "elder_speech": f"危险！“{app_name}”正在诱骗您修改手机重要设置，千万不要点开启，守护盾已帮您返回安全桌面！",
            "analysis_engine": "cloud-dynamic-brain+semantic-fallback",
        }
    elif event_type == "ILLEGAL_JUMP":
        fallback = {
            "risk_level": "HIGH",
            "title": f"拦截异常跨应用跳转：{app_name} 疑似诱导下载",
            "ai_analysis": (
                f"【云端动态大脑判定】监测到《{app_name}》触发异常跨应用/下载强跳（跳转链：{jump_chain}），"
                f"界面关键文本：「{visible_text[:140]}」。符合流氓软件诱导安装“全家桶”广告应用的典型特征。"
            ),
            "elder_speech": f"注意！“{app_name}”刚才私自跳转到陌生下载页面，可能有骗人软件或乱扣费风险，请立即返回安全桌面。",
            "analysis_engine": "cloud-dynamic-brain+semantic-fallback",
        }
    else:  # AD_POPUP
        fallback = {
            "risk_level": "HIGH",
            "title": f"检测到恶意诱导弹窗：{app_name}",
            "ai_analysis": (
                f"【云端动态大脑判定】在《{app_name}》前台窗口捕获到典型面向老年人的诱导/诈骗弹窗文案：「{visible_text[:140]}」。"
                "此类全屏弹窗常伴随极小伪装关闭键与高诱导“立即领取”按钮，诱导老人误点下载恶意包或授予隐私权限。"
            ),
            "elder_speech": f"注意！刚才屏幕弹出的“{app_name}”领奖窗口很可能是骗人的广告，千万别点领取，已帮您通知子女。",
            "analysis_engine": "cloud-dynamic-brain+semantic-fallback",
        }

    # Try multi-provider LLM failover pool for richer semantic verification
    sys_prompt = (
        "你是老年人手机反诈专家。后端动态行为引擎捕获到可疑窗口遥测，请输出严格 JSON："
        '{"risk_level":"MEDIUM|HIGH|CRITICAL","title":"精炼告警标题(<=26字)","ai_analysis":"专业反诈研判(60-120字)","elder_speech":"清晰温和适老语音提醒(<=55字)"}'
    )
    usr_prompt = json.dumps(
        {
            "app_name": app_name,
            "package_name": package_name,
            "event_type": event_type,
            "visible_text": visible_text[:400],
            "jump_chain": jump_chain,
        },
        ensure_ascii=False,
    )
    llm_out = await call_llm_with_failover(db, sys_prompt, usr_prompt)
    if llm_out:
        parsed, engine_tag, _provider_name = llm_out
        lvl = str(parsed.get("risk_level", fallback["risk_level"])).upper()
        if lvl not in ("MEDIUM", "HIGH", "CRITICAL"):
            lvl = fallback["risk_level"]
        return {
            "risk_level": lvl,
            "title": str(parsed.get("title", fallback["title"])),
            "ai_analysis": str(parsed.get("ai_analysis", fallback["ai_analysis"])),
            "elder_speech": str(parsed.get("elder_speech", fallback["elder_speech"])),
            "analysis_engine": f"cloud-dynamic-brain+{engine_tag}",
        }

    if not bool(get_policy().get("llm_fallback_on_all_failed", True)):
        fallback["analysis_engine"] = "cloud-dynamic-brain (llm-unavailable)"
    return fallback


async def evaluate_window_telemetry(
    db: AsyncSession,
    device: ElderDevice,
    package_name: str,
    app_name: str = "",
    class_name: str = "",
    visible_text: str = "",
    client_jump_chain: str = "",
) -> dict[str, Any]:
    pkg = package_name.strip()
    display_name = (app_name or "").strip() or pkg
    text = (visible_text or "").strip()
    cls_l = (class_name or "").lower()
    policy = get_policy()
    ttl_store = get_ttl_store()

    # Record every window transition in backend 12s sliding window
    history = await ttl_store.push_window_transition(str(device.id), pkg, display_name, class_name, window_seconds=12)
    server_chain = " -> ".join(h["package_name"] for h in history[-4:])
    effective_chain = client_jump_chain.strip() or server_chain

    # Never intercept SilverGuard itself or system launcher
    if any(pkg.lower().startswith(x) for x in LAUNCHER_OR_SYSTEM_IGNORE):
        return _noop_result(int(device.health_score))

    detected_type: str | None = None
    action = "NOOP"
    culprit_pkg = pkg
    culprit_name = display_name

    # ---- Rule 1: Device-Specific Blocked App Check (Highest Priority, 0-Token) ----
    blocked_audit = (
        await db.execute(
            select(AppAudit).where(
                AppAudit.device_id == device.id,
                AppAudit.package_name == pkg,
                AppAudit.control_status == "BLOCKED",
            )
        )
    ).scalar_one_or_none()
    if blocked_audit:
        detected_type = "BLOCKED_LAUNCH"
        action = "FORCE_HOME_AND_WARN"
        culprit_name = blocked_audit.app_name or display_name

    # ---- Rule 2: Settings Hijack Detection (3rd-party App -> System Settings sensitive screen) ----
    if not detected_type and any(pkg.lower().startswith(s) for s in SETTINGS_OR_INSTALLER_PACKAGES):
        sensitive_kws = policy.get("sensitive_settings_keywords", [])
        hit_sensitive = any(kw.lower() in text.lower() for kw in sensitive_kws)
        # Find most recent non-system/non-settings package in last 12 seconds
        now = time.time()
        prev_source = None
        for h in reversed(history[:-1]):
            if now - float(h.get("ts", 0)) <= 12.0:
                h_pkg = h.get("package_name", "")
                if not _is_trusted_or_system(h_pkg) and not any(h_pkg.lower().startswith(s) for s in SETTINGS_OR_INSTALLER_PACKAGES):
                    prev_source = h
                    break
        # Also inspect explicit client_jump_chain if provided
        if not prev_source and "->" in client_jump_chain:
            first_hop = client_jump_chain.split("->")[0].strip()
            if first_hop and not _is_trusted_or_system(first_hop):
                prev_source = {"package_name": first_hop, "app_name": app_name or first_hop}

        if hit_sensitive and prev_source:
            detected_type = "SETTINGS_HIJACK"
            action = "FORCE_HOME_AND_WARN"
            culprit_pkg = prev_source["package_name"]
            culprit_name = prev_source.get("app_name") or culprit_pkg

    # ---- Rule 3: Rogue Ad / Scam Inducement Popup Detection ----
    if not detected_type and not _is_trusted_or_system(pkg):
        popup_kws = policy.get("popup_keywords", [])
        hits = [kw for kw in popup_kws if kw in text]
        if len(hits) >= 2:
            detected_type = "AD_POPUP"
            action = "SHOW_WARNING_OVERLAY"

    # ---- Rule 4: Illegal Cross-App / Download Jump Detection ----
    if not detected_type:
        # 4a) Explicit download/installer landing activity or browser redirected from non-trusted app
        is_download_target = any(h in cls_l or h in pkg.lower() for h in BROWSER_OR_INSTALLER_HINTS)
        has_download_cue = any(w in text for w in ("下载", "安装包", "未知来源", ".apk", "领鸡蛋", "领红包", "免费领"))
        if is_download_target and (has_download_cue or not _is_trusted_or_system(pkg)):
            prev_3rd = None
            for h in reversed(history):
                if not _is_trusted_or_system(h["package_name"]):
                    prev_3rd = h
                    break
            if prev_3rd:
                detected_type = "ILLEGAL_JUMP"
                action = "SHOW_WARNING_OVERLAY"
                culprit_pkg = prev_3rd["package_name"]
                culprit_name = prev_3rd.get("app_name") or culprit_pkg
        # 4b) Rapid 3-hop package switching within 4 seconds involving non-trusted app
        if not detected_type:
            now = time.time()
            recent_4s = [
                h for h in history
                if now - float(h.get("ts", 0)) <= 4.0 and not any(h["package_name"].lower().startswith(x) for x in LAUNCHER_OR_SYSTEM_IGNORE)
            ]
            distinct_pkgs = list(dict.fromkeys(h["package_name"] for h in recent_4s))
            if len(distinct_pkgs) >= 3 and any(not _is_trusted_or_system(p) for p in distinct_pkgs):
                detected_type = "ILLEGAL_JUMP"
                action = "SHOW_WARNING_OVERLAY"
                culprit_pkg = next(p for p in distinct_pkgs if not _is_trusted_or_system(p))
                culprit_name = culprit_pkg

    if not detected_type:
        return _noop_result(int(device.health_score))

    # Apply TTL debounce (from dynamic `system_configs`)
    debounce_sec = int(policy.get("event_rate_limit_seconds", 6))
    allowed = await ttl_store.acquire_event_throttle(str(device.id), culprit_pkg, detected_type, debounce_sec)
    if not allowed:
        # For hard-enforcement actions (BLOCKED_LAUNCH / SETTINGS_HIJACK), rate-limiting MUST only
        # suppress duplicate DB events and child WS spam — NEVER downgrade FORCE_HOME_AND_WARN to NOOP,
        # otherwise rapid re-launches within the debounce window would bypass blocking!
        if action == "FORCE_HOME_AND_WARN":
            if detected_type == "BLOCKED_LAUNCH":
                title = f"已自动拦截黑名单应用：{culprit_name}"
                msg = f"《{culprit_name}》已被您的家人加入拦截保护，守护盾已帮您安全关闭。"
                speech = f"“{culprit_name}”已经被您的子女标记为危险软件，守护盾已帮您安全关闭。"
                risk_lvl = "HIGH"
            else:
                title = f"拦截设置劫持诱导：{culprit_name} 引导进入系统敏感设置"
                msg = f"《{culprit_name}》正在引导进入系统敏感设置，守护盾已强制返回安全桌面。"
                speech = f"危险！“{culprit_name}”正在诱骗您修改手机重要设置，守护盾已帮您返回安全桌面！"
                risk_lvl = "CRITICAL"
            return {
                "throttled": True,
                "detected_event_type": detected_type,
                "health_score": int(device.health_score),
                "directive": {
                    "action": "FORCE_HOME_AND_WARN",
                    "risk_level": risk_lvl,
                    "title": title,
                    "message": msg,
                    "elder_speech": speech,
                    "event_id": None,
                },
                "event": None,
            }
        return _noop_result(int(device.health_score), throttled=True)

    ai_res = await _enrich_dynamic_event(
        db=db,
        app_name=culprit_name,
        package_name=culprit_pkg,
        event_type=detected_type,
        visible_text=text,
        jump_chain=effective_chain,
    )

    event = SecurityEvent(
        device_id=device.id,
        package_name=culprit_pkg,
        app_name=culprit_name,
        event_type=detected_type,
        risk_level=ai_res["risk_level"],
        title=ai_res["title"],
        captured_text=text[:1500],
        jump_chain=effective_chain[:500],
        ai_analysis=ai_res["ai_analysis"],
        elder_speech=ai_res["elder_speech"],
        analysis_engine=ai_res["analysis_engine"],
        handled=False,
    )
    db.add(event)
    await db.flush()

    await aggregate_threat_intelligence_from_event(db, event)
    health_score = await recalculate_device_health_score(db, device.id)
    ev_dict = serialize_event(event)

    directive = {
        "action": action,
        "risk_level": event.risk_level,
        "title": event.title,
        "message": event.ai_analysis,
        "elder_speech": event.elder_speech,
        "event_id": event.id,
    }

    await ws_manager.notify_device_guardians_and_admins(
        db,
        device.id,
        payload={"type": "NEW_EVENT", "device_id": str(device.id), "event": ev_dict, "health_score": health_score},
        admin_payload={
            "type": "ADMIN_THREAT_UPDATE",
            "event": {
                "id": event.id,
                "package_name": event.package_name,
                "app_name": event.app_name,
                "event_type": event.event_type,
                "risk_level": event.risk_level,
                "title": event.title,
                "created_at": event.created_at.isoformat(),
            },
        },
    )

    return {
        "throttled": False,
        "detected_event_type": detected_type,
        "health_score": health_score,
        "directive": directive,
        "event": ev_dict,
    }
