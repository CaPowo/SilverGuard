"""
SilverGuard Backend v1 Complete End-to-End Test Suite (40/40 REST Paths + 2 WS Paths):
  1. Unified envelope, communities, auth register/login/me/refresh/logout/password(401) & brute-force 429 lock
  2. Bind code TTL real expiry (TC-01), one-time consume, anti-enumeration 429, label edit, binding logs, unbind & RBAC 403
  3. Dynamic `system_configs` (`llm_fallback_on_all_failed=false`), `blacklist_hit=true`, multi-LLM 402 circuit-breaker failover,
     PATCH/DELETE/test/reset-cooldown on `llm_providers`
  4. Cloud Dynamic Brain (`telemetry/window` -> NOOP/AD_POPUP/SETTINGS_HIJACK/ILLEGAL_JUMP/BLOCKED_LAUNCH), heartbeat,
     event handle, remote command pending + ACK loop (TC-08), community threat verdict -> 0-Token short-circuit (TC-03),
     paginated admin devices/events/audit-logs/threats
  5. Dedicated ML Feature Library (GET/POST/bulk), 4-Algorithm Training, GET models, hot-swap activate, 5-Algorithm sandbox
  6. Live WebSocket handshakes (`/ws/v1/device/{id}` reconnect PENDING->DELIVERED + TELEMETRY_WINDOW->DIRECTIVE, `/ws/v1/user` RBAC isolation)
"""
from __future__ import annotations

import asyncio
import json

import pytest
from httpx import AsyncClient
from starlette.testclient import TestClient

from app.core.config import get_settings
from app.core.ttl_store import get_ttl_store
from app.main import create_app
from app.services import llm_gateway


async def _login_admin(client: AsyncClient) -> str:
    s = get_settings()
    r = await client.post(
        "/api/v1/auth/login",
        json={"username": s.admin_init_username, "password": s.admin_init_password, "client_type": "web"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["code"] == "OK"
    assert body["request_id"]
    assert body["data"]["user"]["role"] == "ADMIN"
    return body["data"]["access_token"]


async def _register_user(client: AsyncClient, username: str, display_name: str) -> dict:
    r = await client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "StrongPass123", "display_name": display_name},
    )
    assert r.status_code == 201, r.text
    return r.json()["data"]


async def _register_elder(client: AsyncClient, uid: str, elder_name: str = "张阿姨") -> dict:
    r = await client.post(
        "/api/v1/elder/register",
        json={"device_uid": uid, "elder_name": elder_name, "device_model": "Pixel 8", "os_version": "Android 15"},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


@pytest.mark.asyncio
async def test_health_communities_auth_and_bruteforce(client: AsyncClient):
    h = await client.get("/api/v1/health")
    assert h.status_code == 200
    assert h.json()["data"]["database_ok"] is True

    # Public GET communities + Admin POST community
    comms = await client.get("/api/v1/communities")
    assert comms.status_code == 200
    assert len(comms.json()["data"]["items"]) >= 1

    admin_tok = await _login_admin(client)
    hdr_admin = {"Authorization": f"Bearer {admin_tok}"}
    c_new = await client.post(
        "/api/v1/admin/communities",
        json={"code": "HZ_NEW_01", "name": "文新街道社区", "city": "杭州市", "district": "西湖区"},
        headers=hdr_admin,
    )
    assert c_new.status_code == 201
    assert c_new.json()["data"]["community"]["code"] == "HZ_NEW_01"

    reg = await _register_user(client, "alice_v1", "女儿小丽")
    assert reg["user"]["role"] == "USER"
    access = reg["access_token"]
    refresh = reg["refresh_token"]

    # GET /auth/me
    me = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["data"]["user"]["username"] == "alice_v1"

    # Brute-force login lock (5 failures -> 429 AUTH_LOGIN_LOCKED)
    for _ in range(5):
        bad = await client.post("/api/v1/auth/login", json={"username": "alice_v1", "password": "wrong_password"})
        assert bad.status_code == 401
        assert bad.json()["code"] == "AUTH_INVALID_CREDENTIALS"
    locked = await client.post("/api/v1/auth/login", json={"username": "alice_v1", "password": "StrongPass123"})
    assert locked.status_code == 429
    assert locked.json()["code"] == "AUTH_LOGIN_LOCKED"

    # Refresh token rotation + logout revocation
    ref = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert ref.status_code == 200
    new_access = ref.json()["data"]["access_token"]
    new_refresh = ref.json()["data"]["refresh_token"]

    # Wrong old password must return 401 AUTH_INVALID_CREDENTIALS (consistent with error dictionary!)
    bad_pw = await client.patch(
        "/api/v1/auth/password",
        json={"old_password": "wrong_old_password", "new_password": "NewStrongPass456"},
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert bad_pw.status_code == 401
    assert bad_pw.json()["code"] == "AUTH_INVALID_CREDENTIALS"

    # Valid password change revokes sessions
    ok_pw = await client.patch(
        "/api/v1/auth/password",
        json={"old_password": "StrongPass123", "new_password": "NewStrongPass456"},
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert ok_pw.status_code == 200
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})).status_code == 401

    # Logout endpoint test on fresh user
    bob = await _register_user(client, "bob_logout", "测试登出")
    out = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": bob["refresh_token"]},
        headers={"Authorization": f"Bearer {bob['access_token']}"},
    )
    assert out.status_code == 200
    assert (await client.post("/api/v1/auth/refresh", json={"refresh_token": bob["refresh_token"]})).status_code == 401


