"""
Comprehensive 3-Benchmark & 5-Experiment Ablation Evaluation Suite for SilverGuard ML v2 (40-dim).
Evaluates:
  - Benchmark 1: UCI NATICUSdroid Strictly Deduplicated Holdout (20% unseen real Android apps)
  - Benchmark 2: 100 Completely Unseen Chinese Elder Hard Holdout Apps (with per-subset Recall & FPR)
  - Benchmark 3: 5-Experiment Ablation Study + Three-Zone Two-Stage ML/LLM Funnel Cost Simulation
Saves structured JSON report to `artifacts/ml_benchmark_v2.json`.

Usage:
  uv run python scripts/benchmark_ml.py
"""
from __future__ import annotations

import json
import os
import sys
import time
from typing import Any

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.ml.chinese_hard_eval import CHINESE_HARD_EVAL_SAMPLES
from app.ml.features import FEATURE_LABELS_ZH, FEATURE_NAMES, extract_feature_dict, vector_from_dict
from app.ml.naticus_etl import load_and_clean_naticusdroid, summarize_etl
from app.ml.scorers import (
    RuleTreeScorer,
    SUPPORTED_TRAINABLE_ALGORITHMS,
    extract_estimator_importances,
    fit_estimator_with_weights,
)
from app.ml.seed_corpus import SEED_APP_SAMPLES


def _featurize_items(items: list[dict[str, Any]], has_semantic_context: bool) -> tuple[np.ndarray, np.ndarray]:
    X = np.vstack(
        [
            vector_from_dict(
                extract_feature_dict(
                    it["app_name"],
                    it["package_name"],
                    it["permissions"],
                    it.get("behaviors", []),
                    bool(it.get("is_sideloaded", False)),
                    has_semantic_context=has_semantic_context,
                )
            )
            for it in items
        ]
    )
    y = np.array([int(it["label"]) for it in items], dtype=np.int32)
    return X, y


def _predict_rule_tree(items: list[dict[str, Any]], has_semantic_context: bool) -> tuple[np.ndarray, float]:
    rt = RuleTreeScorer()
    t0 = time.perf_counter()
    probs = []
    for it in items:
        fd = extract_feature_dict(
            it["app_name"],
            it["package_name"],
            it["permissions"],
            it.get("behaviors", []),
            bool(it.get("is_sideloaded", False)),
            has_semantic_context=has_semantic_context,
        )
        probs.append(rt.predict(it["app_name"], it["package_name"], fd).probability)
    infer_ms = ((time.perf_counter() - t0) * 1000.0) / max(1, len(items))
    return np.array(probs, dtype=np.float64), infer_ms


def _eval_probs(y_true: np.ndarray, y_prob: np.ndarray, infer_ms: float) -> dict[str, Any]:
    y_pred = (y_prob >= 0.5).astype(np.int32)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel()
    fpr = float(fp) / max(1.0, float(fp + tn))
    return {
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "brier": round(float(brier_score_loss(y_true, y_prob)), 4),
        "fpr": round(fpr, 4),
        "infer_ms": round(infer_ms, 4),
        "cm": cm.tolist(),
    }


def _subset_diagnostics(items: list[dict[str, Any]], y_prob: np.ndarray) -> dict[str, Any]:
    by_sub: dict[str, list[tuple[int, float]]] = {}
    for it, p in zip(items, y_prob):
        by_sub.setdefault(it["subset"], []).append((int(it["label"]), float(p)))

    out: dict[str, Any] = {}
    for sub, pairs in by_sub.items():
        y_t = np.array([a for a, _ in pairs])
        probs = np.array([b for _, b in pairs])
        preds = (probs >= 0.5).astype(np.int32)
        if y_t[0] == 1:
            out[sub] = {
                "count": len(pairs),
                "recall": round(float(np.mean(preds == 1)), 4),
                "avg_score": round(float(np.mean(probs) * 100.0), 1),
            }
        else:
            out[sub] = {
                "count": len(pairs),
                "fpr": round(float(np.mean(preds == 1)), 4),
                "avg_score": round(float(np.mean(probs) * 100.0), 1),
            }
    return out


