"""
Pluggable Risk Scorers (Strategy Pattern).
Supports 5 algorithms behind one unified BaseRiskScorer interface:
  1. rule_tree           (Zero-shot explicit 4-subtree explainable baseline)
  2. logistic_regression (Linear baseline with L2 regularization & coefficient explanations)
  3. random_forest       (Ensemble tree classifier, robust on small-to-medium feature libraries)
  4. gbdt                (Gradient Boosted Decision Trees, strong non-linear interaction capture)
  5. mlp                 (Multi-Layer Perceptron neural network classifier)
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.features import (
    FEATURE_LABELS_ZH,
    FEATURE_NAMES,
    classify_domain,
    vector_from_dict,
)

SUPPORTED_TRAINABLE_ALGORITHMS = (
    "logistic_regression",
    "random_forest",
    "gbdt",
    "mlp",
)
ALL_ALGORITHMS = ("rule_tree",) + SUPPORTED_TRAINABLE_ALGORITHMS


@dataclass
class ScorePrediction:
    score: int  # 0..100
    probability: float  # 0.0..1.0
    algorithm: str
    model_version: str
    explanations: list[str]
    domain: str


class BaseRiskScorer(ABC):
    algorithm: str
    model_version: str

    @abstractmethod
    def predict(
        self,
        app_name: str,
        package_name: str,
        feat_dict: dict[str, float],
    ) -> ScorePrediction:
        ...


class RuleTreeScorer(BaseRiskScorer):
    """Explicit 4-Subtree Weighted Feature Decision Tree (Cold-Start & Zero-Shot Baseline)."""

    def __init__(self, model_version: str = "rule-tree-v1") -> None:
        self.algorithm = "rule_tree"
        self.model_version = model_version

    def predict(
        self,
        app_name: str,
        package_name: str,
        feat_dict: dict[str, float],
    ) -> ScorePrediction:
        pkg_l = package_name.lower()
        domain = classify_domain(app_name, package_name)
        paths: list[str] = []

        if pkg_l.startswith("edu.hdu.silverguard"):
            return ScorePrediction(
                score=0,
                probability=0.0,
                algorithm=self.algorithm,
                model_version=self.model_version,
                explanations=["[根节点] 命中银龄守护盾官方白名单 -> 直接放行 (0分)"],
                domain="官方亲情守护类",
            )
        if feat_dict.get("is_trusted_prefix", 0.0) > 0:
            return ScorePrediction(
                score=8,
                probability=0.08,
                algorithm=self.algorithm,
                model_version=self.model_version,
                explanations=["[根节点] 命中系统/主流可信包名前缀 -> 低危直出 (8分)"],
                domain="可信生态/系统应用",
            )

        score = 0
        if feat_dict.get("is_sideloaded", 0.0) > 0:
            score += 14
            paths.append("[来源子树] 非官方应用商店侧载安装 (+14)")
        else:
            paths.append("[来源子树] 常规商店/已知渠道安装 (+0)")

        if feat_dict.get("bait_keyword_hits", 0.0) > 0:
            score += 22
            paths.append(f"[命名子树] 命中适老诈骗高频诱饵词「{app_name}」(+22)")

        sms_cnt = int(feat_dict.get("perm_read_sms", 0) + feat_dict.get("perm_receive_sms", 0) + feat_dict.get("perm_send_sms", 0))
        call_cnt = int(feat_dict.get("perm_read_call_log", 0) + feat_dict.get("perm_read_contacts", 0))

        if sms_cnt > 0:
            pts = 24 if sms_cnt >= 2 else 18
            score += pts
            paths.append(f"[隐私子树] 申请短信读取/拦截权限 ({sms_cnt}项) (+{pts})")
        if call_cnt > 0:
            pts = 16 if call_cnt >= 2 else 10
            score += pts
            paths.append(f"[隐私子树] 申请通话记录/通讯录权限 ({call_cnt}项) (+{pts})")
        if feat_dict.get("behavior_clipboard", 0.0) > 0:
            score += 14
            paths.append("[隐私子树] 存在剪贴板探测特征 (+14)")

        if feat_dict.get("perm_accessibility", 0.0) > 0:
            score += 24
            paths.append("[劫持子树] 声明无障碍全局控制权限 (+24)")
        if feat_dict.get("perm_system_alert_window", 0.0) > 0:
            score += 16
            paths.append("[劫持子树] 声明全局悬浮窗弹窗权限 (+16)")
        if feat_dict.get("perm_request_install", 0.0) > 0:
            score += 18
            paths.append("[劫持子树] 声明安装未知应用权限 (+18)")
        if feat_dict.get("behavior_boot_receiver", 0.0) > 0:
            score += 10
            paths.append("[保活子树] 存在开机自启广播组件 (+10)")

        if feat_dict.get("cross_bait_x_sms_call", 0.0) > 0 or feat_dict.get("cross_utility_x_comm_priv", 0.0) > 0:
            score += 16
            paths.append(f"[交叉矛盾叶] 「{domain}」索取通信/剪贴板隐私，特征强烈冲突 (+16)")
        if feat_dict.get("cross_bait_x_overlay_install", 0.0) > 0:
            score += 12
            paths.append("[交叉矛盾叶] 福利诱饵应用叠加悬浮窗/未知安装能力 (+12)")

        if score == 0:
            minor = int(
                feat_dict.get("perm_fine_location", 0)
                + feat_dict.get("perm_read_phone_state", 0)
                + feat_dict.get("perm_record_audio", 0)
            )
            if minor > 0:
                score += min(12, minor * 4)
                paths.append(f"[常规权限叶] 仅申请基础常规权限 (+{score})")
            else:
                paths.append("[常规权限叶] 未见敏感越权权限 (+0)")

        final_score = max(0, min(98, score))
        return ScorePrediction(
            score=final_score,
            probability=round(final_score / 100.0, 4),
            algorithm=self.algorithm,
            model_version=self.model_version,
            explanations=paths,
            domain=domain,
        )


class SklearnRiskScorer(BaseRiskScorer):
    """Wraps any scikit-learn binary classifier Pipeline (LR / RF / GBDT / MLP) with Chinese explainability."""

    def __init__(
        self,
        algorithm: str,
        model_version: str,
        estimator: Any,
        feature_importances: dict[str, float] | None = None,
    ) -> None:
        self.algorithm = algorithm
        self.model_version = model_version
        self.estimator = estimator
        self.feature_importances = feature_importances or {}

    def predict(
        self,
        app_name: str,
        package_name: str,
        feat_dict: dict[str, float],
    ) -> ScorePrediction:
        domain = classify_domain(app_name, package_name)
        pkg_l = package_name.lower()

        if pkg_l.startswith("edu.hdu.silverguard"):
            return ScorePrediction(
                score=0,
                probability=0.0,
                algorithm=self.algorithm,
                model_version=self.model_version,
                explanations=[f"[{self.algorithm}] 命中官方守护应用白名单 -> 安全放行 (0分)"],
                domain="官方亲情守护类",
            )

        x = vector_from_dict(feat_dict).reshape(1, -1)
        proba = float(self.estimator.predict_proba(x)[0][1])
        score = int(round(max(0.0, min(1.0, proba)) * 100))

        # Build human-readable top active contributing factors
        active_factors: list[tuple[float, str]] = []
        for fname in FEATURE_NAMES:
            val = float(feat_dict.get(fname, 0.0))
            if val <= 0.0 or fname in ("app_name_len", "total_perm_count"):
                continue
            weight = float(self.feature_importances.get(fname, 0.01))
            active_factors.append((abs(weight) * min(val, 5.0), f"[模型特征 · {self.algorithm}] {FEATURE_LABELS_ZH.get(fname, fname)} (值={val:g}, 权重={weight:.3f})"))

        active_factors.sort(key=lambda t: t[0], reverse=True)
        explanations = [txt for _, txt in active_factors[:6]]
        if not explanations:
            explanations = [f"[模型推理 · {self.algorithm}] 未触发显著高危特征因子，模型预测恶意概率 {proba:.1%}"]
        else:
            explanations.append(f"[模型概率汇总 · {self.model_version}] 预测恶意概率 {proba:.1%} → 综合特征分 {score} 分")

        return ScorePrediction(
            score=score,
            probability=round(proba, 4),
            algorithm=self.algorithm,
            model_version=self.model_version,
            explanations=explanations,
            domain=domain,
        )


def build_sklearn_estimator(algorithm: str) -> Any:
    if algorithm == "logistic_regression":
        return Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)),
            ]
        )
    if algorithm == "random_forest":
        return RandomForestClassifier(
            n_estimators=120,
            max_depth=8,
            min_samples_leaf=1,
            class_weight="balanced",
            random_state=42,
        )
    if algorithm == "gbdt":
        return GradientBoostingClassifier(
            n_estimators=100,
            learning_rate=0.08,
            max_depth=3,
            random_state=42,
        )
    if algorithm == "mlp":
        return Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    MLPClassifier(
                        hidden_layer_sizes=(32, 16),
                        activation="relu",
                        max_iter=500,
                        alpha=0.01,
                        random_state=42,
                    ),
                ),
            ]
        )
    raise ValueError(f"Unsupported trainable ML algorithm: {algorithm}")


def extract_estimator_importances(algorithm: str, estimator: Any) -> dict[str, float]:
    """Extracts normalized feature importance dictionary for dashboard transparency."""
    raw_weights: np.ndarray | None = None
    if algorithm == "logistic_regression":
        clf = estimator.named_steps["clf"]
        raw_weights = np.abs(clf.coef_[0])
    elif algorithm in ("random_forest", "gbdt"):
        raw_weights = np.asarray(estimator.feature_importances_, dtype=np.float64)
    elif algorithm == "mlp":
        clf = estimator.named_steps["clf"]
        # First-layer L1 norm proxy for input feature salience
        raw_weights = np.sum(np.abs(clf.coefs_[0]), axis=1)

    if raw_weights is None or len(raw_weights) != len(FEATURE_NAMES):
        return {k: round(1.0 / len(FEATURE_NAMES), 4) for k in FEATURE_NAMES}

    total = float(np.sum(raw_weights))
    if total <= 1e-12:
        return {k: 0.0 for k in FEATURE_NAMES}
    norm = raw_weights / total
    return {FEATURE_NAMES[i]: round(float(norm[i]), 4) for i in range(len(FEATURE_NAMES))}