@pytest.mark.asyncio
async def test_bind_ttl_expiry_ratelimit_unbind_and_rbac(client: AsyncClient):
    user_a = await _register_user(client, "guardian_a", "大儿子")
    user_b = await _register_user(client, "guardian_b", "陌生人B")
    hdr_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    hdr_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    dev = await _register_elder(client, "elder-v1-uid-001", "王奶奶")
    dev_id = dev["device"]["id"]
    dev_hdr = {"X-Device-Id": dev_id, "X-Device-Token": dev["device_token"]}

    # TC-01 Real TTL expiration check (issue 1s code via TTLStore and verify rejection after expiry!)
    exp_code, _ = await get_ttl_store().issue_bind_code(dev_id, "王奶奶", ttl_seconds=1, force_refresh=True)
    await asyncio.sleep(1.15)
    expired_r = await client.post("/api/v1/guardian/bindings", json={"bind_code": exp_code, "relation_label": "过期码"}, headers=hdr_a)
    assert expired_r.status_code == 400
    assert expired_r.json()["code"] == "BIND_CODE_EXPIRED_OR_INVALID"

    # Normal bind flow + GET /guardian/devices + PATCH label + GET binding-logs + DELETE unbind
    c1 = await client.post("/api/v1/elder/bind-code", json={"force_refresh": True}, headers=dev_hdr)
    code1 = c1.json()["data"]["bind_code"]
    assert (await client.post("/api/v1/guardian/bindings", json={"bind_code": code1, "relation_label": "奶奶"}, headers=hdr_a)).status_code == 200

    my_devs = await client.get("/api/v1/guardian/devices", headers=hdr_a)
    assert my_devs.status_code == 200
    assert len(my_devs.json()["data"]["items"]) == 1

    upd = await client.patch(f"/api/v1/guardian/bindings/{dev_id}", json={"relation_label": "外婆的手机"}, headers=hdr_a)
    assert upd.status_code == 200 and upd.json()["data"]["relation_label"] == "外婆的手机"

    logs = await client.get(f"/api/v1/guardian/devices/{dev_id}/binding-logs?page=1&page_size=10", headers=hdr_a)
    assert logs.status_code == 200 and logs.json()["data"]["pagination"]["total"] >= 2

    # User B reusing consumed code + hitting 429 BIND_RATE_LIMITED
    for _ in range(5):
        r_bad = await client.post("/api/v1/guardian/bindings", json={"bind_code": code1, "relation_label": "猜码"}, headers=hdr_b)
        assert r_bad.status_code == 400
    assert (await client.post("/api/v1/guardian/bindings", json={"bind_code": "123456", "relation_label": "猜码"}, headers=hdr_b)).status_code == 429

    # Strict RBAC 403 checks
    assert (await client.get(f"/api/v1/guardian/devices/{dev_id}/overview", headers=hdr_b)).status_code == 403
    assert (await client.get("/api/v1/admin/intelligence/overview", headers=hdr_a)).status_code == 403

    # DELETE /guardian/bindings/{device_id} unbinds cleanly -> subsequent overview returns 403!
    unb = await client.delete(f"/api/v1/guardian/bindings/{dev_id}", headers=hdr_a)
    assert unb.status_code == 200 and unb.json()["data"]["unbound"] is True
    assert (await client.get(f"/api/v1/guardian/devices/{dev_id}/overview", headers=hdr_a)).status_code == 403


