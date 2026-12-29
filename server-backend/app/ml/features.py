"""
28-Dimensional Deterministic Feature Extractor (FeatureVector v1).
Shared across all Stage-1 ML models (rule_tree, logistic_regression, random_forest, gbdt, mlp)
so training samples in `app_feature_samples` and live inference are 100% aligned.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Iterable

import numpy as np

FEATURE_SCHEMA_VERSION = "v1"

FEATURE_NAMES: tuple[str, ...] = (
    # 1. Source & identity (2)
    "is_sideloaded",
    "is_trusted_prefix",
    # 2. Naming semantics (5)
    "bait_keyword_hits",
    "utility_keyword_hits",
    "comm_keyword_hits",
    "app_name_len",
    "has_promo_number",
    # 3. Permission totals (3)
    "total_perm_count",
    "high_risk_perm_count",
    "high_risk_perm_ratio",
    # 4. Sensitive permissions binary flags (12)
    "perm_read_sms",
    "perm_receive_sms",
    "perm_send_sms",
    "perm_read_call_log",
    "perm_read_contacts",
    "perm_system_alert_window",
    "perm_request_install",
    "perm_accessibility",
    "perm_boot_completed",
    "perm_fine_location",
    "perm_record_audio",
    "perm_read_phone_state",
    # 5. Runtime / component signals (2)
    "behavior_clipboard",
    "behavior_boot_receiver",
    # 6. Cross-dimension semantic mismatch interactions (4)
    "cross_bait_x_sms_call",
    "cross_bait_x_overlay_install",
    "cross_utility_x_comm_priv",
    "cross_sideload_x_high_risk",
)

FEATURE_LABELS_ZH: dict[str, str] = {
    "is_sideloaded": "非官方商店侧载安装",
    "is_trusted_prefix": "系统/主流可信包名前缀",
    "bait_keyword_hits": "适老福利/清理诱饵词命中数",
    "utility_keyword_hits": "基础生活工具命名特征",
    "comm_keyword_hits": "通信/社交/守护命名特征",
    "app_name_len": "应用名称字符长度",
    "has_promo_number": "名称含数字促销诱惑",
    "total_perm_count": "声明总权限数量",
    "high_risk_perm_count": "敏感高危权限数量",
    "high_risk_perm_ratio": "高危权限占比",
    "perm_read_sms": "读取短信验证码权限",
    "perm_receive_sms": "拦截接收短信权限",
    "perm_send_sms": "后台发送短信权限",
    "perm_read_call_log": "读取通话记录权限",
    "perm_read_contacts": "读取通讯录权限",
    "perm_system_alert_window": "全局悬浮窗弹窗权限",
    "perm_request_install": "诱导安装未知应用权限",
    "perm_accessibility": "无障碍全局控制权限",
    "perm_boot_completed": "开机静默自启权限",
    "perm_fine_location": "精确定位权限",
    "perm_record_audio": "后台录音权限",
    "perm_read_phone_state": "读取设备识别码权限",
    "behavior_clipboard": "存在剪贴板探测特征",
    "behavior_boot_receiver": "注册开机自启广播组件",
    "cross_bait_x_sms_call": "【交叉矛盾】福利诱饵外衣 × 短信/通话隐私",
    "cross_bait_x_overlay_install": "【交叉矛盾】福利诱饵外衣 × 悬浮窗/未知安装",
    "cross_utility_x_comm_priv": "【交叉矛盾】基础工具类 × 通信/剪贴板隐私",
    "cross_sideload_x_high_risk": "【交叉矛盾】侧载来源 × 多项高危权限",
}

SENSITIVE_PERM_LABELS: dict[str, str] = {
    "android.permission.READ_SMS": "读取短信验证码",
    "android.permission.RECEIVE_SMS": "拦截接收短信",
    "android.permission.SEND_SMS": "后台发送短信",
    "android.permission.READ_CALL_LOG": "读取通话记录",
    "android.permission.PROCESS_OUTGOING_CALLS": "监听呼出电话",
    "android.permission.READ_CONTACTS": "读取通讯录",
    "android.permission.SYSTEM_ALERT_WINDOW": "全局悬浮窗弹窗",
    "android.permission.REQUEST_INSTALL_PACKAGES": "诱导安装未知应用",
    "android.permission.BIND_ACCESSIBILITY_SERVICE": "无障碍全局控制",
    "android.permission.RECEIVE_BOOT_COMPLETED": "开机静默自启",
    "android.permission.READ_PHONE_STATE": "读取设备识别码",
    "android.permission.ACCESS_FINE_LOCATION": "精确定位",
    "android.permission.RECORD_AUDIO": "后台录音",
    "CLIPBOARD_ACCESS": "读取手机剪贴板",
}

TRUSTED_PACKAGE_PREFIXES = (
    "edu.hdu.silverguard",
    "com.android.",
    "com.google.android.",
    "com.tencent.mm",
    "com.tencent.mobileqq",
    "com.eg.android.AlipayGphone",
    "com.alibaba.android.rimet",
    "com.autonavi.minimap",
)

BAIT_KEYWORDS = (
    "领鸡蛋", "免费鸡蛋", "免费领", "领红包", "走路赚钱", "看视频赚钱", "天天领",
    "强力清理", "极速清理", "清理大师", "手机降温", "病毒查杀", "省电大师", "WiFi万能",
    "福利", "大奖", "抽奖", "提现", "红包", "免费送", "领现金", "赚金币", "极速版",
)

UTILITY_KEYWORDS = (
    "日历", "万年历", "手电筒", "天气", "计算器", "计步", "广场舞", "戏曲",
    "养生", "壁纸", "铃声", "放大镜", "时钟", "闹钟", "便签", "食谱", "相册", "听书",
)

COMM_KEYWORDS = (
    "微信", "电话", "短信", "通讯", "拨号", "联系人", "钉钉", "QQ", "守护", "支付宝",
)


def classify_domain(app_name: str, package_name: str) -> str:
    pkg_l = package_name.lower()
    if any(k in app_name for k in BAIT_KEYWORDS) or any(t in pkg_l for t in ("freeegg", "hongbao", "cleanmaster", "cashbonus")):
        return "福利诱惑/广告马甲类"
    if any(k in app_name for k in UTILITY_KEYWORDS):
        return "基础生活工具类"
    if any(k in app_name for k in COMM_KEYWORDS):
        return "通信或守护类"
    return "普通第三方应用"


def extract_high_risk_labels(permissions: Iterable[str], behaviors: Iterable[str]) -> list[str]:
    labels: list[str] = []
    for p in permissions:
        if p in SENSITIVE_PERM_LABELS and SENSITIVE_PERM_LABELS[p] not in labels:
            labels.append(SENSITIVE_PERM_LABELS[p])
    for b in behaviors:
        mapped = SENSITIVE_PERM_LABELS.get(b, b)
        if mapped and mapped not in labels:
            labels.append(mapped)
    return labels


def extract_feature_dict(
    app_name: str,
    package_name: str,
    permissions: Iterable[str],
    behaviors: Iterable[str],
    is_sideloaded: bool,
) -> dict[str, float]:
    perms = set(permissions or [])
    behs = set(behaviors or [])
    pkg_l = (package_name or "").lower()
    name = (app_name or "").strip()

    is_trusted = 1.0 if any(pkg_l.startswith(p) for p in TRUSTED_PACKAGE_PREFIXES) else 0.0
    bait_hits = float(sum(1 for k in BAIT_KEYWORDS if k in name) + (1 if any(t in pkg_l for t in ("freeegg", "hongbao", "cashbonus")) else 0))
    utility_hits = float(sum(1 for k in UTILITY_KEYWORDS if k in name))
    comm_hits = float(sum(1 for k in COMM_KEYWORDS if k in name))
    has_promo_num = 1.0 if bool(re.search(r"\d+", name)) else 0.0

    p_read_sms = 1.0 if "android.permission.READ_SMS" in perms else 0.0
    p_recv_sms = 1.0 if "android.permission.RECEIVE_SMS" in perms else 0.0
    p_send_sms = 1.0 if "android.permission.SEND_SMS" in perms else 0.0
    p_call_log = 1.0 if ("android.permission.READ_CALL_LOG" in perms or "android.permission.PROCESS_OUTGOING_CALLS" in perms) else 0.0
    p_contacts = 1.0 if "android.permission.READ_CONTACTS" in perms else 0.0
    p_overlay = 1.0 if "android.permission.SYSTEM_ALERT_WINDOW" in perms else 0.0
    p_install = 1.0 if "android.permission.REQUEST_INSTALL_PACKAGES" in perms else 0.0
    p_acc = 1.0 if "android.permission.BIND_ACCESSIBILITY_SERVICE" in perms else 0.0
    p_boot = 1.0 if "android.permission.RECEIVE_BOOT_COMPLETED" in perms else 0.0
    p_loc = 1.0 if "android.permission.ACCESS_FINE_LOCATION" in perms else 0.0
    p_audio = 1.0 if "android.permission.RECORD_AUDIO" in perms else 0.0
    p_phone_state = 1.0 if "android.permission.READ_PHONE_STATE" in perms else 0.0

    b_clip = 1.0 if ("CLIPBOARD_ACCESS" in behs or any("剪贴板" in b for b in behs)) else 0.0
    b_boot = 1.0 if (p_boot > 0 or any("开机自启" in b or "BOOT" in b.upper() for b in behs)) else 0.0

    high_risk_count = (
        p_read_sms + p_recv_sms + p_send_sms + p_call_log + p_contacts
        + p_overlay + p_install + p_acc + p_boot + p_loc + p_audio + p_phone_state + b_clip
    )
    total_perms = float(max(len(perms), int(high_risk_count)))
    high_risk_ratio = round(high_risk_count / max(1.0, total_perms), 4)

    has_sms_or_call = 1.0 if (p_read_sms + p_recv_sms + p_send_sms + p_call_log + p_contacts + b_clip) > 0 else 0.0
    has_hijack = 1.0 if (p_overlay + p_install + p_acc) > 0 else 0.0

    cross_bait_sms = 1.0 if (bait_hits > 0 and has_sms_or_call > 0) else 0.0
    cross_bait_hijack = 1.0 if (bait_hits > 0 and has_hijack > 0) else 0.0
    cross_util_comm = 1.0 if (utility_hits > 0 and comm_hits == 0 and (p_read_sms + p_recv_sms + p_call_log + b_clip) > 0) else 0.0
    cross_sideload_hr = round((1.0 if is_sideloaded else 0.0) * high_risk_count, 2)

    return {
        "is_sideloaded": 1.0 if is_sideloaded else 0.0,
        "is_trusted_prefix": is_trusted,
        "bait_keyword_hits": bait_hits,
        "utility_keyword_hits": utility_hits,
        "comm_keyword_hits": comm_hits,
        "app_name_len": float(min(len(name), 32)),
        "has_promo_number": has_promo_num,
        "total_perm_count": total_perms,
        "high_risk_perm_count": high_risk_count,
        "high_risk_perm_ratio": high_risk_ratio,
        "perm_read_sms": p_read_sms,
        "perm_receive_sms": p_recv_sms,
        "perm_send_sms": p_send_sms,
        "perm_read_call_log": p_call_log,
        "perm_read_contacts": p_contacts,
        "perm_system_alert_window": p_overlay,
        "perm_request_install": p_install,
        "perm_accessibility": p_acc,
        "perm_boot_completed": p_boot,
        "perm_fine_location": p_loc,
        "perm_record_audio": p_audio,
        "perm_read_phone_state": p_phone_state,
        "behavior_clipboard": b_clip,
        "behavior_boot_receiver": b_boot,
        "cross_bait_x_sms_call": cross_bait_sms,
        "cross_bait_x_overlay_install": cross_bait_hijack,
        "cross_utility_x_comm_priv": cross_util_comm,
        "cross_sideload_x_high_risk": cross_sideload_hr,
    }


def vector_from_dict(feat_dict: dict[str, float]) -> np.ndarray:
    return np.array([float(feat_dict.get(k, 0.0)) for k in FEATURE_NAMES], dtype=np.float64)


def compute_sample_hash(
    package_name: str,
    app_name: str,
    permissions: Iterable[str],
    behaviors: Iterable[str],
    is_sideloaded: bool,
) -> str:
    raw = json.dumps(
        {
            "pkg": package_name.strip().lower(),
            "name": app_name.strip(),
            "perms": sorted(set(permissions or [])),
            "behs": sorted(set(behaviors or [])),
            "sideload": bool(is_sideloaded),
            "schema": FEATURE_SCHEMA_VERSION,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:48]
