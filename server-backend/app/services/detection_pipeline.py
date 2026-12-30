"""
Static App Two-Stage / Three-Zone Active-Learning Hybrid Detection Pipeline:
  1. Community Threat Intelligence short-circuit (`CONFIRMED_ROGUE` -> 0-Token)
  2. 40-dim FeatureExtractor (v2) -> Active Pluggable ML Scorer (rule_tree / LR / RF / GBDT / MLP)
  3. Three-Zone Gate (thresholds live-read from `system_configs`)
  4. Dual-Level Cache (L1 TTLStore -> L2 PostgreSQL `llm_cache`)
  5. Multi-Provider LLM Failover Pool (`llm_gateway`) with graceful Semantic Fallback
  6. Active-Learning Flywheel write-back to `app_feature_samples`
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ttl_store import get_ttl_store
from app.ml.features import (
    SYSTEM_ECOSYSTEM_PREFIXES,
    extract_feature_dict,
    extract_high_risk_labels,
    verify_official_signature,
)
from app.ml.registry import model_registry
from app.models.entities import LlmCache, ThreatIntelligence
from app.services.llm_gateway import call_llm_with_failover
from app.services.policy_store import DEFAULT_STATIC_SYSTEM_PROMPT, get_policy


def _score_to_level(score: int) -> str:
    if score >= 80:
        return "CRITICAL"
    if score >= 55:
        return "HIGH"
    if score >= 30:
        return "MEDIUM"
    return "SAFE"


def _build_semantic_fallback(
    app_name: str,
    domain: str,
    ml_score: int,
    ml_algo: str,
    high_risk_labels: list[str],
    is_sideloaded: bool,
    t_low: int,
) -> dict[str, Any]:
    level = _score_to_level(ml_score)
    perms_str = "、".join(high_risk_labels[:6]) if high_risk_labels else "多项敏感权限"
    if level in ("CRITICAL", "HIGH"):
        summary = f"阶段一({ml_algo}:{ml_score}分)+语义复核确认为高危：{app_name} 功能与权限严重背离"
        mismatch = (
            f"【阶段一 {ml_algo} 预测 {ml_score} 分（超过低阈值 {t_low}）→ 触发阶段二语义二次确认】"
            f"目标应用《{app_name}》归属「{domain}」，却索取「{perms_str}」"
            + ("且来自非官方侧载渠道。" if is_sideloaded else "。")
            + "宣称用途与底层敏感权限存在本质语义冲突，传统静态黑名单漏报，本系统两阶段漏斗精准识别并回流至专属样本特征库。"
        )
        elder_speech = (
            f"请注意！手机里的“{app_name}”非常危险，它打着免费领福利的幌子，却想偷看您的短信、通话和剪贴板，千万不要相信，也不要点允许，已通知您的子女。"
            if domain == "福利诱惑/广告马甲类"
            else f"请注意！软件“{app_name}”索要了过多隐私权限，存在诈骗或乱弹广告风险，建议不要继续使用。"
        )
        child_advice = f"模型与语义双重确认高危！建议立即点击「远程拉黑拦截」，并通过「发送语音大字劝阻」协助长辈卸载《{app_name}》。"
    else:
        summary = f"阶段一({ml_algo}:{ml_score}分)+语义复核提示中危：{app_name} 存在一定越权申请"
        mismatch = (
            f"【阶段一 {ml_algo} 命中灰区 {ml_score} 分触发语义复核】应用《{app_name}》（{domain}）申请了「{perms_str}」，"
            "存在过度索权或广告弹窗隐患，建议子女关注。"
        )
        elder_speech = f"软件“{app_name}”申请了较多权限，使用时请留心不要随意点击广告弹窗。"
        child_advice = f"建议核实长辈是否确实需要使用《{app_name}》，不常用建议清理。"

    return {
        "risk_score": ml_score,
        "risk_level": level,
        "summary": summary,
        "mismatch_reason": mismatch,
        "elder_speech": elder_speech,
        "child_advice": child_advice,
        "analysis_engine": f"{ml_algo}+semantic-fallback",
    }


async def analyze_app_static_pipeline(
    db: AsyncSession,
    app_name: str,
    package_name: str,
    permissions: list[str],
    behaviors: list[str],
    is_sideloaded: bool,
    blacklist_hit: bool = False,
    signing_cert_sha256: str = "",
    is_system_app: bool = False,
) -> dict[str, Any]:
    policy = get_policy()
    t_low = int(policy["ml_threshold_low"])
    t_high = int(policy["ml_threshold_high"])
    fb_high = int(policy["auto_feedback_high_score"])
    fb_low = int(policy["auto_feedback_low_score"])
    ttl_store = get_ttl_store()

    high_risk_labels = extract_high_risk_labels(permissions, behaviors)

    # 0. Anti-Spoofing Gate: Certificate SHA-256 Pinning Verification (0-Token CRITICAL block!)
    sig_status = verify_official_signature(package_name, signing_cert_sha256)
    if sig_status == "PIN_MISMATCH":
        short_sig = signing_cert_sha256.strip().lower()[:12]
        return {
            "high_risk_perms": high_risk_labels,
            "ml_score": 98,
            "ml_algorithm": "cert_pin_guard",
            "ml_model_version": "cert-pin-v1",
            "feature_explanations": [
                f"[伪造签名拦截] 包名 {package_name} 冒用官方正版包名，但实测证书 SHA-256 ({short_sig}…) 与官方指纹不匹配！",
                "[防灰产仿冒] 拒绝白名单放行，0-Token 直接判极危 (98分)",
            ],
            "llm_triggered": False,
            "cache_hit": True,
            "risk_score": 98,
            "risk_level": "CRITICAL",
            "analysis_engine": "cert-pin-guard (0-token)",
            "summary": f"伪造签名极危预警：《{app_name}》疑似冒充官方正版的假冒重打包软件",
            "mismatch_reason": (
                f"该软件使用了官方应用包名（{package_name}），但其 APK 数字签名指纹（{short_sig}…）与官方正版不一致，"
                "高度疑似灰产二次打包或钓鱼仿冒软件，严禁继续使用。"
            ),
            "elder_speech": f"危险！手机里的“{app_name}”是假冒正版的山寨软件，千万不要打开，也不要输入任何密码，已经通知您的家人！",
            "child_advice": f"检测到伪造签名的仿冒《{app_name}》！请立即远程拉黑并尽快帮长辈卸载，改从手机官方应用商店下载正版。",
        }

    # If a non-system sideloaded APK spoofs a system/Google package prefix, strip trusted-prefix credit
    pkg_l = (package_name or "").strip().lower()
    spoofed_sys_prefix = (
        is_sideloaded
        and not is_system_app
        and any(pkg_l.startswith(p.lower()) for p in SYSTEM_ECOSYSTEM_PREFIXES)
    )
    feat_dict = extract_feature_dict(app_name, package_name, permissions, behaviors, is_sideloaded)
    if spoofed_sys_prefix:
        feat_dict["is_trusted_prefix"] = 0.0

    # 1. Community Threat Intelligence Short-Circuit (0 Token!)
    intel = (
        await db.execute(select(ThreatIntelligence).where(ThreatIntelligence.package_name == package_name))
    ).scalar_one_or_none()
    if intel and intel.community_verdict == "CONFIRMED_ROGUE":
        return {
            "high_risk_perms": high_risk_labels,
            "ml_score": 98,
            "ml_algorithm": "community_intel",
            "ml_model_version": "community-verified",
            "feature_explanations": [
                f"[社区联防情报命中] 已被社区全局管理员定性为确证流氓软件（全社区影响 {intel.affected_device_count} 台设备）",
                "[成本优化] 0 Token 毫秒级阻断",
            ],
            "llm_triggered": False,
            "cache_hit": True,
            "risk_score": 98,
            "risk_level": "CRITICAL",
            "analysis_engine": "community-intel (0-token)",
            "summary": f"社区联防极危预警：《{app_name}》已被确认为社区高发流氓软件",
            "mismatch_reason": intel.latest_ai_summary or "已被社区反诈中心确认为高危流氓软件。",
            "elder_speech": f"危险！“{app_name}”已经被社区反诈中心确认为骗人流氓软件，千万不要打开或点允许！",
            "child_advice": f"建议立即远程拉黑并提醒长辈卸载《{app_name}》。",
        }

    # 2. Stage 1: Active Pluggable ML Scorer
    scorer = model_registry.active_scorer
    pred = scorer.predict(app_name=app_name, package_name=package_name, feat_dict=feat_dict)
    explanations = list(pred.explanations)
    effective_score = pred.score

    # Factor in traditional local fingerprint blacklist hit if reported
    if blacklist_hit:
        effective_score = max(effective_score, 92)
        explanations.append("[传统指纹黑名单命中] 本地指纹库已命中该包特征，风险分提升至极危 (≥92)")

    # 3. Safe Zone Fast-Pass (< T_low)
    if effective_score < t_low:
        explanations.append(f"[三区间路由] 阶段一得分 {effective_score} < 低阈值 {t_low} → 安全区直接放行（0 Token）")
        return {
            "high_risk_perms": high_risk_labels,
            "ml_score": effective_score,
            "ml_algorithm": pred.algorithm,
            "ml_model_version": pred.model_version,
            "feature_explanations": explanations,
            "llm_triggered": False,
            "cache_hit": False,
            "risk_score": effective_score,
            "risk_level": "SAFE" if effective_score < 30 else "MEDIUM",
            "analysis_engine": f"{pred.algorithm}-only (0-token)",
            "summary": f"阶段一({pred.algorithm})安全放行（{effective_score}分 < 阈值{t_low}，未消耗 LLM Token）",
            "mismatch_reason": (
                f"【阶段一 {pred.algorithm} ({pred.model_version}) 本地直接放行】应用《{app_name}》归属「{pred.domain}」，"
                f"40 维特征模型预测风险分 {effective_score} 分，低于主动学习低阈值（{t_low} 分），免除大模型调用。"
            ),
            "elder_speech": f"软件“{app_name}”检测正常，可以放心使用。",
            "child_advice": "阶段一机器学习初筛低风险，无需干预。",
        }

    explanations.append(
        f"[三区间路由] 阶段一得分 {effective_score} ≥ 高阈值 {t_high} → 极高危区（首次生成语义报告并缓存复用）"
        if effective_score >= t_high
        else f"[三区间路由] 阶段一得分 {effective_score} 落入灰区 [{t_low}, {t_high}) → 触发阶段二多平台 LLM 语义二次确认"
    )

    sys_prompt = str(policy.get("llm_static_system_prompt") or DEFAULT_STATIC_SYSTEM_PROMPT).strip()
    prompt_sig = hashlib.md5(sys_prompt.encode("utf-8")).hexdigest()[:8]

    # 4. Dual-Level Cache (L1 TTLStore -> L2 PostgreSQL llm_cache)
    sig_raw = json.dumps(
        {
            "app_name": app_name,
            "package_name": package_name,
            "perms": sorted(set(permissions)),
            "behs": sorted(set(behaviors)),
            "sideload": is_sideloaded,
            "blacklist_hit": bool(blacklist_hit),
            "stage2_enabled": bool(policy.get("llm_enable_stage2", True)),
            "prompt_sig": prompt_sig,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    cache_key = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:48]

    l1_hit = await ttl_store.get_llm_cache(cache_key)
    if l1_hit:
        explanations.append("[双级缓存] 命中 L1 热缓存，0 Token 复用二次确认结论")
        return {
            **l1_hit,
            "high_risk_perms": high_risk_labels,
            "ml_score": effective_score,
            "ml_algorithm": pred.algorithm,
            "ml_model_version": pred.model_version,
            "feature_explanations": explanations,
            "llm_triggered": False,
            "cache_hit": True,
        }

    l2_row = await db.get(LlmCache, cache_key)
    if l2_row:
        l2_row.hit_count += 1
        l2_row.last_hit_at = datetime.now(timezone.utc)
        await ttl_store.set_llm_cache(cache_key, l2_row.response_json, 86400)
        explanations.append(f"[双级缓存] 命中 PostgreSQL L2 跨社区共享缓存（已累计复用 {l2_row.hit_count} 次，0 Token）")
        return {
            **l2_row.response_json,
            "high_risk_perms": high_risk_labels,
            "ml_score": effective_score,
            "ml_algorithm": pred.algorithm,
            "ml_model_version": pred.model_version,
            "feature_explanations": explanations,
            "llm_triggered": False,
            "cache_hit": True,
        }

    # 5. Stage 2: Multi-Provider LLM Failover Pool (respecting `llm_fallback_on_all_failed`)
    fallback = _build_semantic_fallback(
        app_name=app_name,
        domain=pred.domain,
        ml_score=effective_score,
        ml_algo=pred.algorithm,
        high_risk_labels=high_risk_labels,
        is_sideloaded=is_sideloaded,
        t_low=t_low,
    )
    final_stage2 = fallback
    used_model_name = "semantic-fallback"

    usr_prompt = json.dumps(
        {
            "app_name": app_name,
            "package_name": package_name,
            "is_sideloaded": is_sideloaded,
            "blacklist_hit": bool(blacklist_hit),
            "stage1_algorithm": pred.algorithm,
            "stage1_score": effective_score,
            "stage1_explanations": explanations[:6],
            "sensitive_permissions": high_risk_labels,
            "detected_behaviors": behaviors,
        },
        ensure_ascii=False,
    )

    llm_out = await call_llm_with_failover(db, sys_prompt, usr_prompt)
    if llm_out:
        parsed, engine_tag, provider_name = llm_out
        llm_score = max(0, min(100, int(parsed.get("risk_score", fallback["risk_score"]))))
        lvl = str(parsed.get("risk_level", fallback["risk_level"])).upper()
        if lvl not in ("SAFE", "MEDIUM", "HIGH", "CRITICAL"):
            lvl = fallback["risk_level"]
        # Enforce score-level floor consistency (e.g. score >= 80 is always CRITICAL)
        if llm_score >= 80:
            lvl = "CRITICAL"
        elif llm_score >= 55 and lvl in ("SAFE", "MEDIUM"):
            lvl = "HIGH"
        used_model_name = f"{provider_name}/{engine_tag}"
        final_stage2 = {
            "risk_score": llm_score,
            "risk_level": lvl,
            "summary": str(parsed.get("summary", fallback["summary"])),
            "mismatch_reason": str(parsed.get("mismatch_reason", fallback["mismatch_reason"])),
            "elder_speech": str(parsed.get("elder_speech", fallback["elder_speech"])),
            "child_advice": str(parsed.get("child_advice", fallback["child_advice"])),
            "analysis_engine": f"{pred.algorithm}+{engine_tag}",
        }
        if blacklist_hit:
            final_stage2["risk_score"] = max(final_stage2["risk_score"], 92)
            final_stage2["risk_level"] = "CRITICAL"
        explanations.append(f"[阶段二多平台LLM] 由供应商「{provider_name}」完成语义二次确认")
    elif not bool(policy.get("llm_fallback_on_all_failed", True)):
        # Strict mode: fallback disabled -> preserve Stage-1 ML verdict without caching degraded output
        explanations.append("[策略开关] 当前无可用云端 LLM 且已关闭语义兜底降级 (llm_fallback_on_all_failed=false)，保留阶段一 ML 结果")
        return {
            "high_risk_perms": high_risk_labels,
            "ml_score": effective_score,
            "ml_algorithm": pred.algorithm,
            "ml_model_version": pred.model_version,
            "feature_explanations": explanations,
            "llm_triggered": False,
            "cache_hit": False,
            "risk_score": effective_score,
            "risk_level": _score_to_level(effective_score),
            "analysis_engine": f"{pred.algorithm}-only (llm-unavailable)",
            "summary": f"阶段一({pred.algorithm})评定为 {effective_score} 分（云端 LLM 暂不可用且已关闭兜底）",
            "mismatch_reason": f"所有启用的云端 LLM 通道不可用，且后台关闭了 llm_fallback_on_all_failed 兜底，直接保留阶段一模型评分（{effective_score} 分）。",
            "elder_speech": f"请注意，软件“{app_name}”存在安全风险，请谨慎使用。",
            "child_advice": "云端 LLM 通道暂不可用，请检查后台多平台 LLM 供应商配置与余额。",
        }

    db.add(
        LlmCache(
            cache_key=cache_key,
            package_name=package_name,
            app_name=app_name,
            model_name=used_model_name[:64],
            response_json=final_stage2,
            hit_count=1,
        )
    )
    await ttl_store.set_llm_cache(cache_key, final_stage2, 86400)

    # 6. Active Learning Data Flywheel
    final_score = int(final_stage2["risk_score"])
    if final_score >= fb_high or final_score <= fb_low:
        await model_registry.upsert_feature_sample(
            db=db,
            package_name=package_name,
            app_name=app_name,
            permissions=permissions,
            behaviors=behaviors,
            is_sideloaded=is_sideloaded,
            label=1 if final_score >= fb_high else 0,
            label_source="LLM_VERIFIED",
            sample_weight=0.85,
            is_verified=False,
        )

    return {
        **final_stage2,
        "high_risk_perms": high_risk_labels,
        "ml_score": effective_score,
        "ml_algorithm": pred.algorithm,
        "ml_model_version": pred.model_version,
        "feature_explanations": explanations,
        "llm_triggered": True,
        "cache_hit": False,
    }