@pytest.mark.asyncio
async def test_configs_fallback_switch_blacklist_hit_and_llm_pool_crud_failover(client: AsyncClient, monkeypatch):
    admin_tok = await _login_admin(client)
    hdr_admin = {"Authorization": f"Bearer {admin_tok}"}

    # 1. GET & PUT /admin/configs (field 422 + business 400 + valid update)
    assert (await client.get("/api/v1/admin/configs", headers=hdr_admin)).status_code == 200
    assert (await client.put("/api/v1/admin/configs", json={"ml_threshold_low": 90}, headers=hdr_admin)).status_code == 422
    assert (await client.put("/api/v1/admin/configs", json={"ml_threshold_low": 75, "ml_threshold_high": 40}, headers=hdr_admin)).status_code == 400

    # Test `llm_fallback_on_all_failed = false` with 0 providers configured -> preserves Stage-1 result without semantic fallback!
    await client.put("/api/v1/admin/configs", json={"llm_fallback_on_all_failed": False}, headers=hdr_admin)
    dev = await _register_elder(client, "elder-failover-001", "周阿姨")
    dev_hdr = {"X-Device-Id": dev["device"]["id"], "X-Device-Token": dev["device_token"]}

    no_fb_scan = await client.post(
        "/api/v1/elder/apps/scan",
        json={
            "apps": [
                {
                    "package_name": "com.test.nofallback.app",
                    "app_name": "免费领鸡蛋测试版",
                    "is_sideloaded": True,
                    "permissions": ["android.permission.READ_SMS", "android.permission.SYSTEM_ALERT_WINDOW"],
                }
            ]
        },
        headers=dev_hdr,
    )
    assert no_fb_scan.status_code == 200
    no_fb_app = no_fb_scan.json()["data"]["apps"][0]
    assert "llm-unavailable" in no_fb_app["analysis_engine"]
    assert no_fb_app["llm_triggered"] is False

    # Test `blacklist_hit = true` boosts even a low-perm app directly to CRITICAL (>=92)!
    bl_scan = await client.post(
        "/api/v1/elder/apps/scan",
        json={
            "apps": [
                {
                    "package_name": "com.known.blacklisted.pkg",
                    "app_name": "普通名字应用",
                    "is_sideloaded": False,
                    "permissions": [],
                    "blacklist_hit": True,
                }
            ]
        },
        headers=dev_hdr,
    )
    assert bl_scan.status_code == 200
    bl_app = bl_scan.json()["data"]["apps"][0]
    assert bl_app["risk_score"] >= 92 and bl_app["risk_level"] == "CRITICAL"

    # Re-enable fallback for normal failover test
    await client.put("/api/v1/admin/configs", json={"llm_fallback_on_all_failed": True}, headers=hdr_admin)

    # 2. Full LLM Provider CRUD (POST / GET / PATCH / POST test / 402 failover / reset-cooldown / DELETE)
    p1 = (
        await client.post(
            "/api/v1/admin/llm-providers",
            json={
                "name": "DeepSeek 主通道",
                "base_url": "https://api.deepseek.com/v1",
                "model_name": "deepseek-chat",
                "api_key": "sk-deepseek-secret-1111",
                "priority": 1,
                "daily_token_limit": 100000,
            },
            headers=hdr_admin,
        )
    ).json()["data"]["provider"]
    assert p1["api_key_masked"] == "sk-d****1111"

    p2 = (
        await client.post(
            "/api/v1/admin/llm-providers",
            json={
                "name": "阿里百炼 Qwen 备用",
                "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                "model_name": "qwen-plus",
                "api_key": "sk-qwen-secret-2222",
                "priority": 5,
            },
            headers=hdr_admin,
        )
    ).json()["data"]["provider"]

    # PATCH priority on p2 -> 2
    patched = await client.patch(f"/api/v1/admin/llm-providers/{p2['id']}", json={"priority": 2}, headers=hdr_admin)
    assert patched.status_code == 200 and patched.json()["data"]["provider"]["priority"] == 2

    call_trace: list[str] = []

    async def fake_post(base_url, api_key, model_name, timeout_seconds, system_prompt, user_prompt):
        call_trace.append(model_name)
        if user_prompt == "ping":
            return 200, {"choices": [{"message": {"content": '{"ok": true}'}}]}
        if model_name == "deepseek-chat":
            return 402, {"error": "Insufficient Balance"}
        return 200, {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "risk_score": 96,
                                "risk_level": "CRITICAL",
                                "summary": "备用Qwen确认高危",
                                "mismatch_reason": "功能与权限严重背离。",
                                "elder_speech": "请注意风险！",
                                "child_advice": "建议立刻拉黑。",
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ],
            "usage": {"total_tokens": 320},
        }

    monkeypatch.setattr(llm_gateway, "_post_chat_completion", fake_post)

    # POST /llm-providers/{id}/test connectivity probe
    probe = await client.post(f"/api/v1/admin/llm-providers/{p2['id']}/test", headers=hdr_admin)
    assert probe.status_code == 200 and probe.json()["data"]["reachable"] is True

    # POST /llm-providers/fetch-models (direct key + stored key fallback by provider_id)
    seen_model_auth: list[str] = []

    async def fake_get_models(url, api_key, timeout_seconds):
        seen_model_auth.append(api_key)
        return 200, {"data": [{"id": "deepseek-reasoner"}, {"id": "deepseek-chat"}]}

    monkeypatch.setattr(llm_gateway, "_get_models_json", fake_get_models)
    fm1 = await client.post(
        "/api/v1/admin/llm-providers/fetch-models",
        json={"base_url": "https://api.deepseek.com/v1", "api_key": "sk-direct-test", "provider_type": "openai_compatible"},
        headers=hdr_admin,
    )
    assert fm1.status_code == 200
    assert fm1.json()["data"]["models"] == ["deepseek-chat", "deepseek-reasoner"]
    fm2 = await client.post(
        "/api/v1/admin/llm-providers/fetch-models",
        json={"base_url": "https://api.deepseek.com/v1", "api_key": "", "provider_id": p1["id"], "provider_type": "openai_compatible"},
        headers=hdr_admin,
    )
    assert fm2.status_code == 200 and fm2.json()["data"]["count"] == 2
    assert seen_model_auth == ["sk-direct-test", "sk-deepseek-secret-1111"]

    # GET /llm-prompts/defaults + PUT custom prompt + POST /llm-providers/test-prompt (including <think> stripping)
    defs = await client.get("/api/v1/admin/llm-prompts/defaults", headers=hdr_admin)
    assert defs.status_code == 200 and "static" in defs.json()["data"] and "dynamic" in defs.json()["data"]

    async def fake_think_post(base_url, api_key, model_name, timeout_seconds, system_prompt, user_prompt):
        return 200, {
            "choices": [
                {
                    "message": {
                        "content": '<think>分析中...</think>\n```json\n{"risk_score": 89, "risk_level": "CRITICAL", "summary": "高危流氓软件", "mismatch_reason": "功能与权限严重背离", "elder_speech": "危险软件别点", "child_advice": "建议立即拉黑"}\n```'
                    }
                }
            ],
            "usage": {"total_tokens": 215},
        }

    monkeypatch.setattr(llm_gateway, "_post_chat_completion", fake_think_post)
    tp = await client.post(
        "/api/v1/admin/llm-providers/test-prompt",
        json={
            "scene": "static",
            "system_prompt": defs.json()["data"]["static"]["default_system_prompt"],
            "sample_input": defs.json()["data"]["static"]["sample_input"],
            "provider_id": p2["id"],
            "temperature": 0.15,
        },
        headers=hdr_admin,
    )
    assert tp.status_code == 200
    tp_d = tp.json()["data"]
    assert tp_d["ok"] is True and tp_d["json_valid"] is True and tp_d["missing_fields"] == []
    assert tp_d["parsed_json"]["risk_score"] == 89

    # Restore fake_post for failover test
    monkeypatch.setattr(llm_gateway, "_post_chat_completion", fake_post)

    # 402 automatic failover
    call_trace.clear()
    scan_r = await client.post(
        "/api/v1/elder/apps/scan",
        json={
            "apps": [
                {
                    "package_name": "edu.hdu.demo.freeeggs",
                    "app_name": "免费领鸡蛋",
                    "is_sideloaded": True,
                    "permissions": ["android.permission.READ_SMS", "android.permission.SYSTEM_ALERT_WINDOW"],
                    "sensitive_behaviors": ["CLIPBOARD_ACCESS"],
                }
            ]
        },
        headers=dev_hdr,
    )
    assert scan_r.status_code == 200
    assert call_trace == ["deepseek-chat", "qwen-plus"]
    assert "llm:qwen-plus" in scan_r.json()["data"]["apps"][0]["analysis_engine"]

    # Reset cooldown & DELETE provider
    rst = await client.post(f"/api/v1/admin/llm-providers/{p1['id']}/reset-cooldown", headers=hdr_admin)
    assert rst.status_code == 200 and rst.json()["data"]["provider"]["in_cooldown"] is False

    dl = await client.delete(f"/api/v1/admin/llm-providers/{p1['id']}", headers=hdr_admin)
    assert dl.status_code == 200 and dl.json()["data"]["deleted"] is True


