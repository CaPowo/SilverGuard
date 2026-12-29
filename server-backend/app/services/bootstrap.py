"""
Idempotent Startup Bootstrapper:
  1. Ensures default Community exists (`DEMO_001`)
  2. Ensures initial Global Admin user exists (only if no ADMIN exists yet)
  3. Loads runtime policy from `system_configs`
  4. Seeds 60 balanced app profiles into `app_feature_samples` (if empty)
  5. Ensures baseline `rule_tree` record exists in `ml_model_versions` & loads active scorer
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.ml.registry import model_registry
from app.ml.seed_corpus import SEED_APP_SAMPLES
from app.models.entities import AppFeatureSample, Community, MlModelVersion, User
from app.services.detection_pipeline import load_runtime_policy_from_db


async def run_startup_bootstrap(db: AsyncSession) -> None:
    settings = get_settings()

    # 1. Default Community
    res = await db.execute(select(Community).where(Community.code == settings.default_community_code))
    community = res.scalar_one_or_none()
    if not community:
        community = Community(
            code=settings.default_community_code,
            name=settings.default_community_name,
            city="杭州市",
            district="钱塘区",
        )
        db.add(community)
        await db.flush()

    # 2. Seed initial Global Admin if no ADMIN account exists
    admin_count = int((await db.execute(select(func.count(User.id)).where(User.role == "ADMIN"))).scalar() or 0)
    if admin_count == 0:
        existing_u = (
            await db.execute(select(User).where(User.username == settings.admin_init_username))
        ).scalar_one_or_none()
        if not existing_u:
            db.add(
                User(
                    username=settings.admin_init_username,
                    password_hash=hash_password(settings.admin_init_password),
                    display_name=settings.admin_init_display_name,
                    role="ADMIN",
                    community_id=community.id,
                    is_active=True,
                )
            )
            await db.flush()

    # 3. Load dynamic threshold/LLM policy
    await load_runtime_policy_from_db(db)

    # 4. Seed 60 balanced elder-security feature samples if feature library is empty
    sample_count = int((await db.execute(select(func.count(AppFeatureSample.id)))).scalar() or 0)
    if sample_count == 0:
        for item in SEED_APP_SAMPLES:
            await model_registry.upsert_feature_sample(
                db=db,
                package_name=item["package_name"],
                app_name=item["app_name"],
                permissions=item["permissions"],
                behaviors=item["behaviors"],
                is_sideloaded=item["is_sideloaded"],
                label=item["label"],
                label_source="SEED_CORPUS",
                sample_weight=0.60,
                is_verified=True,
            )

    # 5. Register cold-start baseline `rule_tree` model if no model versions exist
    model_count = int((await db.execute(select(func.count(MlModelVersion.id)))).scalar() or 0)
    if model_count == 0:
        db.add(
            MlModelVersion(
                algorithm="rule_tree",
                version="rule-tree-v1",
                feature_schema_version="v1",
                training_sample_count=0,
                metrics={"note": "冷启动零样本可解释规则决策树基线"},
                feature_importances={},
                artifact_path="",
                is_active=True,
            )
        )
        await db.flush()

    await db.commit()
    await model_registry.load_active_from_db(db)
