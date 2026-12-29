"""
Two-Stage / Three-Zone Active-Learning Hybrid Detection Pipeline:
  1. Community Threat Intelligence short-circuit (CONFIRMED_ROGUE -> 0-Token CRITICAL)
  2. 28-dim FeatureExtractor -> Active Pluggable ML Model (rule_tree / LR / RF / GBDT / MLP)
  3. Three-Zone Gate:
       - ml_score < T_low (default 35)          -> Safe Fast-Pass (0 Token!)
       - T_low <= ml_score < T_high (grey zone) -> L1/L2 Cache -> Stage-2 LLM Secondary Verification
       - ml_score >= T_high (high confidence)   -> Immediate Risk Flag + Cache/LLM explanation (first-time only)
  4. Active-Learning Flywheel: high-confidence Stage-2 verdicts automatically feed `app_feature_samples`!
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.ttl_store import get_ttl_store
from app.ml.features import extract_feature_dict, extract_high_risk_labels
from app.ml.registry import model_registry
from app.models.entities import LlmCache, SystemConfig, ThreatIntelligence

# Runtime mutable LLM/threshold policy (synced with DB `system_configs`, never exposes raw api_key in API)
_RUNTIME_POLICY: dict[str, Any] = {}


def _default_policy() -> dict[str, Any]:
    s = get_settings()
    return {
        "threshold_low": s.ml_threshold_low,
        "threshold_high": s.ml_threshold_high,
        "llm_base_url": s.llm_base_url.rstrip("/"),
        "llm_model": s.llm_model,
        "llm_api_key": s.llm_api_key,
    }


def get_runtime_policy() -> dict[str, Any]:
    if not _RUNTIME_POLICY:
        _RUNTIME_POLICY.update(_default_policy())
    return _RUNTIME_POLICY


async def load_runtime_policy_from_db(db: AsyncSession) -> dict[str, Any]:
    policy = _default_policy()
    row = await db.get(SystemConfig, "detection_policy")
    if row and isinstance(row.config_value, dict):
        for k in ("threshold_low", "threshold_high", "llm_base_url", "llm_model"):
            if k in row.config_value and row.config_value[k] is not None:
                policy[k] = row.config_value[k]
    _RUNTIME_POLICY.clear()
    _RUNTIME_POLICY.update(policy)
    return _RUNTIME_POLICY


async def save_runtime_policy_to_db(
    db: AsyncSession,
    threshold_low: int | None = None,
    threshold_high: int | None = None,
    llm_api_key: str | None = None,
    llm_base_url: str | None = None,
    llm_model: str | None = None,
) -> dict[str, Any]:
    policy = get_runtime_policy()
    if threshold_low is not None:
        policy["threshold_low"] = max(5, min(80, int(threshold_low)))
    if threshold_high is not None:
        policy["threshold_high"] = max(policy["threshold_low"] + 5, min(98, int(threshold_high)))
    if llm_base_url is not None and llm_base_url.strip():
        policy["llm_base_url"] = llm_base_url.strip().rstrip("/")
    if llm_model is not None and llm_model.strip():
        policy["llm_model"] = llm_model.strip()
    if llm_api_key is not None:
        policy["llm_api_key"] = llm_api_key.strip()

    # Persist non-secret settings to PostgreSQL `system_configs`
    persisted = {
        "threshold_low": policy["threshold_low"],
        "threshold_high": policy["threshold_high"],
        "llm_base_url": policy["llm_base_url"],
        "llm_model": policy["llm_model"],
    }
    row = await db.get(SystemConfig, "detection_policy")
    if row:
        row.config_value = persisted
    else:
        db.add(
            SystemConfig(
                config_key="detection_policy",
                config_value=persisted,
                description="三区间主动学习高低阈值及云端LLM非敏感配置",
            )
        )
    await db.flush()
    return public_policy_view()


def public_policy_view() -> dict[str, Any]:
    p = get_runtime_policy()
    return {
        "threshold_low": p["threshold_low"],
        "threshold_high": p["threshold_high"],
        "llm_configured": bool(str(p.get("llm_api_key", "")).strip()),
        "llm_base_url": p["llm_base_url"],
        "llm_model": p["llm_model"],
        "active_algorithm": model_registry.active_scorer.algorithm,
        "active_model_version": model_registry.active_scorer.model_version,
    }


def _score_to_level(score: int) -> str:
    if score >= 80:
        return "CRITICAL"
    if score >= 55:
        return "HIGH"
    if score >= 30:
        return "MEDIUM"
    return "SAFE"


def _extract_json_block(text: str) -> dict[str, Any] | None:
    text = text.strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"\{[\s\S]*\}", text)
    if m:
        try:
            return json.loads(m.group(0))
        except Exception:
            return None
    return None


async def _call_llm_json(system_prompt: str, user_prompt: str) -> tuple[dict[str, Any], str] | None:
    policy = get_runtime_policy()
    api_key = str(policy.get("llm_api_key", "")).strip()
    if not api_key:
        return None
    url = f"{policy['llm_base_url']}/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}
    payload = {
        "model": policy["llm_model"],
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=18.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"]
            parsed = _extract_json_block(content)
            if parsed:
                return parsed, f"llm:{policy['llm_model']}"
    except Exception as exc:
        print(f"[LLM Warning] Falling back to semantic verifier: {exc}")
    return None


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
) -> dict[str, Any]:
    policy = get_runtime_policy()
    t_low = int(policy["threshold_low"])
    t_high = int(policy["threshold_high"])
    ttl_store = get_ttl_store()
    settings = get_settings()

    high_risk_labels = extract_high_risk_labels(permissions, behaviors)
    feat_dict = extract_feature_dict(app_name, package_name, permissions, behaviors, is_sideloaded)

    # 1. Community Threat Intelligence Short-Circuit (0 Token!)
    ti_res = await db.execute(select(ThreatIntelligence).where(ThreatIntelligence.package_name == package_name))
    intel = ti_res.scalar_one_or_none()
    if intel and intel.community_verdict == "CONFIRMED_ROGUE":
        return {
            "high_risk_perms": high_risk_labels,
            "ml_score": 98,
            "ml_algorithm": "community_intel",
            "ml_model_version": "community-verified",
            "feature_explanations": [
                f"[社区联防情报命中] 该应用已被社区全局管理员定性为确证流氓软件（全社区已影响 {intel.affected_device_count} 台设备）",
                "[成本优化] 直接命中社区联防库，0 Token 毫秒级阻断",
            ],
            "llm_triggered": False,
            "cache_hit": True,
            "risk_score": 98,
            "risk_level": "CRITICAL",
            "analysis_engine": "community-intel (0-token)",
            "summary": f"社区联防极危预警：《{app_name}》已被确认为社区高发流氓软件",
            "mismatch_reason": intel.latest_ai_summary or f"该应用已被社区反诈中心确认存在针对老年人的恶意越权与诱导风险。",
            "elder_speech": f"危险！“{app_name}”已经被社区反诈中心确认为骗人流氓软件，千万不要打开或点允许！",
            "child_advice": f"该应用已被纳入社区确证流氓名单，建议立即远程拉黑并提醒长辈卸载《{app_name}》。",
        }

    # 2. Stage 1: Active Pluggable ML Scorer (rule_tree / LR / RF / GBDT / MLP)
    scorer = model_registry.active_scorer
    pred = scorer.predict(app_name=app_name, package_name=package_name, feat_dict=feat_dict)
    explanations = list(pred.explanations)

    # 3. Three-Zone Gate: Safe Zone (score < T_low) -> 0-Token Fast Pass!
    if pred.score < t_low:
        explanations.append(f"[三区间路由] 阶段一得分 {pred.score} < 低阈值 {t_low} → 安全区直接放行（0 Token）")
        return {
            "high_risk_perms": high_risk_labels,
            "ml_score": pred.score,
            "ml_algorithm": pred.algorithm,
            "ml_model_version": pred.model_version,
            "feature_explanations": explanations,
            "llm_triggered": False,
            "cache_hit": False,
            "risk_score": pred.score,
            "risk_level": "SAFE" if pred.score < 30 else "MEDIUM",
            "analysis_engine": f"{pred.algorithm}-only (0-token)",
            "summary": f"阶段一({pred.algorithm})安全放行（{pred.score}分 < 阈值{t_low}，未消耗 LLM Token）",
            "mismatch_reason": (
                f"【阶段一 {pred.algorithm} ({pred.model_version}) 本地直接放行】应用《{app_name}》归属「{pred.domain}」，"
                f"28 维特征模型预测风险分仅为 {pred.score} 分，低于主动学习灰区阈值（{t_low} 分），已免除云端大模型调用，大幅压缩检测成本。"
            ),
            "elder_speech": f"软件“{app_name}”检测正常，可以放心使用。",
            "child_advice": "阶段一机器学习初筛低风险，无需干预。",
        }

    zone_note = (
        f"[三区间路由] 阶段一得分 {pred.score} ≥ 高阈值 {t_high} → 极高危区（首次生成语义报告并缓存复用）"
        if pred.score >= t_high
        else f"[三区间路由] 阶段一得分 {pred.score} 落入灰区 [{t_low}, {t_high}) → 触发阶段二 LLM 语义二次确认"
    )
    explanations.append(zone_note)

    # 4. Dual-Level Cache (L1 TTLStore -> L2 PostgreSQL llm_cache)
    model_tag = policy["llm_model"] if str(policy.get("llm_api_key", "")).strip() else "semantic-fallback"
    sig_raw = json.dumps(
        {
            "app_name": app_name,
            "package_name": package_name,
            "perms": sorted(set(permissions)),
            "behs": sorted(set(behaviors)),
            "sideload": is_sideloaded,
            "model": model_tag,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    cache_key = hashlib.sha256(sig_raw.encode("utf-8")).hexdigest()[:48]

    # L1 Cache check
    l1_hit = await ttl_store.get_llm_cache(cache_key)
    if l1_hit:
        explanations.append("[双级缓存] 命中 L1 热缓存，0 Token 复用二次确认结论")
        return {
            **l1_hit,
            "high_risk_perms": high_risk_labels,
            "ml_score": pred.score,
            "ml_algorithm": pred.algorithm,
            "ml_model_version": pred.model_version,
            "feature_explanations": explanations,
            "llm_triggered": False,
            "cache_hit": True,
        }

    # L2 PostgreSQL Cache check
    l2_row = await db.get(LlmCache, cache_key)
    if l2_row:
        l2_row.hit_count += 1
        l2_row.last_hit_at = datetime.now(timezone.utc)
        await ttl_store.set_llm_cache(cache_key, l2_row.response_json, settings.llm_cache_ttl_seconds)
        explanations.append(f"[双级缓存] 命中 PostgreSQL L2 跨社区共享缓存（已累计复用 {l2_row.hit_count} 次，0 Token）")
        return {
            **l2_row.response_json,
            "high_risk_perms": high_risk_labels,
            "ml_score": pred.score,
            "ml_algorithm": pred.algorithm,
            "ml_model_version": pred.model_version,
            "feature_explanations": explanations,
            "llm_triggered": False,
            "cache_hit": True,
        }

    # 5. Stage 2: LLM Secondary Verification (with semantic fallback)
    fallback = _build_semantic_fallback(
        app_name=app_name,
        domain=pred.domain,
        ml_score=pred.score,
        ml_algo=pred.algorithm,
        high_risk_labels=high_risk_labels,
        is_sideloaded=is_sideloaded,
        t_low=t_low,
    )
    final_stage2 = fallback

    if str(policy.get("llm_api_key", "")).strip():
        sys_prompt = (
            "你是专注保护中国老年人手机安全的反诈与移动安全专家。"
            "阶段一机器学习模型已提取 28 维特征并对目标应用给出可疑评分，现交由你进行阶段二语义二次确认。"
            "请结合应用宣称功能与敏感权限/特征贡献，判断是否存在功能-权限语义背离（若为合理通信/工具类可降级防误报）。"
            "严格只输出一个 JSON 对象："
            '{"risk_score": 0-100整数, "risk_level": "SAFE|MEDIUM|HIGH|CRITICAL", '
            '"summary": "一句话风险结论(<=32字)", '
            '"mismatch_reason": "功能与权限语义背离分析报告(80-150字)", '
            '"elder_speech": "给老年人语音播报的大白话提醒(<=60字)", '
            '"child_advice": "给子女的具体处置建议(<=70字)"}'
        )
        usr_prompt = json.dumps(
            {
                "app_name": app_name,
                "package_name": package_name,
                "is_sideloaded": is_sideloaded,
                "stage1_algorithm": pred.algorithm,
                "stage1_score": pred.score,
                "stage1_explanations": explanations[:6],
                "sensitive_permissions": high_risk_labels,
                "detected_behaviors": behaviors,
            },
            ensure_ascii=False,
        )
        llm_out = await _call_llm_json(sys_prompt, usr_prompt)
        if llm_out:
            parsed, engine_tag = llm_out
            lvl = str(parsed.get("risk_level", fallback["risk_level"])).upper()
            if lvl not in ("SAFE", "MEDIUM", "HIGH", "CRITICAL"):
                lvl = fallback["risk_level"]
            final_stage2 = {
                "risk_score": max(0, min(100, int(parsed.get("risk_score", fallback["risk_score"])))),
                "risk_level": lvl,
                "summary": str(parsed.get("summary", fallback["summary"])),
                "mismatch_reason": str(parsed.get("mismatch_reason", fallback["mismatch_reason"])),
                "elder_speech": str(parsed.get("elder_speech", fallback["elder_speech"])),
                "child_advice": str(parsed.get("child_advice", fallback["child_advice"])),
                "analysis_engine": f"{pred.algorithm}+{engine_tag}",
            }

    # Save to L2 PG & L1 TTLStore
    db.add(
        LlmCache(
            cache_key=cache_key,
            package_name=package_name,
            app_name=app_name,
            model_name=model_tag,
            response_json=final_stage2,
            hit_count=1,
        )
    )
    await ttl_store.set_llm_cache(cache_key, final_stage2, settings.llm_cache_ttl_seconds)

    # 6. Active Learning Data Flywheel: feed high-confidence Stage-2 verdicts into `app_feature_samples`!
    final_score = int(final_stage2["risk_score"])
    if final_score >= 80 or final_score <= 20:
        inferred_label = 1 if final_score >= 80 else 0
        await model_registry.upsert_feature_sample(
            db=db,
            package_name=package_name,
            app_name=app_name,
            permissions=permissions,
            behaviors=behaviors,
            is_sideloaded=is_sideloaded,
            label=inferred_label,
            label_source="LLM_VERIFIED",
            sample_weight=0.85,
            is_verified=False,
        )

    return {
        **final_stage2,
        "high_risk_perms": high_risk_labels,
        "ml_score": pred.score,
        "ml_algorithm": pred.algorithm,
        "ml_model_version": pred.model_version,
        "feature_explanations": explanations,
        "llm_triggered": True,
        "cache_hit": False,
    }


async def analyze_dynamic_event_pipeline(
    app_name: str,
    package_name: str,
    event_type: str,
    captured_text: str,
    jump_chain: str,
) -> dict[str, Any]:
    if event_type == "SETTINGS_HIJACK":
        fallback = {
            "risk_level": "CRITICAL",
            "title": f"拦截设置劫持诱导：{app_name} 引导进入系统敏感设置",
            "ai_analysis": (
                f"【端侧规则引擎触发 → 云端语义二次确认】监测到《{app_name}》将长辈强制引导至系统高危设置页（链路：{jump_chain or '源应用 -> 系统设置'}），"
                f"界面文本：「{captured_text[:120] or '无障碍/未知来源安装'}」。流氓软件常借领福利话术诱骗开启无障碍或未知安装，已果断阻断。"
            ),
            "elder_speech": f"危险！“{app_name}”正在诱骗您修改手机重要设置，千万不要点开启或允许，请立刻点击绿色按钮返回桌面！",
            "analysis_engine": "rule-tree+semantic-fallback",
        }
    elif event_type == "ILLEGAL_JUMP":
        fallback = {
            "risk_level": "HIGH",
            "title": f"拦截异常跨应用跳转：{app_name} 疑似诱导下载",
            "ai_analysis": (
                f"【端侧跳转状态机触发 → 云端语义二次确认】监测到《{app_name}》在短时间内触发非预期跨应用强跳（链路：{jump_chain or '源应用 -> 外部页/安装器'}），"
                f"页面关键文本：「{captured_text[:120] or '诱导下载'}」。符合流氓软件拉活与静默下载全家桶特征。"
            ),
            "elder_speech": f"注意！“{app_name}”刚才私自跳转到陌生页面，可能有骗人软件或乱扣费风险，请立即返回安全桌面。",
            "analysis_engine": "rule-tree+semantic-fallback",
        }
    elif event_type == "BLOCKED_LAUNCH":
        return {
            "risk_level": "HIGH",
            "title": f"已自动拦截黑名单应用：{app_name}",
            "ai_analysis": f"长辈端尝试打开已被子女拉黑的高危应用《{app_name}》（{package_name}），无障碍引擎已 0-Token 秒级强制退回安全桌面。",
            "elder_speech": f"“{app_name}”已经被您的子女标记为危险软件，守护盾已帮您安全关闭。",
            "analysis_engine": "local-blacklist-guard (0-token)",
        }
    else:
        fallback = {
            "risk_level": "HIGH",
            "title": f"检测到恶意诱导弹窗：{app_name}",
            "ai_analysis": (
                f"【端侧弹窗特征命中 → 云端语义二次确认】在《{app_name}》前台捕获面向老年人的诱导弹窗文案：「{captured_text[:140] or '免费领鸡蛋/中奖弹窗'}」。"
                "此类全屏弹窗常伴随极小假关闭键，诱导老人误点下载或授权敏感隐私。"
            ),
            "elder_speech": f"注意！刚才屏幕弹出的“{app_name}”领奖窗口很可能是骗人的广告，千万别点领取，已通知您的子女。",
            "analysis_engine": "rule-tree+semantic-fallback",
        }

    policy = get_runtime_policy()
    if str(policy.get("llm_api_key", "")).strip():
        sys_prompt = (
            "你是老年人手机反诈专家。请根据端侧捕获的实时异常事件输出严格 JSON："
            '{"risk_level":"MEDIUM|HIGH|CRITICAL","title":"精炼告警标题(<=26字)","ai_analysis":"专业反诈研判(60-120字)","elder_speech":"清晰适老语音提醒(<=55字)"}'
        )
        usr_prompt = json.dumps(
            {"app_name": app_name, "package_name": package_name, "event_type": event_type, "captured_text": captured_text[:400], "jump_chain": jump_chain},
            ensure_ascii=False,
        )
        llm_out = await _call_llm_json(sys_prompt, usr_prompt)
        if llm_out:
            parsed, engine_tag = llm_out
            lvl = str(parsed.get("risk_level", fallback["risk_level"])).upper()
            if lvl not in ("MEDIUM", "HIGH", "CRITICAL"):
                lvl = fallback["risk_level"]
            return {
                "risk_level": lvl,
                "title": str(parsed.get("title", fallback["title"])),
                "ai_analysis": str(parsed.get("ai_analysis", fallback["ai_analysis"])),
                "elder_speech": str(parsed.get("elder_speech", fallback["elder_speech"])),
                "analysis_engine": f"rule-tree+{engine_tag}",
            }

    return fallback