@pytest.mark.asyncio
async def test_dynamic_brain_commands_ack_community_shortcircuit_and_ml_full_flow(client: AsyncClient):
    admin_tok = await _login_admin(client)
    hdr_admin = {"Authorization": f"Bearer {admin_tok}"}
    user_a = await _register_user(client, "child_full", "张女士")
    hdr_a = {"Authorization": f"Bearer {user_a['access_token']}"}

    dev = await _register_elder(client, "elder-full-001", "张爷爷")
    dev_id = dev["device"]["id"]
    dev_hdr = {"X-Device-Id": dev_id, "X-Device-Token": dev["device_token"]}

    code = (await client.post("/api/v1/elder/bind-code", json={}, headers=dev_hdr)).json()["data"]["bind_code"]
    assert (await client.post("/api/v1/guardian/bindings", json={"bind_code": code, "relation_label": "爷爷"}, headers=hdr_a)).status_code == 200

    # Heartbeat check + Guardian Avatar sync check
    tiny_png = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+ip1sAAAAASUVORK5CYII="
    av_res = await client.patch("/api/v1/auth/avatar", json={"avatar_data": tiny_png}, headers=hdr_a)
    assert av_res.status_code == 200 and av_res.json()["data"]["user"]["avatar_data"] == tiny_png

    hb = await client.post("/api/v1/elder/heartbeat", json={"guard_enabled": True}, headers=dev_hdr)
    assert hb.status_code == 200 and hb.json()["data"]["guard_enabled"] is True
    assert hb.json()["data"]["primary_guardian_avatar"] == tiny_png
    assert hb.json()["data"]["overlay_auto_action_seconds"] == 10

    # Smart tiered Pre-Install Gate: blocks high-risk bait APK install, allows official safe app AND never blocks UNINSTALL!
    for uninstall_txt in (
        "手机清理垃圾大师 Do you want to uninstall this app? Cancel OK",
        "手机清理垃圾大师 要卸载此应用吗？ 取消 确定",
    ):
        ev_uninst = (
            await client.post(
                "/api/v1/elder/telemetry/window",
                json={"package_name": "com.google.android.packageinstaller", "visible_text": uninstall_txt},
                headers=dev_hdr,
            )
        ).json()["data"]
        assert ev_uninst["directive"]["action"] == "NOOP"

    ev_inst_ok = (
        await client.post(
            "/api/v1/elder/telemetry/window",
            json={"package_name": "com.google.android.packageinstaller", "visible_text": "是否要安装 微信 取消 安装"},
            headers=dev_hdr,
        )
    ).json()["data"]
    assert ev_inst_ok["directive"]["action"] == "NOOP"

    ev_inst_blk = (
        await client.post(
            "/api/v1/elder/telemetry/window",
            json={"package_name": "com.google.android.packageinstaller", "visible_text": "是否要安装 手机清理垃圾大师 取消 安装"},
            headers=dev_hdr,
        )
    ).json()["data"]
    assert ev_inst_blk["detected_event_type"] == "INSTALL_BLOCKED"
    assert ev_inst_blk["directive"]["action"] == "CANCEL_INSTALL_AND_WARN"
    assert ev_inst_blk["directive"]["auto_action_seconds"] == 10

    # Dynamic brain: NOOP, AD_POPUP, SETTINGS_HIJACK, ILLEGAL_JUMP
    assert (
        await client.post("/api/v1/elder/telemetry/window", json={"package_name": "com.android.calculator2", "visible_text": "1+1"}, headers=dev_hdr)
    ).json()["data"]["directive"]["action"] == "NOOP"

    ev_pop = (
        await client.post(
            "/api/v1/elder/telemetry/window",
            json={"package_name": "edu.hdu.demo.freeeggs", "app_name": "免费领鸡蛋", "visible_text": "恭喜中大奖！免费领鸡蛋 立即领取 跳过(9s)"},
            headers=dev_hdr,
        )
    ).json()["data"]
    assert ev_pop["detected_event_type"] == "AD_POPUP"
    event_id = ev_pop["event"]["id"]

    # Guardian marks event handled
    hdl = await client.post(f"/api/v1/guardian/events/{event_id}/handle", headers=hdr_a)
    assert hdl.status_code == 200 and hdl.json()["data"]["event"]["handled"] is True

    ev_hij = (
        await client.post(
            "/api/v1/elder/telemetry/window",
            json={"package_name": "com.android.settings", "visible_text": "无障碍服务 开启免费领鸡蛋"},
            headers=dev_hdr,
        )
    ).json()["data"]
    assert ev_hij["detected_event_type"] == "SETTINGS_HIJACK"
    assert ev_hij["directive"]["action"] == "FORCE_HOME_AND_WARN"

    # TC-08 Full remote command loop: dispatch -> elder pending -> elder ACK -> heartbeat blocked list
    await client.post(
        "/api/v1/elder/apps/scan",
        json={"apps": [{"package_name": "edu.hdu.demo.freeeggs", "app_name": "免费领鸡蛋", "is_sideloaded": True, "permissions": ["android.permission.READ_SMS"]}]},
        headers=dev_hdr,
    )
    cmd = (
        await client.post(
            f"/api/v1/guardian/devices/{dev_id}/commands",
            json={"command_type": "BLOCK_APP", "target_package": "edu.hdu.demo.freeeggs", "target_app_name": "免费领鸡蛋", "message": "爷爷别点！"},
            headers=hdr_a,
        )
    ).json()["data"]["command"]

    pend = await client.get("/api/v1/elder/commands/pending", headers=dev_hdr)
    assert pend.status_code == 200 and len(pend.json()["data"]["items"]) == 1

    ack = await client.post(f"/api/v1/elder/commands/{cmd['id']}/ack", headers=dev_hdr)
    assert ack.status_code == 200 and ack.json()["data"]["command"]["status"] == "ACKED"

    hb2 = await client.post("/api/v1/elder/heartbeat", json={"guard_enabled": True}, headers=dev_hdr)
    assert "edu.hdu.demo.freeeggs" in hb2.json()["data"]["blocked_packages"]

    # DELETE /elder/apps/{package_name} removes uninstalled app cleanly
    del_app = await client.delete("/api/v1/elder/apps/com.nonexistent.temp", headers=dev_hdr)
    assert del_app.status_code == 200 and del_app.json()["data"]["removed"] is False

    # Blocked launch triggers 0-token FORCE_HOME_AND_WARN
    ev_blk = (
        await client.post(
            "/api/v1/elder/telemetry/window",
            json={"package_name": "edu.hdu.demo.freeeggs", "app_name": "免费领鸡蛋", "visible_text": "主界面"},
            headers=dev_hdr,
        )
    ).json()["data"]
    assert ev_blk["detected_event_type"] == "BLOCKED_LAUNCH"
    assert ev_blk["directive"]["action"] == "FORCE_HOME_AND_WARN"

    # Immediate 2nd launch within 6s debounce: throttles DB/WS event spam, STILL enforces FORCE_HOME_AND_WARN!
    ev_blk2 = (
        await client.post(
            "/api/v1/elder/telemetry/window",
            json={"package_name": "edu.hdu.demo.freeeggs", "app_name": "免费领鸡蛋", "visible_text": "主界面"},
            headers=dev_hdr,
        )
    ).json()["data"]
    assert ev_blk2["throttled"] is True
    assert ev_blk2["event"] is None
    assert ev_blk2["directive"]["action"] == "FORCE_HOME_AND_WARN"

    # TC-03 Admin lists threats, marks CONFIRMED_ROGUE -> 2nd device gets 0-Token community short-circuit!
    threats = await client.get("/api/v1/admin/intelligence/threats?page=1&page_size=10", headers=hdr_admin)
    assert threats.status_code == 200 and threats.json()["data"]["pagination"]["total"] >= 1

    verdict = await client.patch(
        "/api/v1/admin/intelligence/threats/edu.hdu.demo.freeeggs",
        json={"community_verdict": "CONFIRMED_ROGUE", "note": "社区实锤流氓软件"},
        headers=hdr_admin,
    )
    assert verdict.status_code == 200 and verdict.json()["data"]["threat"]["community_verdict"] == "CONFIRMED_ROGUE"

    dev2 = await _register_elder(client, "elder-full-002", "赵阿姨")
    dev2_hdr = {"X-Device-Id": dev2["device"]["id"], "X-Device-Token": dev2["device_token"]}
    short_r = await client.post(
        "/api/v1/elder/apps/scan",
        json={"apps": [{"package_name": "edu.hdu.demo.freeeggs", "app_name": "免费领鸡蛋", "is_sideloaded": True, "permissions": []}]},
        headers=dev2_hdr,
    )
    assert short_r.json()["data"]["apps"][0]["analysis_engine"] == "community-intel (0-token)"

    # Full ML paths: GET samples (v2 40-dim), POST sample, POST bulk, POST train, GET models, POST activate, POST predict-preview
    smp_r = await client.get("/api/v1/admin/ml/samples?page=1&page_size=10", headers=hdr_admin)
    assert smp_r.status_code == 200
    assert smp_r.json()["data"]["summary"]["feature_dim"] == 40
    assert smp_r.json()["data"]["summary"]["total_samples"] >= 360
    assert (
        await client.post(
            "/api/v1/admin/ml/samples",
            json={"package_name": "com.single.scam", "app_name": "免费领大豆油", "permissions": ["android.permission.READ_SMS"], "is_sideloaded": True, "label": 1},
            headers=hdr_admin,
        )
    ).status_code == 200
    assert (
        await client.post(
            "/api/v1/admin/ml/samples/bulk",
            json={"samples": [{"package_name": "com.bulk.safe.clock", "app_name": "老年大字时钟", "permissions": [], "is_sideloaded": False, "label": 0}]},
            headers=hdr_admin,
        )
    ).status_code == 200

    tr = await client.post(
        "/api/v1/admin/ml/train",
        json={"algorithms": ["logistic_regression", "random_forest", "gbdt", "mlp"], "auto_activate_best": True},
        headers=hdr_admin,
    )
    assert tr.status_code == 200

    models = (await client.get("/api/v1/admin/ml/models", headers=hdr_admin)).json()["data"]["items"]
    gbdt_m = next(m for m in models if m["algorithm"] == "gbdt" and m["feature_schema_version"] == "v2")
    assert "brier_score" in gbdt_m["metrics"] and "fpr" in gbdt_m["metrics"]
    act = await client.post(f"/api/v1/admin/ml/models/{gbdt_m['id']}/activate", headers=hdr_admin)
    assert act.status_code == 200 and act.json()["data"]["active_algorithm"] == "gbdt"

    prev = await client.post(
        "/api/v1/admin/ml/predict-preview",
        json={
            "package_name": "edu.hdu.demo.freeeggs",
            "app_name": "免费领鸡蛋",
            "permissions": ["android.permission.READ_SMS", "android.permission.READ_CALL_LOG", "android.permission.SYSTEM_ALERT_WINDOW"],
            "behaviors": ["CLIPBOARD_ACCESS"],
            "is_sideloaded": True,
        },
        headers=hdr_admin,
    )
    assert prev.status_code == 200 and len(prev.json()["data"]["comparisons"]) == 5
    assert prev.json()["data"]["feature_schema_version"] == "v2"
    assert len(prev.json()["data"]["feature_vector"]) == 40

    # Paginated admin devices, events & audit-logs
    assert (await client.get("/api/v1/admin/devices?page=1&page_size=10", headers=hdr_admin)).status_code == 200
    assert (await client.get("/api/v1/admin/events?page=1&page_size=10", headers=hdr_admin)).status_code == 200
    audits = await client.get("/api/v1/admin/audit-logs?page=1&page_size=20", headers=hdr_admin)
    assert audits.status_code == 200
    actions = {a["action"] for a in audits.json()["data"]["items"]}
    assert {"VERDICT_THREAT", "TRAIN_ML", "ACTIVATE_ML", "BULK_IMPORT_SAMPLES"}.issubset(actions)


