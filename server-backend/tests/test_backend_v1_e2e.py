"""
SilverGuard Backend v1 Comprehensive End-to-End Test Suite:
  1. Unified response envelope {code, message, data, request_id}, auth brute-force 429 lock, refresh rotation & password change
  2. Dynamic TTL bind codes, bind anti-enumeration 429 limit, binding logs pagination & multi-user RBAC 403 isolation
  3. Dynamic PostgreSQL `system_configs` live updates + Multi-Provider `llm_providers` encryption, 402 circuit-breaker failover & cooldown reset
  4. 100% Cloud-Side Dynamic Brain (`telemetry/window` -> NOOP / AD_POPUP / SETTINGS_HIJACK / ILLEGAL_JUMP / BLOCKED_LAUNCH -> directives)
  5. Dedicated ML Feature Library (bulk import) + 4-Algorithm Training + 5-Algorithm `predict-preview` Sandbox + Hot-Swap + Community Short-Circuit
  6. Real FastAPI WebSocket handshakes (`/ws/v1/device/{id}` TELEMETRY_WINDOW -> DIRECTIVE + `/ws/v1/user` RBAC isolation)
"""
from __future__ import annotations

import json
import pytest
from httpx import AsyncClient
from starlette.testclient import TestClient

from app.core.config import get_settings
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
    body = r.json()
    assert body["code"] == "OK"
    return body["data"]


async def _register_elder(client: AsyncClient, uid: str, elder_name: str = "张阿姨") -> dict:
    r = await client.post(
        "/api/v1/elder/register",
        json={"device_uid": uid, "elder_name": elder_name, "device_model": "Pixel 8", "os_version": "Android 15"},
    )
    assert r.status_code == 200, r.text
    return r.json()["data"]


