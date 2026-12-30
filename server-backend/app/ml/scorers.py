"""
Pluggable Risk Scorers (Strategy Pattern, FeatureVector v2 · 40-dim).
Supports 5 algorithms behind one unified BaseRiskScorer interface:
  1. rule_tree           (Zero-shot explicit 5-subtree explainable baseline)
  2. logistic_regression (L2-regularized linear classifier with StandardScaler)
  3. random_forest       (Regularized ensemble tree + optional Sigmoid probability calibration)
  4. gbdt                (Subsampled Gradient Boosted Decision Trees + optional Sigmoid calibration)
  5. mlp                 (Regularized Neural Network with weighted stratified resampling alignment)
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.ml.features import (
    FEATURE_LABELS_ZH,
    FEATURE_NAMES,
    SYSTEM_ECOSYSTEM_PREFIXES,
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
    """Explicit 5-Subtree Weighted Feature Decision Tree (Cold-Start & Zero-Shot Baseline, v2)."""

    def __init__(self, model_version: str = "rule-tree-v2") -> None:
        self.algorithm = "rule_tree"
        self.model_version = model_version

    def predict(
        self,
        app_name: str,
        package_name: str,
        feat_dict: dict[str, float],
    ) -> ScorePrediction:
        pkg_l = (package_name or "").lower()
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
        if feat_dict.get("is_trusted_prefix", 0.0) > 0 and feat_dict.get("is_sideloaded", 0.0) == 0.0:
            return ScorePrediction(
                score=8,
                probability=0.08,
                algorithm=self.algorithm,
                model_version=self.model_version,
                explanations=["[根节点] 命中系统/国内主流可信包名前缀 -> 低危直出 (8分)"],
                domain="可信生态/系统应用",
            )

        score = 0
        is_legit_domain = feat_dict.get("comm_finance_keyword_hits", 0.0) > 0 and feat_dict.get("bait_keyword_hits", 0.0) == 0

        if feat_dict.get("is_sideloaded", 0.0) > 0:
            score += 14
            paths.append("[来源子树] 非官方应用商店侧载安装 (+14)")

        if feat_dict.get("bait_keyword_hits", 0.0) > 0:
            score += 22
            paths.append(f"[命名子树] 命中适老诈骗/清理诱饵词「{app_name}」(+22)")

        # Privacy exfiltration subtree
        sms_cnt = int(
            feat_dict.get("perm_read_sms", 0)
            + feat_dict.get("perm_receive_sms", 0)
            + feat_dict.get("perm_send_sms", 0)
        )
        call_cnt = int(
            feat_dict.get("perm_read_call_log", 0)
            + feat_dict.get("perm_read_contacts", 0)
            + feat_dict.get("perm_write_contacts", 0)
        )

        if sms_cnt > 0:
            pts = 24 if sms_cnt >= 2 else 18
            score += pts
            paths.append(f"[隐私子树] 申请短信读取/拦截/发送权限 ({sms_cnt}项) (+{pts})")
        if call_cnt > 0:
            pts = 14 if call_cnt >= 2 else 8
            if is_legit_domain:
                pts = max(2, pts // 3)
            score += pts
            paths.append(f"[隐私子树] 申请通话记录/通讯录权限 ({call_cnt}项) (+{pts})")
        if feat_dict.get("behavior_clipboard", 0.0) > 0:
            score += 14
            paths.append("[隐私子树] 存在剪贴板探测特征 (+14)")

        # Adware / Hijack / Persistence subtree (aligned with NATICUSdroid empirical top permissions)
        if feat_dict.get("perm_accessibility", 0.0) > 0:
            pts = 6 if is_legit_domain else 24
            score += pts
            paths.append(f"[劫持子树] 声明无障碍全局控制权限 (+{pts})")
        if feat_dict.get("perm_system_alert_window", 0.0) > 0:
            pts = 8 if is_legit_domain else 16
            score += pts
            paths.append(f"[劫持子树] 声明全局悬浮窗弹窗权限 (+{pts})")
        if feat_dict.get("perm_request_install", 0.0) > 0:
            score += 18
            paths.append("[劫持子树] 声明安装未知应用权限 (+18)")
        if feat_dict.get("perm_install_shortcut", 0.0) > 0:
            score += 14
            paths.append("[广告子树] 声明桌面静默创建快捷方式权限 (+14)")
        if feat_dict.get("perm_get_tasks", 0.0) > 0:
            score += 12
            paths.append("[广告子树] 声明探测前台应用权限 (GET_TASKS) (+12)")
        if feat_dict.get("perm_write_settings", 0.0) > 0:
            pts = 4 if is_legit_domain else 10
            score += pts
            paths.append(f"[劫持子树] 声明修改系统全局设置权限 (+{pts})")
        if feat_dict.get("perm_disable_keyguard", 0.0) > 0:
            score += 12
            paths.append("[劫持子树] 声明绕过锁屏弹窗权限 (+12)")
        if feat_dict.get("perm_kill_bg_or_restart", 0.0) > 0:
            pts = 3 if is_legit_domain else 8
            score += pts
            paths.append(f"[保活子树] 声明强行终止后台进程权限 (+{pts})")
        if feat_dict.get("perm_boot_completed", 0.0) > 0 or feat_dict.get("behavior_boot_receiver", 0.0) > 0:
            pts = 3 if is_legit_domain else 10
            score += pts
            paths.append(f"[保活子树] 声明开机静默自启权限/组件 (+{pts})")
        if feat_dict.get("perm_query_all_packages", 0.0) > 0 and feat_dict.get("perm_request_install", 0.0) > 0 and not is_legit_domain:
            score += 14
            paths.append("[现代广告子树] 叠加读取全机应用列表 (QUERY_ALL_PACKAGES) + 诱导安装未知应用 (+14)")
        if feat_dict.get("perm_modern_bg_abuse", 0.0) > 0 and (
            feat_dict.get("perm_request_install", 0.0) > 0 or feat_dict.get("perm_system_alert_window", 0.0) > 0
        ) and not is_legit_domain:
            score += 10
            paths.append("[现代后台子树] 现代 Android 11+ 全存储/使用统计/保活叠加弹窗或装包能力 (+10)")

        # Pure-permission context lift (e.g. NATICUSdroid where has_semantic_context=0)
        if feat_dict.get("has_semantic_context", 1.0) == 0.0:
            if feat_dict.get("perm_read_phone_state", 0.0) > 0:
                score += 18
                paths.append("[设备标识子树] 声明读取设备识别码 (READ_PHONE_STATE) (+18)")
            if feat_dict.get("perm_fine_location", 0.0) > 0 or feat_dict.get("perm_coarse_location", 0.0) > 0:
                score += 10
                paths.append("[定位子树] 声明位置追踪权限 (+10)")

        # Cross-dimension semantic mismatch leaves
        if feat_dict.get("cross_bait_x_sms_call", 0.0) > 0 or feat_dict.get("cross_utility_x_hijack_priv", 0.0) > 0:
            score += 16
            paths.append(f"[交叉矛盾叶] 「{domain}」索取敏感通信/劫持权限，功能与权限严重冲突 (+16)")
        if feat_dict.get("cross_bait_x_overlay_install", 0.0) > 0:
            score += 12
            paths.append("[交叉矛盾叶] 福利/清理诱饵叠加悬浮窗/安装/桌面快捷方式能力 (+12)")

        if is_legit_domain and feat_dict.get("is_sideloaded", 0.0) == 0.0 and sms_cnt == 0 and feat_dict.get("perm_install_shortcut", 0.0) == 0.0:
            score = min(score, 26)
            paths.append(f"[领域减权] 「{domain}」属合法高权业务场景且无明显流氓特征 -> 降权防误报")

        if score == 0:
            minor = int(
                feat_dict.get("perm_fine_location", 0)
                + feat_dict.get("perm_read_phone_state", 0)
                + feat_dict.get("perm_record_audio", 0)
            )
            if minor > 0:
                score += min(12, minor * 4)
                paths.append(f"[常规权限叶] 仅申请常规功能权限 (+{score})")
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


def _apply_modern_high_risk_guardrail(
    score: int,
    proba: float,
    feat_dict: dict[str, float],
) -> tuple[int, float, list[str]]:
    """
    Auditable Stage-1 Gray-Zone Guardrail for modern Android 10-15 hijack / ad-wrapper permission
    combinations that are 100%-zero columns in 2010-2019 historical datasets (NATICUSdroid).
    Never hard-blocks (>=85) on its own — only guarantees routing into Gray-Zone [35, 85) for
    Stage-2 LLM semantic confirmation so zero-column dilution cannot silently drop modern threats.
    """
    if feat_dict.get("has_semantic_context", 0.0) <= 0.0:
        return score, proba, []
    if feat_dict.get("is_trusted_prefix", 0.0) > 0.0:
        return score, proba, []
    is_legit_domain = (
        feat_dict.get("comm_finance_keyword_hits", 0.0) > 0.0
        and feat_dict.get("bait_keyword_hits", 0.0) == 0.0
    )
    if is_legit_domain:
        return score, proba, []

    notes: list[str] = []
    floor = 0

    has_acc = feat_dict.get("perm_accessibility", 0.0) > 0.0
    has_overlay = feat_dict.get("perm_system_alert_window", 0.0) > 0.0
    has_install = feat_dict.get("perm_request_install", 0.0) > 0.0
    has_query_all = feat_dict.get("perm_query_all_packages", 0.0) > 0.0
    has_modern_bg = feat_dict.get("perm_modern_bg_abuse", 0.0) > 0.0
    has_boot = feat_dict.get("perm_boot_completed", 0.0) > 0.0 or feat_dict.get("behavior_boot_receiver", 0.0) > 0.0
    has_write_set = feat_dict.get("perm_write_settings", 0.0) > 0.0
    has_get_tasks = feat_dict.get("perm_get_tasks", 0.0) > 0.0
    has_audio = feat_dict.get("perm_record_audio", 0.0) > 0.0
    is_bait = feat_dict.get("bait_keyword_hits", 0.0) > 0.0
    is_util = feat_dict.get("utility_keyword_hits", 0.0) > 0.0

    # Guardrail 1: Accessibility Service combined with Overlay / Install / Bait on non-accessibility app
    if has_acc and (has_overlay or has_install or is_bait):
        floor = max(floor, 65)
        notes.append("[现代权限护栏] 非无障碍类应用叠加「无障碍全局控制 + 悬浮窗/诱导装包」→ 保底送入灰区交 LLM 复核 (≥65分)")

    # Guardrail 2: Overlay + Install + Modern Android 11+ surveillance/storage abuse
    if has_overlay and has_install and (has_modern_bg or has_query_all):
        floor = max(floor, 52)
        notes.append("[现代权限护栏] 叠加「全局悬浮窗 + 诱导装包 + 全机应用列表/现代后台监控」→ 保底送入灰区交 LLM 复核 (≥52分)")

    # Guardrail 3: Basic utility or bait app carrying modern domestic Ad-SDK install + surveillance bundle
    if (is_util or is_bait) and has_install and (
        has_query_all or has_boot or has_overlay or has_write_set or has_audio or has_get_tasks
    ):
        floor = max(floor, 48)
        notes.append("[现代权限护栏] 基础工具/诱饵类应用携带「诱导安装未知应用 + 读取应用列表/自启/改设置/录音」现代广告装包组合 → 保底送入灰区交 LLM 复核 (≥48分)")

    if floor > score:
        return floor, max(proba, floor / 100.0), notes
    return score, proba, []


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
        pkg_l = (package_name or "").lower()

        if pkg_l.startswith("edu.hdu.silverguard"):
            return ScorePrediction(
                score=0,
                probability=0.0,
                algorithm=self.algorithm,
                model_version=self.model_version,
                explanations=[f"[{self.algorithm}] 命中官方守护应用白名单 -> 安全放行 (0分)"],
                domain="官方亲情守护类",
            )

        # Official Android / Google GMS / OEM system whitelist (0-Token fast-pass).
        # Refuse whitelist if a non-system sideloaded APK attempts to spoof an official prefix!
        if any(pkg_l.startswith(p.lower()) for p in SYSTEM_ECOSYSTEM_PREFIXES) and feat_dict.get("is_sideloaded", 0.0) == 0.0:
            return ScorePrediction(
                score=4,
                probability=0.04,
                algorithm=self.algorithm,
                model_version=self.model_version,
                explanations=[f"[官方系统/Google白名单] 命中官方系统或 Google/厂商预装生态白名单 -> 安全放行 (4分)"],
                domain="可信生态/系统应用",
            )
        if feat_dict.get("is_trusted_prefix", 0.0) > 0 and feat_dict.get("is_sideloaded", 0.0) == 0.0:
            return ScorePrediction(
                score=6,
                probability=0.06,
                algorithm=self.algorithm,
                model_version=self.model_version,
                explanations=[f"[国内主流官方白名单] 命中正规官方通信/银行/政务生态白名单 -> 安全放行 (6分)"],
                domain="可信生态/系统应用",
            )

        x = vector_from_dict(feat_dict).reshape(1, -1)
        proba = float(self.estimator.predict_proba(x)[0][1])
        score = int(round(max(0.0, min(1.0, proba)) * 100))
        score, proba, guardrail_notes = _apply_modern_high_risk_guardrail(score, proba, feat_dict)

        active_factors: list[tuple[float, str]] = []
        for fname in FEATURE_NAMES:
            val = float(feat_dict.get(fname, 0.0))
            if val <= 0.0 or fname in ("app_name_len", "total_perm_count", "has_semantic_context"):
                continue
            weight = float(self.feature_importances.get(fname, 0.01))
            active_factors.append(
                (
                    abs(weight) * min(val, 5.0),
                    f"[模型特征 · {self.algorithm}] {FEATURE_LABELS_ZH.get(fname, fname)} (值={val:g}, 权重={weight:.3f})",
                )
            )

        active_factors.sort(key=lambda t: t[0], reverse=True)
        explanations = list(guardrail_notes) + [txt for _, txt in active_factors[:6]]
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


def build_sklearn_estimator(algorithm: str, n_samples: int = 1000) -> Any:
    if algorithm == "logistic_regression":
        return Pipeline(
            [
                ("scaler", StandardScaler()),
                ("clf", LogisticRegression(max_iter=1200, class_weight="balanced", random_state=42)),
            ]
        )
    if algorithm == "random_forest":
        return RandomForestClassifier(
            n_estimators=180,
            max_depth=14,
            min_samples_leaf=3 if n_samples >= 200 else 1,
            class_weight="balanced",
            n_jobs=-1,
            random_state=42,
        )
    if algorithm == "gbdt":
        return GradientBoostingClassifier(
            n_estimators=180,
            learning_rate=0.05,
            max_depth=4 if n_samples >= 200 else 3,
            subsample=0.8 if n_samples >= 200 else 1.0,
            max_features=0.6 if n_samples >= 200 else None,
            min_samples_leaf=5 if n_samples >= 200 else 1,
            random_state=42,
        )
    if algorithm == "mlp":
        use_early_stop = n_samples >= 300
        return Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    MLPClassifier(
                        hidden_layer_sizes=(64, 32) if n_samples >= 200 else (32, 16),
                        activation="relu",
                        alpha=0.05,
                        max_iter=300 if use_early_stop else 500,
                        early_stopping=use_early_stop,
                        n_iter_no_change=12,
                        random_state=42,
                    ),
                ),
            ]
        )
    raise ValueError(f"Unsupported trainable ML algorithm: {algorithm}")


def resample_by_weights(
    X: np.ndarray,
    y: np.ndarray,
    weights: np.ndarray,
    random_state: int = 42,
) -> tuple[np.ndarray, np.ndarray]:
    """Deterministic weighted resampling so estimators without native `sample_weight` (MLP) respect weights."""
    if len(y) == 0:
        return X, y
    rng = np.random.default_rng(random_state)
    w = np.clip(np.asarray(weights, dtype=np.float64), 1e-4, None)
    probs = w / np.sum(w)
    # Draw same-size weighted sample while preserving every high-weight sample at least once
    idx = rng.choice(len(y), size=len(y), replace=True, p=probs)
    high_w_idx = np.where(w >= 1.5)[0]
    if len(high_w_idx) > 0:
        idx = np.concatenate([idx, high_w_idx])
    rng.shuffle(idx)
    return X[idx], y[idx]


def fit_estimator_with_weights(
    algorithm: str,
    X: np.ndarray,
    y: np.ndarray,
    weights: np.ndarray | None = None,
    calibrate: bool = True,
) -> Any:
    """Fits a regularized estimator with proper sample weighting and optional Platt sigmoid calibration."""
    n = len(y)
    base_est = build_sklearn_estimator(algorithm, n_samples=n)
    min_class = int(min(np.sum(y == 0), np.sum(y == 1))) if n > 0 else 0
    w = np.ones(n, dtype=np.float64) if weights is None else np.asarray(weights, dtype=np.float64)

    if algorithm == "mlp":
        X_fit, y_fit = resample_by_weights(X, y, w, random_state=42)
        if calibrate and n >= 200 and min_class >= 20:
            cal = CalibratedClassifierCV(estimator=base_est, method="sigmoid", cv=3)
            cal.fit(X_fit, y_fit)
            return cal
        base_est.fit(X_fit, y_fit)
        return base_est

    if calibrate and algorithm in ("random_forest", "gbdt") and n >= 200 and min_class >= 20:
        cal = CalibratedClassifierCV(estimator=base_est, method="sigmoid", cv=3)
        cal.fit(X, y, sample_weight=w)
        return cal

    if algorithm in ("random_forest", "gbdt"):
        base_est.fit(X, y, sample_weight=w)
    elif algorithm == "logistic_regression":
        base_est.fit(X, y, clf__sample_weight=w)
    else:
        base_est.fit(X, y)
    return base_est


def _single_estimator_weights(algorithm: str, est: Any) -> np.ndarray | None:
    if algorithm == "logistic_regression":
        clf = est.named_steps["clf"] if hasattr(est, "named_steps") else est
        return np.abs(clf.coef_[0])
    if algorithm in ("random_forest", "gbdt"):
        return np.asarray(est.feature_importances_, dtype=np.float64)
    if algorithm == "mlp":
        clf = est.named_steps["clf"] if hasattr(est, "named_steps") else est
        return np.sum(np.abs(clf.coefs_[0]), axis=1)
    return None


def extract_estimator_importances(algorithm: str, estimator: Any) -> dict[str, float]:
    """Extracts normalized feature importance dictionary (supports raw & CalibratedClassifierCV models)."""
    raw_weights: np.ndarray | None = None
    if isinstance(estimator, CalibratedClassifierCV):
        parts = []
        for cc in getattr(estimator, "calibrated_classifiers_", []):
            sub = getattr(cc, "estimator", None)
            if sub is not None:
                w = _single_estimator_weights(algorithm, sub)
                if w is not None and len(w) == len(FEATURE_NAMES):
                    parts.append(w)
        if parts:
            raw_weights = np.mean(np.vstack(parts), axis=0)
    else:
        raw_weights = _single_estimator_weights(algorithm, estimator)

    if raw_weights is None or len(raw_weights) != len(FEATURE_NAMES):
        return {k: round(1.0 / len(FEATURE_NAMES), 4) for k in FEATURE_NAMES}

    total = float(np.sum(raw_weights))
    if total <= 1e-12:
        return {k: 0.0 for k in FEATURE_NAMES}
    norm = raw_weights / total
    return {FEATURE_NAMES[i]: round(float(norm[i]), 4) for i in range(len(FEATURE_NAMES))}