@pytest.mark.asyncio
async def test_live_ws_reconnect_delivered_telemetry_and_rbac_isolation(client: AsyncClient):
    """Tests WS reconnect PENDING->DELIVERED DB transition, live TELEMETRY_WINDOW->DIRECTIVE, and RBAC isolation."""
    admin_tok = await _login_admin(client)
    user_a = await _register_user(client, "ws_live_a", "绑定子女A")
    user_b = await _register_user(client, "ws_live_b", "无关用户B")
    hdr_a = {"Authorization": f"Bearer {user_a['access_token']}"}

    dev = await _register_elder(client, "elder-live-ws-001", "陈奶奶")
    dev_id = dev["device"]["id"]
    dev_token = dev["device_token"]
    dev_hdr = {"X-Device-Id": dev_id, "X-Device-Token": dev_token}

    code = (await client.post("/api/v1/elder/bind-code", json={}, headers=dev_hdr)).json()["data"]["bind_code"]
    assert (await client.post("/api/v1/guardian/bindings", json={"bind_code": code, "relation_label": "奶奶"}, headers=hdr_a)).status_code == 200

    # Dispatch offline command -> starts as PENDING
    offline_cmd = (
        await client.post(
            f"/api/v1/guardian/devices/{dev_id}/commands",
            json={"command_type": "VOICE_WARN", "message": "妈，千万别点领鸡蛋！"},
            headers=hdr_a,
        )
    ).json()["data"]["command"]
    assert offline_cmd["status"] == "PENDING"

    app = create_app(use_lifespan=False)
    with TestClient(app) as sync_client:
        with pytest.raises(Exception):
            with sync_client.websocket_connect(f"/ws/v1/device/{dev_id}?device_token=bad_token"):
                pass

        with (
            sync_client.websocket_connect(f"/ws/v1/device/{dev_id}?device_token={dev_token}") as ws_elder,
            sync_client.websocket_connect(f"/ws/v1/user?token={user_a['access_token']}") as ws_child_a,
            sync_client.websocket_connect(f"/ws/v1/user?token={user_b['access_token']}") as ws_child_b,
            sync_client.websocket_connect(f"/ws/v1/user?token={admin_tok}") as ws_admin,
        ):
            # Reconnect immediately delivers offline PENDING command AND marks it DELIVERED in DB!
            pushed_cmd = json.loads(ws_elder.receive_text())
            assert pushed_cmd["type"] == "REMOTE_COMMAND"
            assert pushed_cmd["command"]["id"] == offline_cmd["id"]

            # Live TELEMETRY_WINDOW over WS -> instant DIRECTIVE
            ws_elder.send_text(
                json.dumps(
                    {
                        "type": "TELEMETRY_WINDOW",
                        "package_name": "edu.hdu.demo.freeeggs",
                        "app_name": "免费领鸡蛋",
                        "visible_text": "恭喜中大奖！免费领鸡蛋 88元现金红包 立即领取",
                    },
                    ensure_ascii=False,
                )
            )
            directive_msg = json.loads(ws_elder.receive_text())
            assert directive_msg["type"] == "DIRECTIVE"
            assert directive_msg["directive"]["action"] == "SHOW_WARNING_OVERLAY"

            assert json.loads(ws_child_a.receive_text())["type"] == "NEW_EVENT"
            assert json.loads(ws_admin.receive_text())["type"] == "ADMIN_THREAT_UPDATE"

            # Unbound User B receives ONLY its own PONG
            ws_child_b.send_text("ping")
            assert json.loads(ws_child_b.receive_text())["type"] == "PONG"

    # Verify offline command status transitioned PENDING -> DELIVERED in DB!
    pend_after = (await client.get("/api/v1/elder/commands/pending", headers=dev_hdr)).json()["data"]["items"]
    assert len(pend_after) == 1 and pend_after[0]["status"] == "DELIVERED"


