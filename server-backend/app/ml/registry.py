"""
ML Model Registry, Training Pipeline, Multi-Algorithm Benchmarking & Hot-Swap Manager.
Connects `app_feature_samples` (Dedicated Feature Library) <-> `ml_model_versions` (Model Registry).
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

import joblib
import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.ml.features import (
    FEATURE_SCHEMA_VERSION,
    compute_sample_hash,
    extract_feature_dict,
    vector_from_dict,
)
from app.ml.scorers import (
    BaseRiskScorer,
    RuleTreeScorer,
    SklearnRiskScorer,
    SUPPORTED_TRAINABLE_ALGORITHMS,
    build_sklearn_estimator,
    extract_estimator_importances,
)
from app.models.entities import AdminAuditLog, AppFeatureSample, MlModelVersion

SOURCE_PRIORITY = {
    "SEED_CORPUS": 1,
    "USER_FEEDBACK": 2,
    "LLM_VERIFIED": 3,
    "ADMIN_CONFIRMED": 4,
}


class ModelRegistry:
    def __init__(self) -> None:
        self._active_scorer: BaseRiskScorer = RuleTreeScorer()
        self._active_model_id: int | None = None

    @property
    def active_scorer(self) -> BaseRiskScorer:
        return self._active_scorer

    @property
    def active_model_id(self) -> int | None:
        return self._active_model_id

    async def load_active_from_db(self, db: AsyncSession) -> BaseRiskScorer:
        stmt = select(MlModelVersion).where(MlModelVersion.is_active.is_(True)).order_by(MlModelVersion.id.desc())
        res = await db.execute(stmt)
        active = res.scalars().first()
        if not active:
            self._active_scorer = RuleTreeScorer()
            self._active_model_id = None
            return self._active_scorer

        self._active_model_id = active.id
        if active.algorithm == "rule_tree":
            self._active_scorer = RuleTreeScorer(model_version=active.version)
            return self._active_scorer

        if active.artifact_path and os.path.exists(active.artifact_path):
            try:
                estimator = joblib.load(active.artifact_path)
                self._active_scorer = SklearnRiskScorer(
                    algorithm=active.algorithm,
                    model_version=active.version,
                    estimator=estimator,
                    feature_importances=active.feature_importances or {},
                )
                return self._active_scorer
            except Exception as exc:
                print(f"[ML Registry Warning] Failed loading {active.artifact_path}, fallback to rule_tree: {exc}")

        self._active_scorer = RuleTreeScorer()
        return self._active_scorer

    async def upsert_feature_sample(
        self,
        db: AsyncSession,
        package_name: str,
        app_name: str,
        permissions: list[str],
        behaviors: list[str],
        is_sideloaded: bool,
        label: int,
        label_source: str,
        sample_weight: float = 1.0,
        is_verified: bool = False,
    ) -> AppFeatureSample:
        feat_dict = extract_feature_dict(app_name, package_name, permissions, behaviors, is_sideloaded)
        s_hash = compute_sample_hash(package_name, app_name, permissions, behaviors, is_sideloaded)

        stmt = select(AppFeatureSample).where(AppFeatureSample.sample_hash == s_hash)
        res = await db.execute(stmt)
        existing = res.scalar_one_or_none()

        if existing:
            # Never downgrade higher-authority ground truth (e.g. ADMIN_CONFIRMED stays authoritative)
            old_prio = SOURCE_PRIORITY.get(existing.label_source, 0)
            new_prio = SOURCE_PRIORITY.get(label_source, 0)
            if new_prio >= old_prio:
                existing.label = int(label)
                existing.label_source = label_source
                existing.sample_weight = Decimal(f"{sample_weight:.2f}")
                existing.is_verified = existing.is_verified or is_verified
                existing.feature_vector = feat_dict
                existing.raw_permissions = list(permissions)
                existing.raw_behaviors = list(behaviors)
            return existing

        sample = AppFeatureSample(
            sample_hash=s_hash,
            package_name=package_name,
            app_name=app_name,
            feature_schema_version=FEATURE_SCHEMA_VERSION,
            feature_vector=feat_dict,
            raw_permissions=list(permissions),
            raw_behaviors=list(behaviors),
            is_sideloaded=bool(is_sideloaded),
            label=int(label),
            label_source=label_source,
            sample_weight=Decimal(f"{sample_weight:.2f}"),
            is_verified=is_verified,
        )
        db.add(sample)
        await db.flush()
        return sample

    async def train_and_register_models(
        self,
        db: AsyncSession,
        algorithms: list[str],
        admin_user_id: uuid.UUID | None = None,
        auto_activate_best: bool = True,
    ) -> dict[str, Any]:
        settings = get_settings()
        os.makedirs(settings.model_artifacts_dir, exist_ok=True)

        valid_algos = [a for a in algorithms if a in SUPPORTED_TRAINABLE_ALGORITHMS]
        if not valid_algos:
            raise ValueError(f"无有效的可训练算法，可选: {list(SUPPORTED_TRAINABLE_ALGORITHMS)}")

        res = await db.execute(select(AppFeatureSample))
        samples = list(res.scalars().all())
        if len(samples) < 10:
            raise ValueError(f"特征样本库样本不足（当前 {len(samples)} 条，至少需要 10 条含正负样本）")

        X = np.vstack([vector_from_dict(s.feature_vector) for s in samples])
        y = np.array([int(s.label) for s in samples], dtype=np.int32)
        weights = np.array([float(s.sample_weight) for s in samples], dtype=np.float64)

        if len(set(y.tolist())) < 2:
            raise ValueError("训练失败：样本库必须同时包含正常样本 (0) 与恶意样本 (1)")

        X_train, X_val, y_train, y_val, w_train, _ = train_test_split(
            X, y, weights, test_size=0.25, random_state=42, stratify=y
        )

        trained_records: list[MlModelVersion] = []
        ts_tag = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")

        for idx, algo in enumerate(valid_algos):
            estimator = build_sklearn_estimator(algo)
            # Fit on split to evaluate holdout generalization metrics
            if algo in ("random_forest", "gbdt"):
                estimator.fit(X_train, y_train, sample_weight=w_train)
            elif algo == "logistic_regression":
                estimator.fit(X_train, y_train, clf__sample_weight=w_train)
            else:
                estimator.fit(X_train, y_train)

            y_pred = estimator.predict(X_val)
            y_prob = estimator.predict_proba(X_val)[:, 1]
            cm = confusion_matrix(y_val, y_pred, labels=[0, 1]).tolist()

            # 5-fold stratified CV F1 for robust comparison
            min_class = int(min(np.sum(y == 0), np.sum(y == 1)))
            cv_f1 = 0.0
            if min_class >= 3:
                n_splits = min(5, min_class)
                skf = StratifiedKFold(n_splits=n_splits, shuffle=True, random_state=42)
                cv_scores = cross_val_score(build_sklearn_estimator(algo), X, y, cv=skf, scoring="f1")
                cv_f1 = round(float(np.mean(cv_scores)), 4)

            metrics = {
                "accuracy": round(float(accuracy_score(y_val, y_pred)), 4),
                "precision": round(float(precision_score(y_val, y_pred, zero_division=0)), 4),
                "recall": round(float(recall_score(y_val, y_pred, zero_division=0)), 4),
                "f1": round(float(f1_score(y_val, y_pred, zero_division=0)), 4),
                "roc_auc": round(float(roc_auc_score(y_val, y_prob)), 4),
                "cv_f1": cv_f1,
                "confusion_matrix": cm,
                "val_size": int(len(y_val)),
            }

            # Re-fit final artifact on ALL samples for production deployment
            final_estimator = build_sklearn_estimator(algo)
            if algo in ("random_forest", "gbdt"):
                final_estimator.fit(X, y, sample_weight=weights)
            elif algo == "logistic_regression":
                final_estimator.fit(X, y, clf__sample_weight=weights)
            else:
                final_estimator.fit(X, y)

            importances = extract_estimator_importances(algo, final_estimator)
            version_name = f"{algo}-{ts_tag}-{idx + 1}"
            artifact_path = os.path.join(settings.model_artifacts_dir, f"{version_name}.joblib")
            joblib.dump(final_estimator, artifact_path)

            record = MlModelVersion(
                algorithm=algo,
                version=version_name,
                feature_schema_version=FEATURE_SCHEMA_VERSION,
                training_sample_count=len(samples),
                metrics=metrics,
                feature_importances=importances,
                artifact_path=artifact_path,
                is_active=False,
                trained_by=admin_user_id,
            )
            db.add(record)
            await db.flush()
            trained_records.append(record)

        # Pick best by (cv_f1, f1, roc_auc)
        best = max(
            trained_records,
            key=lambda r: (r.metrics.get("cv_f1", 0.0), r.metrics.get("f1", 0.0), r.metrics.get("roc_auc", 0.0)),
        )

        if auto_activate_best:
            await self.activate_model(db, best.id, admin_user_id, log_action=False)

        db.add(
            AdminAuditLog(
                admin_user_id=admin_user_id,
                action="TRAIN_ML",
                target_type="ml_model_versions",
                target_id=str(best.id),
                before_state={},
                after_state={
                    "algorithms": valid_algos,
                    "sample_count": len(samples),
                    "best_model_id": best.id,
                    "best_version": best.version,
                    "auto_activated": auto_activate_best,
                },
            )
        )
        await db.flush()

        return {
            "sample_count": len(samples),
            "trained_models": trained_records,
            "best_model_id": best.id,
        }

    async def activate_model(
        self,
        db: AsyncSession,
        model_id: int,
        admin_user_id: uuid.UUID | None = None,
        log_action: bool = True,
    ) -> MlModelVersion:
        target = await db.get(MlModelVersion, model_id)
        if not target:
            raise ValueError(f"模型版本 ID={model_id} 不存在")

        prev_version = self._active_scorer.model_version
        await db.execute(update(MlModelVersion).values(is_active=False))
        target.is_active = True
        await db.flush()
        await self.load_active_from_db(db)

        if log_action:
            db.add(
                AdminAuditLog(
                    admin_user_id=admin_user_id,
                    action="ACTIVATE_ML",
                    target_type="ml_model_versions",
                    target_id=str(target.id),
                    before_state={"active_version": prev_version},
                    after_state={"active_version": target.version, "algorithm": target.algorithm},
                )
            )
            await db.flush()
        return target

    async def predict_preview_all_models(
        self,
        db: AsyncSession,
        app_name: str,
        package_name: str,
        permissions: list[str],
        behaviors: list[str],
        is_sideloaded: bool,
    ) -> dict[str, Any]:
        """Runs the latest registered model of EACH algorithm (rule_tree / LR / RF / GBDT / MLP) side-by-side."""
        feat_dict = extract_feature_dict(app_name, package_name, permissions, behaviors, is_sideloaded)
        rows = list((await db.execute(select(MlModelVersion).order_by(MlModelVersion.id.desc()))).scalars().all())

        latest_by_algo: dict[str, MlModelVersion] = {}
        for r in rows:
            if r.algorithm not in latest_by_algo:
                latest_by_algo[r.algorithm] = r

        comparisons: list[dict[str, Any]] = []

        # Always include rule_tree baseline
        rt = RuleTreeScorer(model_version=latest_by_algo["rule_tree"].version if "rule_tree" in latest_by_algo else "rule-tree-v1")
        rt_pred = rt.predict(app_name, package_name, feat_dict)
        comparisons.append(
            {
                "algorithm": rt_pred.algorithm,
                "model_version": rt_pred.model_version,
                "is_active": self._active_scorer.algorithm == "rule_tree",
                "score": rt_pred.score,
                "probability": rt_pred.probability,
                "explanations": rt_pred.explanations,
            }
        )

        for algo in SUPPORTED_TRAINABLE_ALGORITHMS:
            rec = latest_by_algo.get(algo)
            if not rec or not rec.artifact_path or not os.path.exists(rec.artifact_path):
                continue
            try:
                est = joblib.load(rec.artifact_path)
                scorer = SklearnRiskScorer(
                    algorithm=rec.algorithm,
                    model_version=rec.version,
                    estimator=est,
                    feature_importances=rec.feature_importances or {},
                )
                pred = scorer.predict(app_name, package_name, feat_dict)
                comparisons.append(
                    {
                        "algorithm": pred.algorithm,
                        "model_version": pred.model_version,
                        "is_active": bool(rec.is_active),
                        "score": pred.score,
                        "probability": pred.probability,
                        "explanations": pred.explanations,
                    }
                )
            except Exception:
                continue

        return {
            "app_name": app_name,
            "package_name": package_name,
            "feature_vector": feat_dict,
            "active_algorithm": self._active_scorer.algorithm,
            "comparisons": comparisons,
        }


model_registry = ModelRegistry()