def _funnel_analysis(y_true: np.ndarray, y_prob: np.ndarray, t_low: int = 35, t_high: int = 85) -> dict[str, Any]:
    scores = np.round(y_prob * 100.0)
    safe_mask = scores < t_low
    gray_mask = (scores >= t_low) & (scores < t_high)
    high_mask = scores >= t_high

    n = len(y_true)
    safe_pct = float(np.mean(safe_mask) * 100.0)
    gray_pct = float(np.mean(gray_mask) * 100.0)
    high_pct = float(np.mean(high_mask) * 100.0)

    # Raw Stage-1 errors and how many fall into Gray Zone (caught by Stage-2 LLM!)
    raw_pred = (scores >= 50).astype(np.int32)
    err_mask = raw_pred != y_true
    total_err = int(np.sum(err_mask))
    err_in_gray = int(np.sum(err_mask & gray_mask))

    # Direct zone precision/accuracy (outside gray zone, 0-Token decisions)
    direct_mask = safe_mask | high_mask
    direct_acc = (
        float(np.mean(((scores[direct_mask] >= t_high).astype(np.int32)) == y_true[direct_mask]))
        if np.any(direct_mask)
        else 1.0
    )

    return {
        "t_low": t_low,
        "t_high": t_high,
        "safe_direct_pct": round(safe_pct, 2),
        "gray_llm_pct": round(gray_pct, 2),
        "high_direct_pct": round(high_pct, 2),
        "token_saved_pct": round(100.0 - gray_pct, 2),
        "direct_zone_accuracy": round(direct_acc, 4),
        "stage1_total_errors": total_err,
        "errors_routed_to_gray_llm": err_in_gray,
        "gray_error_capture_pct": round((err_in_gray / max(1, total_err)) * 100.0, 1) if total_err > 0 else 100.0,
    }