@pytest.mark.asyncio
async def test_hyperos_reconciliation_guardian_delete_and_miui_perm_ignore(client: AsyncClient) -> None:
    """Verify HyperOS blank-pass safety, heartbeat audited_packages, guardian app deletion, and MIUI perm ignore."""
    user_a = await _register_user(client, "hyperos_child_a", "女儿A")
    user_b = await _register_user(client, "hyperos_child_b", "儿子B")
    hdr_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    hdr_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    dev = await _register_elder(client, "elder-hyperos-001", "吴爷爷")
    dev_id = dev["device"]["id"]
    dev_hdr = {"X-Device-Id": dev_id, "X-Device-Token": dev["device_token"]}

    code = (await client.post("/api/v1/elder/bind-code", json={}, headers=dev_hdr)).json()["data"]["bind_code"]
    assert (await client.post("/api/v1/guardian/bindings", json={"bind_code": code, "relation_label": "红米手机"}, headers=hdr_a)).status_code == 200

    # Upload 2 apps (simulating First-Open / Install single scans)
    scan_res = await client.post(
        "/api/v1/elder/apps/scan",
        json={
            "full_scan": False,
            "apps": [
                {
                    "package_name": "com.example.rogue.bigfont",
                    "app_name": "大字版助手",
                    "version_name": "1.0",
                    "installer_source": "官方应用商店 (com.xiaomi.market)",
                    "is_sideloaded": False,
                    "permissions": [
                        "android.permission.SYSTEM_ALERT_WINDOW",
                        "android.permission.REQUEST_INSTALL_PACKAGES",
                        "android.permission.RECEIVE_BOOT_COMPLETED",
                        "android.permission.PACKAGE_USAGE_STATS",
                    ],
                    "sensitive_behaviors": ["声明无障碍服务组件"],
                },
                {
                    "package_name": "com.example.normal.notes",
                    "app_name": "记事本",
                    "version_name": "2.0",
                    "installer_source": "官方应用商店 (com.xiaomi.market)",
                    "is_sideloaded": False,
                    "permissions": ["android.permission.INTERNET"],
                    "sensitive_behaviors": [],
                },
            ],
        },
        headers=dev_hdr,
    )
    assert scan_res.status_code == 200
    assert set(scan_res.json()["data"]["audited_packages"]) == {
        "com.example.rogue.bigfont",
        "com.example.normal.notes",
    }

    # Heartbeat must return audited_packages for HyperOS per-package reconciliation
    hb = (await client.post("/api/v1/elder/heartbeat", json={"guard_enabled": True}, headers=dev_hdr)).json()["data"]
    assert set(hb["audited_packages"]) == {"com.example.rogue.bigfont", "com.example.normal.notes"}

    # Empty full_scan (HyperOS getInstalledPackages() blank-pass) must NOT wipe still-installed apps!
    empty_scan = (
        await client.post("/api/v1/elder/apps/scan", json={"full_scan": True, "apps": []}, headers=dev_hdr)
    ).json()["data"]
    assert empty_scan["removed_packages"] == []
    assert set(empty_scan["audited_packages"]) == {"com.example.rogue.bigfont", "com.example.normal.notes"}

    # Unbound user B cannot delete device apps (RBAC 403)
    denied = await client.delete(f"/api/v1/guardian/devices/{dev_id}/apps/com.example.rogue.bigfont", headers=hdr_b)
    assert denied.status_code == 403

    # Bound user A can manually remove uninstalled app record
    deleted = await client.delete(f"/api/v1/guardian/devices/{dev_id}/apps/com.example.rogue.bigfont", headers=hdr_a)
    assert deleted.status_code == 200
    assert deleted.json()["data"]["removed"] is True

    ov = (await client.get(f"/api/v1/guardian/devices/{dev_id}/overview", headers=hdr_a)).json()["data"]
    assert [a["package_name"] for a in ov["apps"]] == ["com.example.normal.notes"]

    # Xiaomi HyperOS Permission Controller must never trigger false ILLEGAL_JUMP
    miui_tel = (
        await client.post(
            "/api/v1/elder/telemetry/window",
            json={
                "package_name": "com.lbe.security.miui",
                "app_name": "权限管理服务",
                "visible_text": "允许应用访问位置信息吗？",
                "jump_chain": "com.miui.home -> com.aliyun.tongyi -> com.lbe.security.miui",
            },
            headers=dev_hdr,
        )
    ).json()["data"]
    assert miui_tel["directive"]["action"] == "NOOP"
