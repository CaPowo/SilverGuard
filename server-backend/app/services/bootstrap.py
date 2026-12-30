"""
Idempotent Startup Bootstrapper (16-Table PostgreSQL 18 + Dynamic Policy + Seed ML Corpus v2).
"""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_password
from app.ml.features import FEATURE_SCHEMA_VERSION
from app.ml.registry import model_registry
from app.ml.seed_corpus import SEED_APP_SAMPLES
from app.models.entities import AppFeatureSample, Community, MlModelVersion, User
from app.services.policy_store import load_policy_from_db


async def run_startup_bootstrap(db: AsyncSession) -> None:
    settings = get_settings()

    # 1. Default Community
    community = (
        await db.execute(select(Community).where(Community.code == settings.default_community_code))
    ).scalar_one_or_none()
    if not community:
        community = Community(
            code=settings.default_community_code,
            name=settings.default_community_name,
            city="杭州市",
            district="钱塘区",
        )
        db.add(community)
        await db.flush()

    # 2. Seed initial Global Admin only if zero ADMIN accounts exist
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

    # 3. Load / seed dynamic runtime business policy (`system_configs`)
    await load_policy_from_db(db)

    # 4. Seed 360 balanced Chinese elder-security samples if feature library is empty
    sample_count = int((await db.execute(select(func.count(AppFeatureSample.id)))).scalar() or 0)
    if sample_count == 0:
        await model_registry.bulk_upsert_samples_fast(
            db=db,
            items=SEED_APP_SAMPLES,
            label_source="SEED_CORPUS",
            sample_weight=2.50,
            is_verified=True,
            has_semantic_context=True,
        )

    # 5. Register cold-start baseline `rule_tree` model if no model versions exist
    model_count = int((await db.execute(select(func.count(MlModelVersion.id)))).scalar() or 0)
    if model_count == 0:
        db.add(
            MlModelVersion(
                algorithm="rule_tree",
                version="rule-tree-v2",
                feature_schema_version=FEATURE_SCHEMA_VERSION,
                training_sample_count=0,
                metrics={"note": "冷启动零样本可解释规则决策树基线 (v2 · 40维)"},
                feature_importances={},
                artifact_path="",
                is_active=True,
            )
        )
        await db.flush()

    await db.commit()
    await model_registry.load_active_from_db(db)