def main() -> None:
    csv_path = os.path.join("artifacts", "datasets", "naticusdroid.csv")
    etl = load_and_clean_naticusdroid(csv_path, purity_threshold=0.85)
    etl_summary = summarize_etl(etl)

    pub_dicts = [
        {
            "package_name": s.package_name,
            "app_name": s.app_name,
            "permissions": s.permissions,
            "behaviors": [],
            "is_sideloaded": False,
            "label": s.label,
        }
        for s in etl.clean_samples
    ]
    X_pub, y_pub = _featurize_items(pub_dicts, has_semantic_context=False)
    idx_all = np.arange(len(pub_dicts))
    tr_idx, te_idx = train_test_split(idx_all, test_size=0.20, random_state=42, stratify=y_pub)

    pub_train_items = [pub_dicts[i] for i in tr_idx]
    pub_test_items = [pub_dicts[i] for i in te_idx]
    X_pub_tr, y_pub_tr = X_pub[tr_idx], y_pub[tr_idx]
    X_pub_te, y_pub_te = X_pub[te_idx], y_pub[te_idx]

    X_zh_tr, y_zh_tr = _featurize_items(SEED_APP_SAMPLES, has_semantic_context=True)
    X_zh_eval, y_zh_eval = _featurize_items(CHINESE_HARD_EVAL_SAMPLES, has_semantic_context=True)

    # Dual-source weighted training matrix (PUBLIC_DATASET w=0.50 + Chinese SEED_CORPUS w=2.50)
    X_dual = np.vstack([X_pub_tr, X_zh_tr])
    y_dual = np.concatenate([y_pub_tr, y_zh_tr])
    w_dual = np.concatenate([np.full(len(y_pub_tr), 0.50), np.full(len(y_zh_tr), 2.50)])

    report: dict[str, Any] = {
        "etl_summary": etl_summary,
        "train_sizes": {
            "naticus_train": int(len(y_pub_tr)),
            "naticus_holdout": int(len(y_pub_te)),
            "chinese_seed_train": int(len(y_zh_tr)),
            "chinese_hard_eval": int(len(y_zh_eval)),
            "feature_dim": len(FEATURE_NAMES),
        },
        "benchmark1_naticus_holdout": {},
        "benchmark2_chinese_hard_eval": {},
        "benchmark2_subset_diagnostics": {},
        "ablation_study": {},
        "funnel_simulation": {},
        "top_features_gbdt": [],
    }

    print("=" * 84)
    print("SilverGuard ML v2 (40-dim) · 3-Benchmark & Ablation Report")
    print("=" * 84)
    print("ETL:", json.dumps(etl_summary, ensure_ascii=False))

    # --- RuleTree v2 ---
    rt_pub_prob, rt_pub_ms = _predict_rule_tree(pub_test_items, has_semantic_context=False)
    rt_zh_prob, rt_zh_ms = _predict_rule_tree(CHINESE_HARD_EVAL_SAMPLES, has_semantic_context=True)
    report["benchmark1_naticus_holdout"]["rule_tree"] = _eval_probs(y_pub_te, rt_pub_prob, rt_pub_ms)
    report["benchmark2_chinese_hard_eval"]["rule_tree"] = _eval_probs(y_zh_eval, rt_zh_prob, rt_zh_ms)
    report["benchmark2_subset_diagnostics"]["rule_tree"] = _subset_diagnostics(CHINESE_HARD_EVAL_SAMPLES, rt_zh_prob)

    # --- Trainable 4 Algorithms on Dual-Source v2 ---
    trained_models: dict[str, Any] = {}
    for algo in SUPPORTED_TRAINABLE_ALGORITHMS:
        t0 = time.perf_counter()
        est = fit_estimator_with_weights(algo, X_dual, y_dual, w_dual, calibrate=True)
        train_sec = round(time.perf_counter() - t0, 2)
        trained_models[algo] = est

        t_p0 = time.perf_counter()
        p_pub = est.predict_proba(X_pub_te)[:, 1]
        ms_pub = ((time.perf_counter() - t_p0) * 1000.0) / max(1, len(y_pub_te))

        t_z0 = time.perf_counter()
        p_zh = est.predict_proba(X_zh_eval)[:, 1]
        ms_zh = ((time.perf_counter() - t_z0) * 1000.0) / max(1, len(y_zh_eval))

        m1 = _eval_probs(y_pub_te, p_pub, ms_pub)
        m1["train_sec"] = train_sec
        m2 = _eval_probs(y_zh_eval, p_zh, ms_zh)
        m2["train_sec"] = train_sec

        report["benchmark1_naticus_holdout"][algo] = m1
        report["benchmark2_chinese_hard_eval"][algo] = m2
        report["benchmark2_subset_diagnostics"][algo] = _subset_diagnostics(CHINESE_HARD_EVAL_SAMPLES, p_zh)
        report["funnel_simulation"][algo] = {
            "naticus_holdout": _funnel_analysis(y_pub_te, p_pub),
            "chinese_hard_eval": _funnel_analysis(y_zh_eval, p_zh),
        }

    # --- Ablation Study (using GBDT as consistent backbone) ---
    # Exp A: RuleTree baseline (already computed)
    report["ablation_study"]["exp_a_rule_tree_v2"] = {
        "naticus": report["benchmark1_naticus_holdout"]["rule_tree"],
        "chinese_hard": report["benchmark2_chinese_hard_eval"]["rule_tree"],
    }

    # Exp B: GBDT trained ONLY on NATICUSdroid pure permissions (NO Chinese semantic corpus)
    est_pub_only = fit_estimator_with_weights("gbdt", X_pub_tr, y_pub_tr, None, calibrate=True)
    p_b_nat = est_pub_only.predict_proba(X_pub_te)[:, 1]
    p_b_zh = est_pub_only.predict_proba(X_zh_eval)[:, 1]
    report["ablation_study"]["exp_b_naticus_only_gbdt"] = {
        "naticus": _eval_probs(y_pub_te, p_b_nat, 0.0),
        "chinese_hard": _eval_probs(y_zh_eval, p_b_zh, 0.0),
        "chinese_subsets": _subset_diagnostics(CHINESE_HARD_EVAL_SAMPLES, p_b_zh),
    }

    # Exp C: GBDT trained ONLY on old-style small 60-sample corpus (30 R1 bait sideload + 30 B2 clean)
    legacy60 = [s for s in SEED_APP_SAMPLES if s["cohort"] == "R1_BAIT_SIDELOAD"][:30] + [
        s for s in SEED_APP_SAMPLES if s["cohort"] == "B2_CLEAN_UTILITY"
    ][:30]
    X_leg, y_leg = _featurize_items(legacy60, has_semantic_context=True)
    est_leg = fit_estimator_with_weights("gbdt", X_leg, y_leg, None, calibrate=False)
    p_c_nat = est_leg.predict_proba(X_pub_te)[:, 1]
    p_c_zh = est_leg.predict_proba(X_zh_eval)[:, 1]
    report["ablation_study"]["exp_c_legacy60_only_gbdt"] = {
        "naticus": _eval_probs(y_pub_te, p_c_nat, 0.0),
        "chinese_hard": _eval_probs(y_zh_eval, p_c_zh, 0.0),
        "chinese_subsets": _subset_diagnostics(CHINESE_HARD_EVAL_SAMPLES, p_c_zh),
    }

    # Exp D: Dual-source FeatureVector v2 GBDT (NATICUSdroid + 360 Chinese hard corpus)
    report["ablation_study"]["exp_d_dual_source_v2_gbdt"] = {
        "naticus": report["benchmark1_naticus_holdout"]["gbdt"],
        "chinese_hard": report["benchmark2_chinese_hard_eval"]["gbdt"],
        "chinese_subsets": report["benchmark2_subset_diagnostics"]["gbdt"],
    }

    # Top Feature Importances from Dual-Source GBDT
    imp = extract_estimator_importances("gbdt", trained_models["gbdt"])
    top_imp = sorted(imp.items(), key=lambda kv: kv[1], reverse=True)[:15]
    report["top_features_gbdt"] = [
        {"feature": k, "label_zh": FEATURE_LABELS_ZH.get(k, k), "importance": v} for k, v in top_imp
    ]

    # Print formatted tables
    print("\n--- Benchmark 1: UCI NATICUSdroid Deduplicated Holdout (n=" + str(len(y_pub_te)) + ") ---")
    for algo, m in report["benchmark1_naticus_holdout"].items():
        print(
            f"  {algo:20s} | Acc={m['accuracy']:.4f} Prec={m['precision']:.4f} Rec={m['recall']:.4f} "
            f"F1={m['f1']:.4f} AUC={m['roc_auc']:.4f} Brier={m['brier']:.4f} FPR={m['fpr']:.4f} ({m['infer_ms']:.3f}ms)"
        )

    print("\n--- Benchmark 2: Chinese Elder Hard Holdout (n=100, 50 Rogue / 50 Benign) ---")
    for algo, m in report["benchmark2_chinese_hard_eval"].items():
        sub = report["benchmark2_subset_diagnostics"][algo]
        print(
            f"  {algo:20s} | Acc={m['accuracy']:.4f} Rec={m['recall']:.4f} F1={m['f1']:.4f} "
            f"AUC={m['roc_auc']:.4f} FPR={m['fpr']:.4f} | "
            f"StoreAdRec={sub['rogue_store_adware']['recall']:.2f} "
            f"StealthRec={sub['rogue_stealth_util']['recall']:.2f} "
            f"HiPrivFPR={sub['benign_high_priv']['fpr']:.2f}"
        )

    print("\n--- Benchmark 3: Ablation Study (GBDT Backbone) ---")
    for name, ab in report["ablation_study"].items():
        mn = ab["naticus"]
        mz = ab["chinese_hard"]
        print(
            f"  {name:28s} | NATICUS F1={mn['f1']:.4f} AUC={mn['roc_auc']:.4f} | "
            f"ZH-Hard F1={mz['f1']:.4f} Rec={mz['recall']:.4f} FPR={mz['fpr']:.4f}"
        )

    print("\n--- Two-Stage Funnel Simulation (T_low=35 / T_high=85, GBDT) ---")
    print(" ", json.dumps(report["funnel_simulation"]["gbdt"], ensure_ascii=False))

    print("\n--- Top 12 GBDT Feature Importances ---")
    for row in report["top_features_gbdt"][:12]:
        print(f"  {row['feature']:30s} {row['importance']:.4f}  {row['label_zh']}")

    os.makedirs("artifacts", exist_ok=True)
    out_path = os.path.join("artifacts", "ml_benchmark_v2.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"\nSaved JSON benchmark report -> {out_path}")


if __name__ == "__main__":
    main()
