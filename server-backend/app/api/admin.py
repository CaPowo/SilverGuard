"""Global Admin Namespace (/api/v1/admin/*): Community Intelligence, Multi-Provider LLM Pool & Dynamic Configs."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import decrypt_secret, encrypt_secret
from app.core.db import get_db
from app.core.responses import ApiError, ok_response, paginate_dict
from app.core.security import require_admin
from app.core.ttl_store import get_ttl_store
from app.ml.registry import model_registry
from app.models.entities import (
    AdminAuditLog,
    AppAudit,
    Community,
    ElderDevice,
    LlmProvider,
    SecurityEvent,
    ThreatIntelligence,
    User,
)
from app.schemas.admin import (
    CommunityCreateReq,
    DynamicConfigUpdateReq,
    LlmFetchModelsReq,
    LlmPromptTestReq,
    LlmProviderCreateReq,
    LlmProviderUpdateReq,
    ThreatVerdictReq,
    serialize_threat,
)
from app.schemas.device import serialize_device, serialize_event
from app.services.intelligence import build_admin_intelligence_overview
from app.services.llm_gateway import (
    fetch_provider_models,
    serialize_llm_provider,
    test_prompt_against_pool,
    test_provider_connectivity,
)
from app.services.policy_store import (
    DEFAULT_DYNAMIC_SYSTEM_PROMPT,
    DEFAULT_STATIC_SYSTEM_PROMPT,
    get_policy,
    update_policy_in_db,
)

router = APIRouter(prefix="/api/v1/admin", tags=["Global Admin · Intelligence, LLM Pool & Config"])


# ---------- Communities ----------
@router.post("/communities", status_code=status.HTTP_201_CREATED)
async def create_community(
    req: CommunityCreateReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    exists = (await db.execute(select(Community).where(Community.code == req.code.strip()))).scalar_one_or_none()
    if exists:
        raise ApiError(400, "BAD_REQUEST", f"社区编码 {req.code} 已存在")

    comm = Community(code=req.code.strip(), name=req.name.strip(), city=req.city.strip(), district=req.district.strip())
    db.add(comm)
    await db.flush()
    db.add(
        AdminAuditLog(
            admin_user_id=admin.id,
            action="CREATE_COMMUNITY",
            target_type="communities",
            target_id=str(comm.id),
            before_state={},
            after_state={"code": comm.code, "name": comm.name},
        )
    )
    await db.flush()
    return ok_response(
        {"community": {"id": comm.id, "code": comm.code, "name": comm.name, "city": comm.city, "district": comm.district}}
    )


# ---------- Global Threat Intelligence ----------
@router.get("/intelligence/overview")
async def get_global_intelligence_overview(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    data = await build_admin_intelligence_overview(db)
    return ok_response(
        {
            "platform_metrics": data["platform_metrics"],
            "cost_funnel_metrics": data["cost_funnel_metrics"],
            "event_type_breakdown": data["event_type_breakdown"],
            "top_threats": [serialize_threat(t) for t in data["top_threats"]],
            "recent_high_risk_events": [serialize_event(e) for e in data["recent_high_risk_events"]],
        }
    )


@router.get("/intelligence/threats")
async def list_community_threats(
    verdict: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    base = select(ThreatIntelligence)
    cnt_q = select(func.count(ThreatIntelligence.id))
    if verdict:
        base = base.where(ThreatIntelligence.community_verdict == verdict)
        cnt_q = cnt_q.where(ThreatIntelligence.community_verdict == verdict)

    total = int((await db.execute(cnt_q)).scalar() or 0)
    rows = list(
        (
            await db.execute(
                base.order_by(
                    ThreatIntelligence.affected_device_count.desc(),
                    ThreatIntelligence.total_event_count.desc(),
                )
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )
    return ok_response(paginate_dict([serialize_threat(t) for t in rows], page, page_size, total))


@router.patch("/intelligence/threats/{package_name}")
async def update_community_threat_verdict(
    package_name: str,
    req: ThreatVerdictReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    intel = (
        await db.execute(select(ThreatIntelligence).where(ThreatIntelligence.package_name == package_name))
    ).scalar_one_or_none()
    if not intel:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "威胁情报库中未找到该包名")

    old_verdict = intel.community_verdict
    intel.community_verdict = req.community_verdict
    intel.verified_by = admin.id
    if req.note.strip():
        intel.latest_ai_summary = req.note.strip()

    if req.community_verdict in ("CONFIRMED_ROGUE", "FALSE_POSITIVE"):
        latest_audit = (
            await db.execute(
                select(AppAudit)
                .where(AppAudit.package_name == package_name)
                .order_by(AppAudit.updated_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if latest_audit:
            await model_registry.upsert_feature_sample(
                db=db,
                package_name=latest_audit.package_name,
                app_name=latest_audit.app_name,
                permissions=list(latest_audit.permissions or []),
                behaviors=list(latest_audit.sensitive_behaviors or []),
                is_sideloaded=bool(latest_audit.is_sideloaded),
                label=1 if req.community_verdict == "CONFIRMED_ROGUE" else 0,
                label_source="ADMIN_CONFIRMED",
                sample_weight=1.00,
                is_verified=True,
            )

    db.add(
        AdminAuditLog(
            admin_user_id=admin.id,
            action="VERDICT_THREAT",
            target_type="threat_intelligence",
            target_id=package_name,
            before_state={"community_verdict": old_verdict},
            after_state={"community_verdict": req.community_verdict, "note": req.note},
        )
    )
    await db.flush()
    return ok_response({"threat": serialize_threat(intel)})


# ---------- Multi-Provider LLM Failover Pool ----------
@router.get("/llm-providers")
async def list_llm_providers(
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    rows = list(
        (await db.execute(select(LlmProvider).order_by(LlmProvider.priority.asc(), LlmProvider.id.asc()))).scalars().all()
    )
    return ok_response({"items": [serialize_llm_provider(p) for p in rows]})


@router.post("/llm-providers", status_code=status.HTTP_201_CREATED)
async def create_llm_provider(
    req: LlmProviderCreateReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    exists = (await db.execute(select(LlmProvider).where(LlmProvider.name == req.name.strip()))).scalar_one_or_none()
    if exists:
        raise ApiError(400, "BAD_REQUEST", f"供应商名称「{req.name}」已存在")

    provider = LlmProvider(
        name=req.name.strip(),
        provider_type=req.provider_type,
        base_url=req.base_url.strip().rstrip("/"),
        model_name=req.model_name.strip(),
        api_key_encrypted=encrypt_secret(req.api_key),
        priority=req.priority,
        timeout_seconds=req.timeout_seconds,
        daily_token_limit=req.daily_token_limit,
        is_enabled=req.is_enabled,
    )
    db.add(provider)
    await db.flush()

    db.add(
        AdminAuditLog(
            admin_user_id=admin.id,
            action="CREATE_LLM_PROVIDER",
            target_type="llm_providers",
            target_id=str(provider.id),
            before_state={},
            after_state={"name": provider.name, "model_name": provider.model_name, "priority": provider.priority},
        )
    )
    await db.flush()
    return ok_response({"provider": serialize_llm_provider(provider)})


@router.post("/llm-providers/fetch-models")
async def fetch_llm_provider_models(
    req: LlmFetchModelsReq,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    api_key = req.api_key.strip()
    if not api_key and req.provider_id is not None:
        existing = await db.get(LlmProvider, req.provider_id)
        if existing:
            api_key = decrypt_secret(existing.api_key_encrypted)
    res = await fetch_provider_models(
        base_url=req.base_url,
        api_key=api_key,
        provider_type=req.provider_type,
        timeout_seconds=req.timeout_seconds,
    )
    return ok_response(res)


@router.get("/llm-prompts/defaults")
async def get_llm_prompt_defaults(_admin: User = Depends(require_admin)) -> dict[str, Any]:
    return ok_response(
        {
            "static": {
                "default_system_prompt": DEFAULT_STATIC_SYSTEM_PROMPT,
                "sample_input": {
                    "app_name": "手机清理垃圾大师",
                    "package_name": "com.keep.mobile",
                    "is_sideloaded": True,
                    "blacklist_hit": False,
                    "stage1_algorithm": "random_forest",
                    "stage1_score": 76,
                    "stage1_explanations": [
                        "[现代高危护栏] 清理工具类却申请悬浮窗/未知来源安装/后台自启",
                        "[语义背离] 宣称工具功能与多项高危敏感权限显著冲突",
                    ],
                    "sensitive_permissions": ["悬浮窗权限", "请求安装未知应用", "开机自启动", "读取手机状态"],
                    "detected_behaviors": ["开机自启广播"],
                },
                "output_schema": {
                    "risk_score": "0-100 整数（最终风险分）",
                    "risk_level": "SAFE | MEDIUM | HIGH | CRITICAL",
                    "summary": "一句话风险结论（≤32字）",
                    "mismatch_reason": "功能与权限语义背离分析报告（80-150字）",
                    "elder_speech": "给老年人语音播报的大白话提醒（≤60字）",
                    "child_advice": "给子女的具体处置建议（≤70字）",
                },
            },
            "dynamic": {
                "default_system_prompt": DEFAULT_DYNAMIC_SYSTEM_PROMPT,
                "sample_input": {
                    "app_name": "免费领鸡蛋",
                    "package_name": "edu.hdu.demo.freeeggs",
                    "event_type": "AD_POPUP",
                    "visible_text": "恭喜中大奖！免费领30枚土鸡蛋 88元现金红包 立即领取 跳过(9s)",
                    "jump_chain": "edu.hdu.demo.freeeggs -> com.android.packageinstaller",
                },
                "output_schema": {
                    "risk_level": "MEDIUM | HIGH | CRITICAL",
                    "title": "精炼告警标题（≤26字）",
                    "ai_analysis": "专业反诈研判（60-120字）",
                    "elder_speech": "清晰温和适老语音提醒（≤55字）",
                },
            },
            "default_temperature": 0.2,
            "default_force_json_object": False,
        }
    )


@router.post("/llm-providers/test-prompt")
async def test_llm_prompt(
    req: LlmPromptTestReq,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    res = await test_prompt_against_pool(
        db=db,
        scene=req.scene,
        system_prompt=req.system_prompt,
        sample_input=req.sample_input,
        provider_id=req.provider_id,
        temperature=req.temperature,
        force_json_object=req.force_json_object,
    )
    return ok_response(res)


@router.patch("/llm-providers/{provider_id}")
async def update_llm_provider(
    provider_id: int,
    req: LlmProviderUpdateReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    provider = await db.get(LlmProvider, provider_id)
    if not provider:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "大模型供应商不存在")

    before = {"name": provider.name, "model_name": provider.model_name, "priority": provider.priority, "is_enabled": provider.is_enabled}
    if req.name is not None:
        provider.name = req.name.strip()
    if req.provider_type is not None:
        provider.provider_type = req.provider_type
    if req.base_url is not None:
        provider.base_url = req.base_url.strip().rstrip("/")
    if req.model_name is not None:
        provider.model_name = req.model_name.strip()
    if req.api_key is not None:
        provider.api_key_encrypted = encrypt_secret(req.api_key)
    if req.priority is not None:
        provider.priority = req.priority
    if req.timeout_seconds is not None:
        provider.timeout_seconds = req.timeout_seconds
    if req.daily_token_limit is not None:
        provider.daily_token_limit = req.daily_token_limit
    if req.is_enabled is not None:
        provider.is_enabled = req.is_enabled

    db.add(
        AdminAuditLog(
            admin_user_id=admin.id,
            action="UPDATE_LLM_PROVIDER",
            target_type="llm_providers",
            target_id=str(provider.id),
            before_state=before,
            after_state={"name": provider.name, "model_name": provider.model_name, "priority": provider.priority, "is_enabled": provider.is_enabled},
        )
    )
    await db.flush()
    return ok_response({"provider": serialize_llm_provider(provider)})


@router.delete("/llm-providers/{provider_id}")
async def delete_llm_provider(
    provider_id: int,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    provider = await db.get(LlmProvider, provider_id)
    if not provider:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "大模型供应商不存在")
    name = provider.name
    await db.delete(provider)
    db.add(
        AdminAuditLog(
            admin_user_id=admin.id,
            action="DELETE_LLM_PROVIDER",
            target_type="llm_providers",
            target_id=str(provider_id),
            before_state={"name": name},
            after_state={},
        )
    )
    await db.flush()
    return ok_response({"deleted": True})


@router.post("/llm-providers/{provider_id}/test")
async def test_llm_provider(
    provider_id: int,
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    provider = await db.get(LlmProvider, provider_id)
    if not provider:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "大模型供应商不存在")
    res = await test_provider_connectivity(provider)
    return ok_response(res)


@router.post("/llm-providers/{provider_id}/reset-cooldown")
async def reset_llm_provider_cooldown(
    provider_id: int,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    provider = await db.get(LlmProvider, provider_id)
    if not provider:
        raise ApiError(404, "RESOURCE_NOT_FOUND", "大模型供应商不存在")
    provider.cooldown_until = None
    provider.last_error = ""
    db.add(
        AdminAuditLog(
            admin_user_id=admin.id,
            action="RESET_LLM_COOLDOWN",
            target_type="llm_providers",
            target_id=str(provider.id),
            before_state={},
            after_state={"name": provider.name, "cooldown_cleared": True},
        )
    )
    await db.flush()
    return ok_response({"provider": serialize_llm_provider(provider)})


# ---------- Dynamic Operational Configs (`system_configs`) ----------
@router.get("/configs")
async def get_dynamic_configs(_admin: User = Depends(require_admin)) -> dict[str, Any]:
    return ok_response(dict(get_policy()))


@router.put("/configs")
async def put_dynamic_configs(
    req: DynamicConfigUpdateReq,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    updated = await update_policy_in_db(db, req.model_dump(exclude_none=True), admin_user_id=admin.id)
    return ok_response(updated, message="系统运行策略已更新并立即生效")


# ---------- Paginated Global Devices, Events & Audit Logs ----------
@router.get("/devices")
async def list_all_devices(
    community_id: int | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    base = select(ElderDevice)
    cnt_q = select(func.count(ElderDevice.id))
    if community_id is not None:
        base = base.where(ElderDevice.community_id == community_id)
        cnt_q = cnt_q.where(ElderDevice.community_id == community_id)

    total = int((await db.execute(cnt_q)).scalar() or 0)
    rows = list(
        (await db.execute(base.order_by(ElderDevice.last_seen_at.desc()).offset((page - 1) * page_size).limit(page_size)))
        .scalars()
        .all()
    )
    ttl_store = get_ttl_store()
    items = [serialize_device(d, online=bool(await ttl_store.get_device_online(str(d.id)))) for d in rows]
    return ok_response(paginate_dict(items, page, page_size, total))


@router.get("/events")
async def list_all_events(
    event_type: str | None = None,
    risk_level: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    base = select(SecurityEvent)
    cnt_q = select(func.count(SecurityEvent.id))
    if event_type:
        base = base.where(SecurityEvent.event_type == event_type)
        cnt_q = cnt_q.where(SecurityEvent.event_type == event_type)
    if risk_level:
        base = base.where(SecurityEvent.risk_level == risk_level)
        cnt_q = cnt_q.where(SecurityEvent.risk_level == risk_level)

    total = int((await db.execute(cnt_q)).scalar() or 0)
    rows = list(
        (await db.execute(base.order_by(SecurityEvent.created_at.desc()).offset((page - 1) * page_size).limit(page_size)))
        .scalars()
        .all()
    )
    return ok_response(paginate_dict([serialize_event(e) for e in rows], page, page_size, total))


@router.get("/audit-logs")
async def list_admin_audit_logs(
    action: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    base = select(AdminAuditLog)
    cnt_q = select(func.count(AdminAuditLog.id))
    if action:
        base = base.where(AdminAuditLog.action == action)
        cnt_q = cnt_q.where(AdminAuditLog.action == action)

    total = int((await db.execute(cnt_q)).scalar() or 0)
    rows = list(
        (await db.execute(base.order_by(AdminAuditLog.created_at.desc()).offset((page - 1) * page_size).limit(page_size)))
        .scalars()
        .all()
    )
    items = [
        {
            "id": r.id,
            "admin_user_id": str(r.admin_user_id) if r.admin_user_id else None,
            "action": r.action,
            "target_type": r.target_type,
            "target_id": r.target_id,
            "before_state": r.before_state,
            "after_state": r.after_state,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
    return ok_response(paginate_dict(items, page, page_size, total))