@pytest.mark.asyncio
async def test_envelope_auth_bruteforce_lock_and_password_change(client: AsyncClient):
    h = await client.get("/api/v1/health")
    assert h.status_code == 200
    hd = h.json()
    assert hd["code"] == "OK"
    assert hd["data"]["database_ok"] is True
    assert hd["data"]["threshold_low"] == 35
    assert hd["data"]["threshold_high"] == 85

    reg = await _register_user(client, "alice_v1", "女儿小丽")
    assert reg["user"]["role"] == "USER"

    # Trigger brute-force lock (5 wrong passwords -> 6th returns 429 AUTH_LOGIN_LOCKED)
    for _ in range(5):
        bad = await client.post("/api/v1/auth/login", json={"username": "alice_v1", "password": "wrong_password"})
        assert bad.status_code == 401
        assert bad.json()["code"] == "AUTH_INVALID_CREDENTIALS"

    locked = await client.post("/api/v1/auth/login", json={"username": "alice_v1", "password": "StrongPass123"})
    assert locked.status_code == 429
    assert locked.json()["code"] == "AUTH_LOGIN_LOCKED"
    assert locked.json()["data"]["retry_after_seconds"] > 0

    # Refresh token rotation
    ref = await client.post("/api/v1/auth/refresh", json={"refresh_token": reg["refresh_token"]})
    assert ref.status_code == 200
    new_access = ref.json()["data"]["access_token"]
    new_refresh = ref.json()["data"]["refresh_token"]

    # Password change revokes all old refresh tokens
    pw = await client.patch(
        "/api/v1/auth/password",
        json={"old_password": "StrongPass123", "new_password": "NewStrongPass456"},
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert pw.status_code == 200
    revoked = await client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert revoked.status_code == 401
    assert revoked.json()["code"] == "AUTH_REFRESH_INVALID"


@pytest.mark.asyncio
async def test_bind_ratelimit_audit_logs_and_rbac_isolation(client: AsyncClient):
    user_a = await _register_user(client, "guardian_a", "大儿子")
    user_b = await _register_user(client, "guardian_b", "陌生人B")
    hdr_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    hdr_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    dev = await _register_elder(client, "elder-v1-uid-001", "王奶奶")
    dev_id = dev["device"]["id"]
    dev_hdr = {"X-Device-Id": dev_id, "X-Device-Token": dev["device_token"]}

    c1 = await client.post("/api/v1/elder/bind-code", json={"force_refresh": False}, headers=dev_hdr)
    assert c1.status_code == 200
    code1 = c1.json()["data"]["bind_code"]

    # User A binds successfully & updates label
    b1 = await client.post("/api/v1/guardian/bindings", json={"bind_code": code1, "relation_label": "奶奶"}, headers=hdr_a)
    assert b1.status_code == 200

    upd = await client.patch(f"/api/v1/guardian/bindings/{dev_id}", json={"relation_label": "外婆的手机"}, headers=hdr_a)
    assert upd.status_code == 200
    assert upd.json()["data"]["relation_label"] == "外婆的手机"

    # Binding audit logs are readable & paginated for bound guardian A
    logs_a = await client.get(f"/api/v1/guardian/devices/{dev_id}/binding-logs?page=1&page_size=10", headers=hdr_a)
    assert logs_a.status_code == 200
    assert logs_a.json()["data"]["pagination"]["total"] >= 2

    # User B reusing consumed code fails + rapid guesses trigger 429 BIND_RATE_LIMITED
    for _ in range(5):
        r_bad = await client.post("/api/v1/guardian/bindings", json={"bind_code": code1, "relation_label": "猜码"}, headers=hdr_b)
        assert r_bad.status_code == 400
        assert r_bad.json()["code"] == "BIND_CODE_EXPIRED_OR_INVALID"
    r_lim = await client.post("/api/v1/guardian/bindings", json={"bind_code": "123456", "relation_label": "猜码"}, headers=hdr_b)
    assert r_lim.status_code == 429
    assert r_lim.json()["code"] == "BIND_RATE_LIMITED"

    # Strict RBAC 403 checks
    ov_b = await client.get(f"/api/v1/guardian/devices/{dev_id}/overview", headers=hdr_b)
    assert ov_b.status_code == 403
    assert ov_b.json()["code"] == "RBAC_DEVICE_FORBIDDEN"

    adm_a = await client.get("/api/v1/admin/intelligence/overview", headers=hdr_a)
    assert adm_a.status_code == 403
    assert adm_a.json()["code"] == "RBAC_ADMIN_REQUIRED"


@pytest.mark.asyncio
async def test_dynamic_configs_and_multi_llm_provider_402_failover(client: AsyncClient, monkeypatch):
    admin_tok = await _login_admin(client)
    hdr_admin = {"Authorization": f"Bearer {admin_tok}"}

    # 1. Dynamic `system_configs` live update + field/business validation
    out_of_range = await client.put("/api/v1/admin/configs", json={"ml_threshold_low": 90}, headers=hdr_admin)
    assert out_of_range.status_code == 422
    assert out_of_range.json()["code"] == "VALIDATION_ERROR"

    bad_cfg = await client.put("/api/v1/admin/configs", json={"ml_threshold_low": 75, "ml_threshold_high": 40}, headers=hdr_admin)
    assert bad_cfg.status_code == 400
    assert bad_cfg.json()["code"] == "BAD_REQUEST"

    ok_cfg = await client.put(
        "/api/v1/admin/configs",
        json={"ml_threshold_low": 30, "ml_threshold_high": 80, "bind_code_ttl_seconds": 480},
        headers=hdr_admin,
    )
    assert ok_cfg.status_code == 200
    assert ok_cfg.json()["data"]["ml_threshold_low"] == 30
    assert ok_cfg.json()["data"]["bind_code_ttl_seconds"] == 480

    # 2. Add two encrypted LLM providers: #1 DeepSeek (priority 1), #2 Qwen (priority 2)
    p1_r = await client.post(
        "/api/v1/admin/llm-providers",
        json={
            "name": "DeepSeek 主通道",
            "provider_type": "openai_compatible",
            "base_url": "https://api.deepseek.com/v1",
            "model_name": "deepseek-chat",
            "api_key": "sk-deepseek-secret-1111",
            "priority": 1,
            "daily_token_limit": 100000,
        },
        headers=hdr_admin,
    )
    assert p1_r.status_code == 201, p1_r.text
    p1 = p1_r.json()["data"]["provider"]
    assert p1["api_key_masked"] == "sk-d****1111"  # Never exposes plaintext key!

    p2_r = await client.post(
        "/api/v1/admin/llm-providers",
        json={
            "name": "阿里百炼 Qwen 备用",
            "provider_type": "openai_compatible",
            "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "model_name": "qwen-plus",
            "api_key": "sk-qwen-secret-2222",
            "priority": 2,
            "daily_token_limit": 200000,
        },
        headers=hdr_admin,
    )
    assert p2_r.status_code == 201
    p2 = p2_r.json()["data"]["provider"]

    # Mock Provider #1 returning HTTP 402 (balance exhausted) -> must auto circuit-break & failover to Provider #2!
    call_trace: list[str] = []

    async def fake_post(base_url, api_key, model_name, timeout_seconds, system_prompt, user_prompt):
        call_trace.append(model_name)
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
                                "summary": "备用Qwen二次确认极危流氓领鸡蛋",
                                "mismatch_reason": "宣称领鸡蛋却申请短信与悬浮窗权限，明显诈骗。",
                                "elder_speech": "请注意，免费领鸡蛋是骗人的，千万别点允许！",
                                "child_advice": "建议立刻拉黑卸载。",
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ],
            "usage": {"total_tokens": 320},
        }

    monkeypatch.setattr(llm_gateway, "_post_chat_completion", fake_post)

    dev = await _register_elder(client, "elder-failover-001", "周阿姨")
    dev_hdr = {"X-Device-Id": dev["device"]["id"], "X-Device-Token": dev["device_token"]}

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
    assert scan_r.status_code == 200, scan_r.text
    assert call_trace == ["deepseek-chat", "qwen-plus"]
    app_res = scan_r.json()["data"]["apps"][0]
    assert "llm:qwen-plus" in app_res["analysis_engine"]
    assert app_res["risk_score"] == 96

    # Verify Provider #1 is now in cooldown and Provider #2 recorded 320 tokens!
    plist = (await client.get("/api/v1/admin/llm-providers", headers=hdr_admin)).json()["data"]["items"]
    p1_after = next(p for p in plist if p["id"] == p1["id"])
    p2_after = next(p for p in plist if p["id"] == p2["id"])
    assert p1_after["in_cooldown"] is True
    assert p1_after["total_failures"] == 1
    assert "402" in p1_after["last_error"]
    assert p2_after["daily_calls_count"] == 1
    assert p2_after["daily_tokens_used"] == 320

    # Admin manually resets cooldown after topping up balance
    rst = await client.post(f"/api/v1/admin/llm-providers/{p1['id']}/reset-cooldown", headers=hdr_admin)
    assert rst.status_code == 200
    assert rst.json()["data"]["provider"]["in_cooldown"] is False


