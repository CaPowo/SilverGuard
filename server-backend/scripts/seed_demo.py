"""
Development Demo Data Seeder for SilverGuard (idempotent).
Populates 2 communities, 2 family guardian accounts, 3 elder devices, static scans,
dynamic hijack/popup events, and triggers 4-algorithm ML training so Web Dashboards have rich live data.

Usage:
    cd server-backend
    uv run python scripts/seed_demo.py
"""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.core.db import dispose_engine, get_session_factory, init_engine
from app.core.security import generate_device_token, hash_password
from app.core.ttl_store import close_ttl_store, init_ttl_store
from app.ml.registry import model_registry
from app.models.entities import Community, DeviceBinding, ElderDevice, User
from app.services.bootstrap import run_startup_bootstrap
from app.services.detection_pipeline import analyze_app_static_pipeline
from app.services.dynamic_brain import evaluate_window_telemetry
from app.services.intelligence import aggregate_threat_intelligence_from_audit, recalculate_device_health_score
from app.models.entities import AppAudit, MlModelVersion, SecurityEvent


async def seed_demo() -> None:
    init_engine()
    init_ttl_store()
    factory = get_session_factory()

    async with factory() as db:
        await run_startup_bootstrap(db)

        # Second community
        c2 = (await db.execute(select(Community).where(Community.code == "DEMO_002"))).scalar_one_or_none()
        if not c2:
            c2 = Community(code="DEMO_002", name="白杨街道银龄社区", city="杭州市", district="钱塘区")
            db.add(c2)
            await db.flush()
        c1 = (await db.execute(select(Community).where(Community.code == "DEMO_001"))).scalar_one()

        # Two demo guardian accounts (password: DemoPass123)
        users = {}
        for uname, dname, cid in [("demo_child_a", "张小明(示范户A)", c1.id), ("demo_child_b", "李婷婷(示范户B)", c2.id)]:
            u = (await db.execute(select(User).where(User.username == uname))).scalar_one_or_none()
            if not u:
                u = User(username=uname, password_hash=hash_password("DemoPass123"), display_name=dname, role="USER", community_id=cid)
                db.add(u)
                await db.flush()
            users[uname] = u

        # Three demo elder devices
        devices = {}
        dev_specs = [
            ("demo-elder-001", "张阿姨", "Huawei Mate 60", "Android 15", c1.id, "demo_child_a", "妈妈的手机"),
            ("demo-elder-002", "张叔叔", "Redmi Note 14", "Android 14", c1.id, "demo_child_a", "爸爸的手机"),
            ("demo-elder-003", "李奶奶", "OPPO Find X8", "Android 15", c2.id, "demo_child_b", "奶奶的手机"),
        ]
        for uid, ename, model, osver, cid, owner_u, label in dev_specs:
            d = (await db.execute(select(ElderDevice).where(ElderDevice.device_uid == uid))).scalar_one_or_none()
            if not d:
                _, th = generate_device_token()
                d = ElderDevice(device_uid=uid, device_token_hash=th, elder_name=ename, device_model=model, os_version=osver, community_id=cid, guard_enabled=True)
                db.add(d)
                await db.flush()
            devices[uid] = d

            b = (await db.execute(select(DeviceBinding).where(DeviceBinding.user_id == users[owner_u].id, DeviceBinding.device_id == d.id))).scalar_one_or_none()
            if not b:
                db.add(DeviceBinding(user_id=users[owner_u].id, device_id=d.id, relation_label=label, bind_role="OWNER", status="ACTIVE"))

        await db.flush()

        # Idempotently train 4 ML models ONLY if no sklearn models exist yet
        admin_u = (await db.execute(select(User).where(User.role == "ADMIN"))).scalars().first()
        trained_exists = (
            await db.execute(select(MlModelVersion.id).where(MlModelVersion.algorithm != "rule_tree").limit(1))
        ).scalar_one_or_none()
        if not trained_exists:
            await model_registry.train_and_register_models(
                db, ["logistic_regression", "random_forest", "gbdt", "mlp"], admin_user_id=admin_u.id if admin_u else None, auto_activate_best=True
            )

        # Seed realistic scans & dynamic detections (idempotent)
        sample_apps = [
            ("edu.hdu.demo.freeeggs", "免费领鸡蛋", True, ["android.permission.READ_SMS", "android.permission.READ_CALL_LOG", "android.permission.SYSTEM_ALERT_WINDOW", "android.permission.REQUEST_INSTALL_PACKAGES"], ["CLIPBOARD_ACCESS", "开机自启广播"]),
            ("com.android.calculator2", "计算器", False, [], []),
            ("com.clean.notes.app", "简易便签", False, ["android.permission.INTERNET"], []),
        ]
        for dev in devices.values():
            for pkg, name, sl, perms, behs in sample_apps:
                ex = (await db.execute(select(AppAudit).where(AppAudit.device_id == dev.id, AppAudit.package_name == pkg))).scalar_one_or_none()
                if ex:
                    continue
                res = await analyze_app_static_pipeline(db, name, pkg, perms, behs, sl)
                au = AppAudit(
                    device_id=dev.id, package_name=pkg, app_name=name, is_sideloaded=sl,
                    permissions=perms, high_risk_perms=res["high_risk_perms"], sensitive_behaviors=behs,
                    ml_score=res["ml_score"], ml_algorithm=res["ml_algorithm"], ml_model_version=res["ml_model_version"],
                    feature_explanations=res["feature_explanations"], llm_triggered=res["llm_triggered"],
                    cache_hit=res["cache_hit"], risk_score=res["risk_score"], risk_level=res["risk_level"],
                    analysis_engine=res["analysis_engine"], summary=res["summary"], mismatch_reason=res["mismatch_reason"],
                    elder_speech=res["elder_speech"], child_advice=res["child_advice"],
                )
                db.add(au)
                await db.flush()
                await aggregate_threat_intelligence_from_audit(db, au)
            await recalculate_device_health_score(db, dev.id)

        ev1_exists = (await db.execute(select(SecurityEvent.id).where(SecurityEvent.device_id == devices["demo-elder-001"].id).limit(1))).scalar_one_or_none()
        if not ev1_exists:
            await evaluate_window_telemetry(
                db, devices["demo-elder-001"], "edu.hdu.demo.freeeggs", "免费领鸡蛋", "Dialog", "恭喜中大奖！免费领鸡蛋 30枚土鸡蛋 立即领取 跳过(9s)"
            )
        ev3_exists = (await db.execute(select(SecurityEvent.id).where(SecurityEvent.device_id == devices["demo-elder-003"].id).limit(1))).scalar_one_or_none()
        if not ev3_exists:
            await evaluate_window_telemetry(
                db, devices["demo-elder-003"], "com.android.settings", "系统设置", "AccessibilitySettings", "无障碍服务 请开启免费领鸡蛋权限", "edu.hdu.demo.freeeggs -> com.android.settings"
            )
        await db.commit()

    await close_ttl_store()
    await dispose_engine()
    print("Demo seed complete! Accounts: demo_child_a / demo_child_b (password: DemoPass123)")


if __name__ == "__main__":
    asyncio.run(seed_demo())
