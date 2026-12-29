"""
Comprehensive End-to-End Backend Test Suite:
  1. Health, communities & 15-table bootstrap (admin + 60 seed samples + rule_tree baseline)
  2. Multi-user JWT Auth, refresh rotation & logout revocation
  3. Elder device registration + 10-min TTL 6-digit bind code (one-time consume & force refresh)
  4. Strict Multi-User RBAC Isolation (403 on unbound devices & /api/admin/*)
  5. Two-Stage / Three-Zone Hybrid Detection + Dual-Level L1/L2 Cache 0-Token reuse
  6. Dedicated Feature Sample Library + 4 Sklearn ML Algorithms Training, Benchmarking & Hot-Swap
  7. Dynamic Event 6s Throttle + Community Threat Intelligence Aggregation + Admin Verdict Short-Circuit
  8. Remote Command Dispatch (VOICE_WARN / BLOCK_APP) & Device ACK Lifecycle
"""
from __future__ import annotations

import pytest
from httpx import AsyncClient

from app.core.config import get_settings


async def _login_admin(client: AsyncClient) -> str:
    s = get_settings()
    r = await client.post(
        "/api/auth/login",
        json={"username": s.admin_init_username, "password": s.admin_init_password, "client_type": "web"},
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["user"]["role"] == "ADMIN"
    return data["access_token"]


async def _register_user(client: AsyncClient, username: str, display_name: str) -> dict:
    r = await client.post(
        "/api/auth/register",
        json={"username": username, "password": "StrongPass123", "display_name": display_name},
    )
    assert r.status_code == 201, r.text
    return r.json()


async def _register_elder_device(client: AsyncClient, uid: str, elder_name: str = "张阿姨") -> dict:
    r = await client.post(
        "/api/devices/register",
        json={"device_uid": uid, "elder_name": elder_name, "device_model": "Pixel 8", "os_version": "Android 15"},
    )
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.asyncio
async def test_health_auth_and_session_lifecycle(client: AsyncClient):
    h = await client.get("/api/health")
    assert h.status_code == 200
    hd = h.json()
    assert hd["ok"] is True
    assert hd["database_ok"] is True
    assert hd["active_algorithm"] == "rule_tree"

    comms = await client.get("/api/communities")
    assert comms.status_code == 200
    assert len(comms.json()["communities"]) >= 1

    # Register normal user (must always be USER)
    reg = await _register_user(client, "son_alice", "女儿小丽")
    assert reg["user"]["role"] == "USER"
    access = reg["access_token"]
    refresh = reg["refresh_token"]

    me = await client.get("/api/auth/me", headers={"Authorization": f"Bearer {access}"})
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "son_alice"

    # Refresh token rotation
    ref = await client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert ref.status_code == 200
    new_refresh = ref.json()["refresh_token"]
    assert new_refresh != refresh

    # Old refresh token must be rejected
    old_ref = await client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert old_ref.status_code == 401

    # Logout revokes new refresh token
    out = await client.post(
        "/api/auth/logout",
        json={"refresh_token": new_refresh},
        headers={"Authorization": f"Bearer {ref.json()['access_token']}"},
    )
    assert out.status_code == 200
    after_logout = await client.post("/api/auth/refresh", json={"refresh_token": new_refresh})
    assert after_logout.status_code == 401


@pytest.mark.asyncio
async def test_bind_code_ttl_onetime_and_multiuser_rbac_isolation(client: AsyncClient):
    user_a = await _register_user(client, "child_a", "大儿子")
    user_b = await _register_user(client, "child_b", "陌生人B")
    hdr_a = {"Authorization": f"Bearer {user_a['access_token']}"}
    hdr_b = {"Authorization": f"Bearer {user_b['access_token']}"}

    dev = await _register_elder_device(client, "elder-device-uid-001", "王奶奶")
    dev_id = dev["device"]["id"]
    dev_hdr = {"X-Device-Id": dev_id, "X-Device-Token": dev["device_token"]}

    # Generate 6-digit 10-min TTL bind code
    c1 = await client.post("/api/devices/bind-code", json={"force_refresh": False}, headers=dev_hdr)
    assert c1.status_code == 200
    code1 = c1.json()["bind_code"]
    assert len(code1) == 6 and code1.isdigit()
    assert 580 <= c1.json()["expires_in"] <= 600

    # Force refresh invalidates old code
    c2 = await client.post("/api/devices/bind-code", json={"force_refresh": True}, headers=dev_hdr)
    code2 = c2.json()["bind_code"]
    old_attempt = await client.post("/api/bindings/bind", json={"bind_code": code1, "relation_label": "奶奶"}, headers=hdr_a)
    assert old_attempt.status_code == 400

    # User A binds successfully using fresh code2
    bind_a = await client.post("/api/bindings/bind", json={"bind_code": code2, "relation_label": "奶奶的手机"}, headers=hdr_a)
    assert bind_a.status_code == 200
    assert bind_a.json()["binding"]["device_id"] == dev_id

    # One-time consumption: User B reusing same code2 MUST fail with 400
    reuse_b = await client.post("/api/bindings/bind", json={"bind_code": code2, "relation_label": "盗绑"}, headers=hdr_b)
    assert reuse_b.status_code == 400

    # Multi-user RBAC Isolation checks
    list_a = await client.get("/api/bindings/devices", headers=hdr_a)
    assert len(list_a.json()["devices"]) == 1
    list_b = await client.get("/api/bindings/devices", headers=hdr_b)
    assert len(list_b.json()["devices"]) == 0

    # User A can inspect overview & send command; User B gets 403 Forbidden
    assert (await client.get(f"/api/devices/{dev_id}/overview", headers=hdr_a)).status_code == 200
    assert (await client.get(f"/api/devices/{dev_id}/overview", headers=hdr_b)).status_code == 403
    assert (
        await client.post(
            f"/api/devices/{dev_id}/commands",
            json={"command_type": "VOICE_WARN", "message": "越权测试"},
            headers=hdr_b,
        )
    ).status_code == 403

    # Normal users CANNOT access Global Admin Intelligence or ML Training endpoints (403)
    assert (await client.get("/api/admin/intelligence/overview", headers=hdr_a)).status_code == 403
    assert (await client.post("/api/admin/ml/train", json={}, headers=hdr_a)).status_code == 403


@pytest.mark.asyncio
async def test_two_stage_detection_ml_training_hotswap_and_community_intel(client: AsyncClient):
    admin_token = await _login_admin(client)
    hdr_admin = {"Authorization": f"Bearer {admin_token}"}

    user_a = await _register_user(client, "guardian_li", "李女士")
    hdr_a = {"Authorization": f"Bearer {user_a['access_token']}"}

    dev = await _register_elder_device(client, "elder-device-uid-002", "李爷爷")
    dev_id = dev["device"]["id"]
    dev_hdr = {"X-Device-Id": dev_id, "X-Device-Token": dev["device_token"]}

    code = (await client.post("/api/devices/bind-code", json={}, headers=dev_hdr)).json()["bind_code"]
    assert (await client.post("/api/bindings/bind", json={"bind_code": code, "relation_label": "爷爷手机"}, headers=hdr_a)).status_code == 200

    scan_payload = {
        "apps": [
            {
                "package_name": "edu.hdu.demo.freeeggs",
                "app_name": "免费领鸡蛋",
                "version_name": "1.0.8",
                "installer_source": "未知来源侧载",
                "is_sideloaded": True,
                "permissions": [
                    "android.permission.READ_SMS",
                    "android.permission.RECEIVE_SMS",
                    "android.permission.READ_CALL_LOG",
                    "android.permission.SYSTEM_ALERT_WINDOW",
                    "android.permission.REQUEST_INSTALL_PACKAGES",
                    "android.permission.RECEIVE_BOOT_COMPLETED",
                ],
                "sensitive_behaviors": ["CLIPBOARD_ACCESS", "开机自启广播"],
                "blacklist_hit": False,
            },
            {
                "package_name": "com.android.calculator2",
                "app_name": "计算器",
                "version_name": "14.0",
                "installer_source": "系统预装",
                "is_sideloaded": False,
                "permissions": [],
                "sensitive_behaviors": [],
                "blacklist_hit": False,
            },
            {
                "package_name": "com.clean.notes.app",
                "app_name": "简易便签",
                "version_name": "2.0",
                "installer_source": "官方商店",
                "is_sideloaded": False,
                "permissions": ["android.permission.INTERNET"],
                "sensitive_behaviors": [],
                "blacklist_hit": False,
            },
        ]
    }

    # 1. First scan with cold-start rule_tree baseline
    s1 = await client.post("/api/devices/apps/scan", json=scan_payload, headers=dev_hdr)
    assert s1.status_code == 200, s1.text
    s1_data = s1.json()
    assert s1_data["high_risk_count"] == 1
    assert s1_data["cost_metrics"]["token_saved_percent"] == pytest.approx(66.7, abs=0.2)
    eggs1 = next(a for a in s1_data["apps"] if a["package_name"] == "edu.hdu.demo.freeeggs")
    assert eggs1["risk_level"] == "CRITICAL"
    assert eggs1["llm_triggered"] is True
    assert eggs1["cache_hit"] is False

    # 2. Second scan hits L1/L2 cache -> 100% Token saved!
    s2 = await client.post("/api/devices/apps/scan", json=scan_payload, headers=dev_hdr)
    assert s2.status_code == 200
    eggs2 = next(a for a in s2.json()["apps"] if a["package_name"] == "edu.hdu.demo.freeeggs")
    assert eggs2["cache_hit"] is True
    assert eggs2["llm_triggered"] is False
    assert s2.json()["cost_metrics"]["token_saved_percent"] == 100.0

    # 3. Admin inspects dedicated feature sample library (60 seed samples) & adds a manual known rogue app
    samp = await client.get("/api/admin/ml/samples", headers=hdr_admin)
    assert samp.status_code == 200
    assert samp.json()["summary"]["total_samples"] >= 60
    assert samp.json()["summary"]["feature_dim"] == 28

    add_s = await client.post(
        "/api/admin/ml/samples",
        json={
            "package_name": "com.known.scam.oil99",
            "app_name": "免费领花生油99元",
            "permissions": ["android.permission.READ_SMS", "android.permission.SYSTEM_ALERT_WINDOW"],
            "behaviors": ["CLIPBOARD_ACCESS"],
            "is_sideloaded": True,
            "label": 1,
        },
        headers=hdr_admin,
    )
    assert add_s.status_code == 200

    # 4. Train & benchmark ALL 4 ML algorithms (LR / RF / GBDT / MLP) on the feature sample library!
    train_r = await client.post(
        "/api/admin/ml/train",
        json={"algorithms": ["logistic_regression", "random_forest", "gbdt", "mlp"], "auto_activate_best": True},
        headers=hdr_admin,
    )
    assert train_r.status_code == 200, train_r.text
    td = train_r.json()
    assert len(td["trained_models"]) == 4
    for m in td["trained_models"]:
        assert m["metrics"]["f1"] >= 0.85, f"Low F1 for {m['algorithm']}: {m['metrics']}"
        assert m["metrics"]["roc_auc"] >= 0.90

    # 5. Hot-swap active model explicitly to GBDT and verify live scan uses GBDT!
    gbdt_model = next(m for m in td["trained_models"] if m["algorithm"] == "gbdt")
    act = await client.post(f"/api/admin/ml/models/{gbdt_model['id']}/activate", headers=hdr_admin)
    assert act.status_code == 200
    assert act.json()["active_algorithm"] == "gbdt"

    s3 = await client.post(
        "/api/devices/apps/scan",
        json={
            "apps": [
                {
                    "package_name": "com.new.rogue.bonus77",
                    "app_name": "免费领鸡蛋现金77",
                    "is_sideloaded": True,
                    "permissions": ["android.permission.READ_SMS", "android.permission.READ_CALL_LOG", "android.permission.SYSTEM_ALERT_WINDOW"],
                    "sensitive_behaviors": ["CLIPBOARD_ACCESS"],
                }
            ]
        },
        headers=dev_hdr,
    )
    assert s3.status_code == 200
    new_rogue = s3.json()["apps"][0]
    assert new_rogue["ml_algorithm"] == "gbdt"
    assert new_rogue["ml_score"] >= 80
    assert new_rogue["risk_level"] in ("HIGH", "CRITICAL")

    # 6. Dynamic event reporting + 6s throttle + Community Threat Intelligence aggregation
    ev1 = await client.post(
        "/api/devices/events/report",
        json={
            "package_name": "edu.hdu.demo.freeeggs",
            "app_name": "免费领鸡蛋",
            "event_type": "SETTINGS_HIJACK",
            "captured_text": "请开启无障碍权限以领取30枚土鸡蛋",
            "jump_chain": "edu.hdu.demo.freeeggs -> com.android.settings",
        },
        headers=dev_hdr,
    )
    assert ev1.status_code == 200
    assert ev1.json()["throttled"] is False
    assert ev1.json()["event"]["risk_level"] == "CRITICAL"

    # Immediate duplicate within 6s must be throttled
    ev_dup = await client.post(
        "/api/devices/events/report",
        json={
            "package_name": "edu.hdu.demo.freeeggs",
            "app_name": "免费领鸡蛋",
            "event_type": "SETTINGS_HIJACK",
            "captured_text": "duplicate",
            "jump_chain": "dup",
        },
        headers=dev_hdr,
    )
    assert ev_dup.status_code == 200
    assert ev_dup.json()["throttled"] is True

    # 7. Admin Global Intelligence Overview + Community Verdict CONFIRMED_ROGUE short-circuit
    intel = await client.get("/api/admin/intelligence/overview", headers=hdr_admin)
    assert intel.status_code == 200
    id_data = intel.json()
    assert id_data["platform_metrics"]["total_devices"] >= 1
    assert id_data["event_type_breakdown"]["SETTINGS_HIJACK"] == 1
    assert any(t["package_name"] == "edu.hdu.demo.freeeggs" for t in id_data["top_threats"])

    verdict = await client.patch(
        "/api/admin/intelligence/threats/edu.hdu.demo.freeeggs",
        json={"community_verdict": "CONFIRMED_ROGUE", "note": "社区实锤诈骗领鸡蛋马甲包"},
        headers=hdr_admin,
    )
    assert verdict.status_code == 200
    assert verdict.json()["threat"]["community_verdict"] == "CONFIRMED_ROGUE"

    # Subsequent scan on a SECOND elder device immediately hits Community Intel (0 Token)!
    dev2 = await _register_elder_device(client, "elder-device-uid-003", "赵阿姨")
    dev2_hdr = {"X-Device-Id": dev2["device"]["id"], "X-Device-Token": dev2["device_token"]}
    s_comm = await client.post(
        "/api/devices/apps/scan",
        json={"apps": [scan_payload["apps"][0]]},
        headers=dev2_hdr,
    )
    assert s_comm.status_code == 200
    assert s_comm.json()["apps"][0]["analysis_engine"] == "community-intel (0-token)"
    assert s_comm.json()["apps"][0]["risk_level"] == "CRITICAL"

    # 8. Guardian remote VOICE_WARN & BLOCK_APP -> Elder pending poll -> ACK -> Heartbeat blocked list
    cmd_r = await client.post(
        f"/api/devices/{dev_id}/commands",
        json={
            "command_type": "BLOCK_APP",
            "target_package": "edu.hdu.demo.freeeggs",
            "target_app_name": "免费领鸡蛋",
            "message": "爷爷别点这个领鸡蛋软件，我已经帮你拉黑了！",
        },
        headers=hdr_a,
    )
    assert cmd_r.status_code == 200
    cmd_id = cmd_r.json()["command"]["id"]

    pend = await client.get("/api/devices/commands/pending", headers=dev_hdr)
    assert len(pend.json()["commands"]) == 1
    assert (await client.post(f"/api/devices/commands/{cmd_id}/ack", headers=dev_hdr)).status_code == 200

    hb = await client.post("/api/devices/heartbeat", json={"guard_enabled": True}, headers=dev_hdr)
    assert hb.status_code == 200
    assert "edu.hdu.demo.freeeggs" in hb.json()["blocked_packages"]

    # Verify admin audit logs captured TRAIN_ML, ACTIVATE_ML, VERDICT_THREAT
    audit_logs = await client.get("/api/admin/audit-logs", headers=hdr_admin)
    actions = {log["action"] for log in audit_logs.json()["logs"]}
    assert {"TRAIN_ML", "ACTIVATE_ML", "VERDICT_THREAT"}.issubset(actions)


@pytest.mark.asyncio
async def test_websocket_rbac_routing_isolation(client: AsyncClient):
    """Verifies ws_manager routes events ONLY to bound guardians and global admins, never to unbound users."""
    import uuid
    from app.core.db import get_session_factory
    from app.services.ws_manager import ws_manager

    class DummyWS:
        def __init__(self):
            self.messages: list[str] = []

        async def accept(self):
            pass

        async def send_text(self, text: str):
            self.messages.append(text)

    admin_token = await _login_admin(client)
    admin_me = (await client.get("/api/auth/me", headers={"Authorization": f"Bearer {admin_token}"})).json()["user"]

    user_a = await _register_user(client, "ws_user_a", "绑定子女A")
    user_b = await _register_user(client, "ws_user_b", "未绑定用户B")

    dev = await _register_elder_device(client, "elder-ws-uid-001", "陈奶奶")
    dev_id = dev["device"]["id"]
    dev_hdr = {"X-Device-Id": dev_id, "X-Device-Token": dev["device_token"]}

    code = (await client.post("/api/devices/bind-code", json={}, headers=dev_hdr)).json()["bind_code"]
    assert (
        await client.post(
            "/api/bindings/bind",
            json={"bind_code": code, "relation_label": "奶奶"},
            headers={"Authorization": f"Bearer {user_a['access_token']}"},
        )
    ).status_code == 200

    ws_a, ws_b, ws_admin = DummyWS(), DummyWS(), DummyWS()
    await ws_manager.connect_user(user_a["user"]["id"], "USER", ws_a)  # type: ignore[arg-type]
    await ws_manager.connect_user(user_b["user"]["id"], "USER", ws_b)  # type: ignore[arg-type]
    await ws_manager.connect_user(admin_me["id"], "ADMIN", ws_admin)  # type: ignore[arg-type]

    try:
        ev = await client.post(
            "/api/devices/events/report",
            json={
                "package_name": "edu.hdu.demo.freeeggs",
                "app_name": "免费领鸡蛋",
                "event_type": "AD_POPUP",
                "captured_text": "恭喜中大奖免费领鸡蛋",
                "jump_chain": "",
            },
            headers=dev_hdr,
        )
        assert ev.status_code == 200
        assert len(ws_a.messages) == 1
        assert "NEW_EVENT" in ws_a.messages[0]
        assert len(ws_b.messages) == 0, "Unbound user B MUST NOT receive device alerts!"
        assert len(ws_admin.messages) == 1
        assert "ADMIN_THREAT_UPDATE" in ws_admin.messages[0]
    finally:
        ws_manager.disconnect_user(user_a["user"]["id"], ws_a)  # type: ignore[arg-type]
        ws_manager.disconnect_user(user_b["user"]["id"], ws_b)  # type: ignore[arg-type]
        ws_manager.disconnect_user(admin_me["id"], ws_admin)  # type: ignore[arg-type]

