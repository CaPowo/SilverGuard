"""
Import cleaned UCI NATICUSdroid real Android permission samples + 360 Chinese elder domain samples
into PostgreSQL `app_feature_samples` (FeatureVector v2 · 40-dim), and optionally train all 4 ML models.

Usage:
  uv run python scripts/import_naticusdroid.py --train
  uv run python scripts/import_naticusdroid.py --max-public 4000 --train
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import delete, func, select

from app.core.db import dispose_engine, get_session_factory
from app.ml.naticus_etl import load_and_clean_naticusdroid, select_balanced_subset, summarize_etl
from app.ml.registry import model_registry
from app.ml.scorers import SUPPORTED_TRAINABLE_ALGORITHMS
from app.ml.seed_corpus import SEED_APP_SAMPLES
from app.models.entities import AppFeatureSample


async def main() -> None:
    parser = argparse.ArgumentParser(description="Import UCI NATICUSdroid + Chinese elder corpus into SilverGuard PG")
    parser.add_argument(
        "--csv",
        default=os.path.join("artifacts", "datasets", "naticusdroid.csv"),
        help="Path to cached UCI NATICUSdroid CSV (auto-downloaded if missing)",
    )
    parser.add_argument(
        "--max-public",
        type=int,
        default=0,
        help="Maximum clean NATICUSdroid samples to import (0 = ALL clean deduplicated samples)",
    )
    parser.add_argument("--purity", type=float, default=0.85, help="Minimum label purity for conflict filtering")
    parser.add_argument("--public-weight", type=float, default=0.40, help="Sample weight for PUBLIC_DATASET rows")
    parser.add_argument("--chinese-weight", type=float, default=4.50, help="Sample weight for Chinese SEED_CORPUS rows")
    parser.add_argument("--refresh-public", action="store_true", help="Purge and re-import PUBLIC_DATASET & SEED_CORPUS rows cleanly")
    parser.add_argument("--train", action="store_true", help="Train and register all 4 v2 ML models after import")
    args = parser.parse_args()

    print(f"[1/4] Loading & cleaning UCI NATICUSdroid CSV ({args.csv})...")
    etl = load_and_clean_naticusdroid(args.csv, purity_threshold=args.purity)
    summary = summarize_etl(etl)
    print("  ETL Summary:", json.dumps(summary, ensure_ascii=False))

    selected_public = select_balanced_subset(
        etl.clean_samples,
        max_total=args.max_public if args.max_public > 0 else None,
        seed=42,
    )
    public_dicts = [
        {
            "package_name": s.package_name,
            "app_name": s.app_name,
            "permissions": s.permissions,
            "behaviors": s.behaviors,
            "is_sideloaded": s.is_sideloaded,
            "label": s.label,
            "has_semantic_context": False,
        }
        for s in selected_public
    ]

    session_factory = get_session_factory()
    async with session_factory() as db:
        if args.refresh_public:
            del_r = await db.execute(
                delete(AppFeatureSample).where(AppFeatureSample.label_source.in_(["PUBLIC_DATASET", "SEED_CORPUS"]))
            )
            await db.flush()
            print(f"[2/4] Purged old PUBLIC_DATASET + SEED_CORPUS rows: {del_r.rowcount}")
        # Force recompute all remaining rows to latest v2 feature definitions
        all_rem = list((await db.execute(select(AppFeatureSample))).scalars().all())
        from app.ml.features import FEATURE_SCHEMA_VERSION, extract_feature_dict
        for s in all_rem:
            has_sem = s.label_source != "PUBLIC_DATASET" and not s.package_name.lower().startswith("naticus.")
            s.feature_vector = extract_feature_dict(
                s.app_name, s.package_name, s.raw_permissions or [], s.raw_behaviors or [], bool(s.is_sideloaded), has_semantic_context=has_sem
            )
            s.feature_schema_version = FEATURE_SCHEMA_VERSION
        await db.flush()
        print(f"[2/4] Recomputed existing rows to latest v2 features: {len(all_rem)}")

        res_pub = await model_registry.bulk_upsert_samples_fast(
            db=db,
            items=public_dicts,
            label_source="PUBLIC_DATASET",
            sample_weight=args.public_weight,
            is_verified=True,
            has_semantic_context=False,
        )
        print(f"[3/4] PUBLIC_DATASET upsert: {res_pub}")

        res_zh = await model_registry.bulk_upsert_samples_fast(
            db=db,
            items=SEED_APP_SAMPLES,
            label_source="SEED_CORPUS",
            sample_weight=args.chinese_weight,
            is_verified=True,
            has_semantic_context=True,
        )
        print(f"      SEED_CORPUS (360 Chinese) upsert: {res_zh}")

        await db.commit()

        # Verify DB counts by source
        src_rows = (
            await db.execute(
                select(AppFeatureSample.label_source, AppFeatureSample.label, func.count(AppFeatureSample.id))
                .group_by(AppFeatureSample.label_source, AppFeatureSample.label)
                .order_by(AppFeatureSample.label_source, AppFeatureSample.label)
            )
        ).all()
        print("  PG `app_feature_samples` breakdown:")
        total_db = 0
        for src, lbl, cnt in src_rows:
            total_db += int(cnt)
            print(f"    - {src:16s} label={lbl}: {cnt}")
        print(f"    TOTAL IN DB: {total_db}")

        if args.train:
            print(f"[4/4] Training 4 calibrated v2 algorithms ({list(SUPPORTED_TRAINABLE_ALGORITHMS)})...")
            train_res = await model_registry.train_and_register_models(
                db=db,
                algorithms=list(SUPPORTED_TRAINABLE_ALGORITHMS),
                admin_user_id=None,
                auto_activate_best=True,
            )
            await db.commit()
            print(f"  Active model: {model_registry.active_scorer.algorithm} ({model_registry.active_scorer.model_version})")
            for m in train_res["trained_models"]:
                mm = m.metrics
                print(
                    f"    - {m.algorithm:20s} | acc={mm['accuracy']:.4f} f1={mm['f1']:.4f} "
                    f"cv_f1={mm['cv_f1']:.4f} auc={mm['roc_auc']:.4f} brier={mm['brier_score']:.4f} "
                    f"fpr={mm['fpr']:.4f} train={mm['train_sec']}s"
                )


    await dispose_engine()


if __name__ == "__main__":
    asyncio.run(main())