@pytest.mark.asyncio
async def test_cloud_dynamic_brain_ml_sandbox_and_bulk_import(client: AsyncClient):
    admin_tok = await _login_admin(client)
    hdr_admin = {"Authorization": f"Bearer {admin_tok}"}
    user_a = await _register_user(client, "child_brain", "张女士")
    hdr_a = {"Authorization": f"Bearer {user_a['access_token']}"}

    dev = await _register_elder(client, "elder-brain-001", "张爷爷")
    dev_id = dev["device"]["id"]
    dev_hdr = {"X-Device-Id": dev_id, "X-Device-Token": dev["device_token"]}

    code = (await client.post("/api/v1/elder/bind-code", json={}, headers=dev_hdr)).json()["data"]["bind_code"]
    assert (await client.post("/api/v1/guardian/bindings", json={"bind_code": code, "relation_label": "爷爷"}, headers=hdr_a)).status_code == 200

    # 1. Benign calculator window -> NOOP
    t_safe = await client.post(
        "/api/v1/elder/telemetry/window",
        json={"package_name": "com.android.calculator2", "app_name": "计算器", "visible_text": "1+1=2"},
        headers=dev_hdr,
    )
    assert t_safe.status_code == 200
    assert t_safe.json()["data"]["directive"]["action"] == "NOOP"
    assert t_safe.json()["data"]["event"] is None

    # 2. Rogue ad popup -> AD_POPUP -> SHOW_WARNING_OVERLAY
    t_pop = await client.post(
        "/api/v1/elder/telemetry/window",
        json={
            "package_name": "edu.hdu.demo.freeeggs",
            "app_name": "免费领鸡蛋",
            "class_name": "RogueDialog",
            "visible_text": "恭喜中大奖！免费领鸡蛋 30枚土鸡蛋 立即领取 跳过(9s)",
        },
        headers=dev_hdr,
    )
    assert t_pop.status_code == 200
    d_pop = t_pop.json()["data"]
    assert d_pop["detected_event_type"] == "AD_POPUP"
    assert d_pop["directive"]["action"] == "SHOW_WARNING_OVERLAY"

    # Immediate duplicate within 6s -> throttled
    t_pop2 = await client.post(
        "/api/v1/elder/telemetry/window",
        json={
            "package_name": "edu.hdu.demo.freeeggs",
            "app_name": "免费领鸡蛋",
            "visible_text": "恭喜中大奖！免费领鸡蛋 立即领取",
        },
        headers=dev_hdr,
    )
    assert t_pop2.json()["data"]["throttled"] is True
    assert t_pop2.json()["data"]["directive"]["action"] == "NOOP"

    # 3. Settings hijack (FreeEggs -> com.android.settings Accessibility) -> FORCE_HOME_AND_WARN
    t_hijack = await client.post(
        "/api/v1/elder/telemetry/window",
        json={
            "package_name": "com.android.settings",
            "app_name": "设置",
            "class_name": "SubSettings",
            "visible_text": "无障碍服务 请开启免费领鸡蛋辅助功能",
        },
        headers=dev_hdr,
    )
    d_hij = t_hijack.json()["data"]
    assert d_hij["detected_event_type"] == "SETTINGS_HIJACK"
    assert d_hij["directive"]["action"] == "FORCE_HOME_AND_WARN"
    assert d_hij["directive"]["risk_level"] == "CRITICAL"

    # 4. Illegal jump to fake download landing -> ILLEGAL_JUMP -> SHOW_WARNING_OVERLAY
    t_jump = await client.post(
        "/api/v1/elder/telemetry/window",
        json={
            "package_name": "edu.hdu.demo.freeeggs",
            "app_name": "免费领鸡蛋",
            "class_name": "edu.hdu.demo.freeeggs.FakeDownloadActivity",
            "visible_text": "正在为您下载 超级清理.apk 点击允许安装未知来源",
        },
        headers=dev_hdr,
    )
    assert t_jump.json()["data"]["detected_event_type"] == "ILLEGAL_JUMP"
    assert t_jump.json()["data"]["directive"]["action"] == "SHOW_WARNING_OVERLAY"

    # 5. Child blocks FreeEggs -> Next open immediately triggers BLOCKED_LAUNCH -> FORCE_HOME_AND_WARN (0-Token)
    await client.post(
        "/api/v1/elder/apps/scan",
        json={"apps": [{"package_name": "edu.hdu.demo.freeeggs", "app_name": "免费领鸡蛋", "is_sideloaded": True, "permissions": ["android.permission.READ_SMS"]}]},
        headers=dev_hdr,
    )
    blk = await client.post(
        f"/api/v1/guardian/devices/{dev_id}/commands",
        json={"command_type": "BLOCK_APP", "target_package": "edu.hdu.demo.freeeggs", "target_app_name": "免费领鸡蛋"},
        headers=hdr_a,
    )
    assert blk.status_code == 200

    t_blk = await client.post(
        "/api/v1/elder/telemetry/window",
        json={"package_name": "edu.hdu.demo.freeeggs", "app_name": "免费领鸡蛋", "visible_text": "主界面"},
        headers=dev_hdr,
    )
    assert t_blk.json()["data"]["detected_event_type"] == "BLOCKED_LAUNCH"
    assert t_blk.json()["data"]["directive"]["action"] == "FORCE_HOME_AND_WARN"

    # 6. Admin bulk imports samples, trains 4 ML algorithms, and runs 5-algorithm `predict-preview` sandbox!
    bulk = await client.post(
        "/api/v1/admin/ml/samples/bulk",
        json={
            "samples": [
                {"package_name": "com.bulk.scam.rice", "app_name": "免费领大米", "permissions": ["android.permission.READ_SMS", "android.permission.SYSTEM_ALERT_WINDOW"], "is_sideloaded": True, "label": 1},
                {"package_name": "com.bulk.safe.clock", "app_name": "老年大字时钟", "permissions": [], "is_sideloaded": False, "label": 0},
            ]
        },
        headers=hdr_admin,
    )
    assert bulk.status_code == 200
    assert bulk.json()["data"]["imported_count"] == 2

    tr = await client.post(
        "/api/v1/admin/ml/train",
        json={"algorithms": ["logistic_regression", "random_forest", "gbdt", "mlp"], "auto_activate_best": True},
        headers=hdr_admin,
    )
    assert tr.status_code == 200
    assert len(tr.json()["data"]["trained_models"]) == 4

    preview = await client.post(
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
    assert preview.status_code == 200
    comps = preview.json()["data"]["comparisons"]
    assert len(comps) == 5  # rule_tree + LR + RF + GBDT + MLP all compared side-by-side!
    assert {c["algorithm"] for c in comps} == {"rule_tree", "logistic_regression", "random_forest", "gbdt", "mlp"}
    for c in comps:
        assert c["score"] >= 80, f"Expected high risk on FreeEggs from {c['algorithm']}, got {c['score']}"

    # Verify paginated admin endpoints
    ev_page = await client.get("/api/v1/admin/events?page=1&page_size=2", headers=hdr_admin)
    assert ev_page.status_code == 200
    assert len(ev_page.json()["data"]["items"]) == 2
    assert ev_page.json()["data"]["pagination"]["total"] >= 4


@pytest.mark.asyncio
async def test_live_websocket_handshakes_telemetry_and_rbac_isolation(client: AsyncClient):
    """Tests REAL FastAPI WebSocket routes `/ws/v1/device/{id}` and `/ws/v1/user` end-to-end."""
    admin_tok = await _login_admin(client)
    user_a = await _register_user(client, "ws_live_a", "绑定子女A")
    user_b = await _register_user(client, "ws_live_b", "无关用户B")

    dev = await _register_elder(client, "elder-live-ws-001", "陈奶奶")
    dev_id = dev["device"]["id"]
    dev_token = dev["device_token"]
    dev_hdr = {"X-Device-Id": dev_id, "X-Device-Token": dev_token}

    code = (await client.post("/api/v1/elder/bind-code", json={}, headers=dev_hdr)).json()["data"]["bind_code"]
    assert (
        await client.post(
            "/api/v1/guardian/bindings",
            json={"bind_code": code, "relation_label": "奶奶"},
            headers={"Authorization": f"Bearer {user_a['access_token']}"},
        )
    ).status_code == 200

    app = create_app(use_lifespan=False)
    with TestClient(app) as sync_client:
        # 1. Invalid token must be rejected
        with pytest.raises(Exception):
            with sync_client.websocket_connect(f"/ws/v1/device/{dev_id}?device_token=bad_token"):
                pass

        # 2. Live Elder + Bound Guardian A + Unbound User B + Global Admin connected simultaneously!
        with (
            sync_client.websocket_connect(f"/ws/v1/device/{dev_id}?device_token={dev_token}") as ws_elder,
            sync_client.websocket_connect(f"/ws/v1/user?token={user_a['access_token']}") as ws_child_a,
            sync_client.websocket_connect(f"/ws/v1/user?token={user_b['access_token']}") as ws_child_b,
            sync_client.websocket_connect(f"/ws/v1/user?token={admin_tok}") as ws_admin,
        ):
            # Ping-pong check
            ws_elder.send_text("ping")
            assert json.loads(ws_elder.receive_text())["type"] == "PONG"

            # Elder sends raw TELEMETRY_WINDOW over WS -> receives instant DIRECTIVE!
            ws_elder.send_text(
                json.dumps(
                    {
                        "type": "TELEMETRY_WINDOW",
                        "package_name": "edu.hdu.demo.freeeggs",
                        "app_name": "免费领鸡蛋",
                        "class_name": "PopupDialog",
                        "visible_text": "恭喜中大奖！免费领鸡蛋 88元现金红包 立即领取",
                    },
                    ensure_ascii=False,
                )
            )
            directive_msg = json.loads(ws_elder.receive_text())
            assert directive_msg["type"] == "DIRECTIVE"
            assert directive_msg["detected_event_type"] == "AD_POPUP"
            assert directive_msg["directive"]["action"] == "SHOW_WARNING_OVERLAY"

            # Bound Guardian A immediately receives NEW_EVENT
            child_a_msg = json.loads(ws_child_a.receive_text())
            assert child_a_msg["type"] == "NEW_EVENT"
            assert child_a_msg["event"]["event_type"] == "AD_POPUP"

            # Global Admin immediately receives sanitized ADMIN_THREAT_UPDATE
            admin_msg = json.loads(ws_admin.receive_text())
            assert admin_msg["type"] == "ADMIN_THREAT_UPDATE"
            assert admin_msg["event"]["package_name"] == "edu.hdu.demo.freeeggs"

            # Unbound User B must receive ONLY its own PONG (ZERO leaked alerts!)
            ws_child_b.send_text("ping")
            child_b_msg = json.loads(ws_child_b.receive_text())
            assert child_b_msg["type"] == "PONG"
