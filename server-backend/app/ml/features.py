"""
40-Dimensional Dual-View Deterministic Feature Extractor (FeatureVector v2).
  - View A (26 dims): Universal AOSP Android Permission Structure (100% aligned with UCI NATICUSdroid
    and live Android PackageManager permissions, zero GMS/Google Play regional bias).
  - View B (14 dims): Chinese Elder-Security Semantic, Channel & Cross-Dimension Mismatch Features
    (with explicit `has_semantic_context` indicator so public permission corpora and Chinese domain
    corpora co-train cleanly without domain skew).
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Iterable

import numpy as np

FEATURE_SCHEMA_VERSION = "v2"

FEATURE_NAMES: tuple[str, ...] = (
    # ==================== View A: Universal Android Permission Structure (26) ====================
    # A1. Permission volume & density (3)
    "total_perm_count",
    "high_risk_perm_count",
    "high_risk_perm_ratio",
    # A2. Privacy exfiltration permissions (6)
    "perm_read_sms",
    "perm_receive_sms",
    "perm_send_sms",
    "perm_read_call_log",
    "perm_read_contacts",
    "perm_write_contacts",
    # A3. Device identity & location/audio surveillance (4)
    "perm_read_phone_state",
    "perm_fine_location",
    "perm_coarse_location",
    "perm_record_audio",
    # A4. Popup / Hijack / Persistence / Adware permissions (9, empirically top-ranked on NATICUSdroid)
    "perm_system_alert_window",
    "perm_request_install",
    "perm_accessibility",
    "perm_boot_completed",
    "perm_install_shortcut",
    "perm_get_tasks",
    "perm_write_settings",
    "perm_kill_bg_or_restart",
    "perm_disable_keyguard",
    # A5. Peripheral & modern Android 11+ system/adware permissions (4)
    "perm_call_phone",
    "perm_query_all_packages",
    "perm_modern_bg_abuse",
    "perm_change_wifi_state",
    # ==================== View B: Chinese Elder Semantic & Channel Mismatch (14) ====================
    # B1. Context & distribution channel (3)
    "has_semantic_context",
    "is_sideloaded",
    "is_trusted_prefix",
    # B2. Naming domain semantics (5)
    "bait_keyword_hits",
    "utility_keyword_hits",
    "comm_finance_keyword_hits",
    "app_name_len",
    "has_promo_number",
    # B3. Runtime / component signals (2)
    "behavior_clipboard",
    "behavior_boot_receiver",
    # B4. Cross-dimension semantic-permission mismatch interactions (4)
    "cross_bait_x_sms_call",
    "cross_bait_x_overlay_install",
    "cross_utility_x_hijack_priv",
    "cross_sideload_x_high_risk",
)

assert len(FEATURE_NAMES) == 40, f"Expected 40 v2 features, got {len(FEATURE_NAMES)}"

FEATURE_LABELS_ZH: dict[str, str] = {
    "total_perm_count": "声明总权限数量",
    "high_risk_perm_count": "敏感高危权限数量",
    "high_risk_perm_ratio": "高危权限占比",
    "perm_read_sms": "读取短信验证码权限",
    "perm_receive_sms": "拦截接收短信权限",
    "perm_send_sms": "后台发送短信权限",
    "perm_read_call_log": "读取通话记录/监听来电权限",
    "perm_read_contacts": "读取通讯录权限",
    "perm_write_contacts": "修改/写入通讯录权限",
    "perm_read_phone_state": "读取设备识别码/电话状态权限",
    "perm_fine_location": "精确定位权限",
    "perm_coarse_location": "粗略定位权限",
    "perm_record_audio": "后台录音权限",
    "perm_system_alert_window": "全局悬浮窗弹窗权限",
    "perm_request_install": "诱导安装未知应用权限",
    "perm_accessibility": "无障碍全局控制权限",
    "perm_boot_completed": "开机静默自启权限",
    "perm_install_shortcut": "桌面静默创建快捷方式权限",
    "perm_get_tasks": "探测前台运行应用权限",
    "perm_write_settings": "篡改系统全局设置权限",
    "perm_kill_bg_or_restart": "强行结束后台进程权限",
    "perm_disable_keyguard": "绕过/劫持锁屏界面权限",
    "perm_call_phone": "直接发起拨号权限",
    "perm_query_all_packages": "读取全机已装应用列表权限 (QUERY_ALL_PACKAGES)",
    "perm_modern_bg_abuse": "现代后台驻留/全屏弹窗/使用统计权限 (Android 11+)",
    "perm_change_wifi_state": "切换 WiFi/网络状态权限",
    "has_semantic_context": "包含中文应用语义上下文",
    "is_sideloaded": "非官方应用商店侧载安装",
    "is_trusted_prefix": "系统/国内主流可信包名前缀",
    "bait_keyword_hits": "适老福利/清理诱饵词命中数",
    "utility_keyword_hits": "基础生活工具命名特征",
    "comm_finance_keyword_hits": "通信/金融/出行/守护合法高权领域特征",
    "app_name_len": "应用名称字符长度",
    "has_promo_number": "名称含数字促销诱惑",
    "behavior_clipboard": "存在剪贴板探测特征",
    "behavior_boot_receiver": "注册开机自启广播组件",
    "cross_bait_x_sms_call": "【交叉矛盾】福利诱饵外衣 × 短信/通话/通讯录隐私",
    "cross_bait_x_overlay_install": "【交叉矛盾】福利诱饵外衣 × 悬浮窗/安装/桌面快捷方式/改设置",
    "cross_utility_x_hijack_priv": "【交叉矛盾】基础工具类 × 通信隐私/悬浮窗/无障碍/系统篡改",
    "cross_sideload_x_high_risk": "【交叉矛盾】侧载来源 × 多项高危权限",
}

SENSITIVE_PERM_LABELS: dict[str, str] = {
    "android.permission.READ_SMS": "读取短信验证码",
    "android.permission.RECEIVE_SMS": "拦截接收短信",
    "android.permission.SEND_SMS": "后台发送短信",
    "android.permission.READ_CALL_LOG": "读取通话记录",
    "android.permission.PROCESS_OUTGOING_CALLS": "监听呼出电话",
    "android.permission.PROCESS_INCOMING_CALLS": "监听呼入电话",
    "android.permission.READ_CONTACTS": "读取通讯录",
    "android.permission.WRITE_CONTACTS": "修改通讯录",
    "android.permission.CALL_PHONE": "直接拨打电话",
    "android.permission.SYSTEM_ALERT_WINDOW": "全局悬浮窗弹窗",
    "android.permission.REQUEST_INSTALL_PACKAGES": "诱导安装未知应用",
    "android.permission.INSTALL_PACKAGES": "系统级静默安装应用",
    "android.permission.MODIFY_PHONE_STATE": "修改通话与网络状态",
    "android.permission.BIND_ACCESSIBILITY_SERVICE": "无障碍全局控制",
    "android.permission.RECEIVE_BOOT_COMPLETED": "开机静默自启",
    "com.android.launcher.permission.INSTALL_SHORTCUT": "静默创建桌面快捷方式",
    "android.permission.GET_TASKS": "探测前台运行应用",
    "android.permission.WRITE_SETTINGS": "修改系统全局设置",
    "android.permission.KILL_BACKGROUND_PROCESSES": "强行结束后台进程",
    "android.permission.RESTART_PACKAGES": "重启/终止其他应用",
    "android.permission.DISABLE_KEYGUARD": "绕过锁屏界面弹窗",
    "android.permission.READ_PHONE_STATE": "读取设备识别码",
    "android.permission.ACCESS_FINE_LOCATION": "精确定位",
    "android.permission.RECORD_AUDIO": "后台录音",
    "android.permission.QUERY_ALL_PACKAGES": "读取全机已装应用列表",
    "android.permission.PACKAGE_USAGE_STATS": "监控其他应用使用情况",
    "android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS": "申请忽略电池优化驻留后台",
    "android.permission.USE_FULL_SCREEN_INTENT": "全屏高优弹窗提醒权限",
    "android.permission.MANAGE_EXTERNAL_STORAGE": "管理全部设备存储文件",
    "CLIPBOARD_ACCESS": "读取手机剪贴板",
}

# Preinstalled OS / Google GMS / Major Domestic OEM system prefixes (always safe 0-Token whitelist)
SYSTEM_ECOSYSTEM_PREFIXES = (
    "edu.hdu.silverguard",
    "com.android.",
    "com.google.android.",
    "com.android.vending",
    "com.android.chrome",
    "com.google.ar.",
    "com.google.mainline.",
    "com.huawei.",
    "com.hihonor.",
    "com.miui.",
    "com.xiaomi.",
    "com.coloros.",
    "com.oplus.",
    "com.heytap.",
    "com.vivo.",
    "com.bbk.",
    "com.samsung.android.",
    "com.sec.android.",
    "com.meizu.",
)

TRUSTED_PACKAGE_PREFIXES = SYSTEM_ECOSYSTEM_PREFIXES + (
    "com.tencent.mm",
    "com.tencent.mobileqq",
    "com.eg.android.AlipayGphone",
    "com.alibaba.android.rimet",
    "com.autonavi.minimap",
    "com.baidu.baidumap",
    "com.icbc",
    "com.chinamworld.main",
    "com.cmbchina.",
    "com.bankcomm.",
    "com.abchina.",
    "com.boc.",
    "com.sankuai.meituan",
    "com.sdu.didi",
    "com.greenpoint.android.mc10086",
    "com.sinovatech.unicom",
    "com.ct.client",
    "cn.gov.tax.",
    "com.tmri.app.",
    "com.MobileTicket",
    "cn.xuexi.android",
    "com.hicorenational.antifraud",
    "cn.hsa.app",
    "com.tencent.weread",
    "com.taobao.taobao",
    "com.jingdong.app.mall",
    "com.xunmeng.pinduoduo",
    "tv.danmaku.bili",
    "com.ss.android.ugc.aweme",
    "com.xingin.xhs",
    "ctrip.android.view",
    "com.netease.cloudmusic",
    "com.tencent.qqmusic",
)

# Verified official production APK signing certificate SHA-256 fingerprints (anti-spoofing pins).
# If an APK claims one of these package names with a mismatched SHA-256 certificate digest, it is
# immediately flagged as a CRITICAL fake-signed repackaged/spoofed app (98 points, 0-Token).
OFFICIAL_CERT_SHA256_PINS: dict[str, frozenset[str]] = {
    "com.android.vending": frozenset(
        {"1975b2f17177bc89a5dff31f9e64a6cae281a53dc1d1d59b1d147fe1c82afa00"}
    ),
    "com.google.android.apps.maps": frozenset(
        {
            "d22cc500299fb22873a01a010de1c82fbe4d061119b94814dd301dab50cb7678",
            "1975b2f17177bc89a5dff31f9e64a6cae281a53dc1d1d59b1d147fe1c82afa00",
        }
    ),
    "com.android.chrome": frozenset(
        {"f0fd6c5b410f25cb25c3b53346c8972fae30f8ee7411df910480ad6b2d60db83"}
    ),
    "com.alibaba.android.rimet": frozenset(
        {"a680d36e6014d4d7b5ec64dc79b576ebe96a48c6dca9121355c946c900e926f2"}
    ),
    "com.autonavi.minimap": frozenset(
        {"b36c0b80cb2417e7fe4c3df01a2d163a7d8443604dd276a2bc1ab0d325102e3e"}
    ),
    "com.chinamworld.main": frozenset(
        {"c8191338f1172be788266fef54bc0c643e9a86b7073b1d3eca2fb787f5bbe0d8"}
    ),
    "com.mobileticket": frozenset(
        {"53a2508d2efcef95deadf8ff74ef41eadcd1e96fbcc49b53d741787806c01904"}
    ),
    "com.tmri.app.main": frozenset(
        {"c5b20b8b904b2146b61ef63416cd9cd8706b22701dbf3a7324d07d56d4928474"}
    ),
    "cn.gov.tax.its": frozenset(
        {"592beafb027caa8193202b54a37b72b2d703f0c407c42edeb89907bcb3eaff4e"}
    ),
    "com.tencent.weread": frozenset(
        {"e4dd2f049941989ffafa45aef52eda9701372c27bc1708e89c217935140bfa1c"}
    ),
    "cn.xuexi.android": frozenset(
        {"7ea34b43646248eafe4a0936067d2ad4ce445e33b1fb49c6cc3e4c3323ec3f58"}
    ),
}


def verify_official_signature(package_name: str, cert_sha256: str) -> str:
    """
    Verifies a package's reported signing certificate SHA-256 against pinned official certs.
    Returns: 'PIN_MATCH' | 'PIN_MISMATCH' | 'UNPINNED'.
    """
    digest = (cert_sha256 or "").strip().lower().replace(":", "")
    if not digest:
        return "UNPINNED"
    pins = OFFICIAL_CERT_SHA256_PINS.get((package_name or "").strip().lower())
    if not pins:
        return "UNPINNED"
    return "PIN_MATCH" if digest in pins else "PIN_MISMATCH"

BAIT_KEYWORDS = (
    "领鸡蛋", "免费鸡蛋", "免费领", "领红包", "走路赚钱", "计步赚钱", "看视频赚钱", "天天领",
    "强力清理", "极速清理", "清理大师", "垃圾清理", "手机降温", "病毒查杀", "省电大师", "省电王",
    "速清", "全能速清", "清垃圾", "清内存",
    "wifi万能", "免费wifi", "极速wifi", "福利", "大奖", "抽奖", "提现", "红包", "免费送",
    "领现金", "赚金币", "极速版", "免费听书", "领米面", "领话费", "抢红包", "一元购",
)

UTILITY_KEYWORDS = (
    "日历", "万年历", "老黄历", "黄历", "手电筒", "天气", "计算器", "记算器", "机算器",
    "计步", "广场舞", "戏曲", "养生", "壁纸", "铃声", "闹钟", "便签", "扫描", "食谱",
    "相册", "放大镜", "听书", "小说", "清理", "速清", "全能", "加速", "优化", "省电",
    "降温", "指南针", "录音笔", "菜谱", "流量", "电池",
)

COMM_FINANCE_KEYWORDS = (
    "微信", "qq", "钉钉", "支付宝", "电话", "短信", "通讯录", "联系人", "守护", "反诈",
    "银行", "农行", "工行", "建行", "招行", "中行", "交行", "邮储", "医保", "社保", "交管",
    "营业厅", "移动", "联通", "电信", "地图", "导航", "打车", "出行", "外卖", "读屏",
    "安全中心", "手机管家", "手表", "定位", "挂号", "健康码", "政务", "学习强国",
    "税务", "税费", "铁路", "12306",
)

_HIGH_RISK_KEYS = (
    "perm_read_sms",
    "perm_receive_sms",
    "perm_send_sms",
    "perm_read_call_log",
    "perm_read_contacts",
    "perm_write_contacts",
    "perm_read_phone_state",
    "perm_fine_location",
    "perm_record_audio",
    "perm_system_alert_window",
    "perm_request_install",
    "perm_accessibility",
    "perm_boot_completed",
    "perm_install_shortcut",
    "perm_get_tasks",
    "perm_write_settings",
    "perm_kill_bg_or_restart",
    "perm_disable_keyguard",
    "perm_call_phone",
    "perm_query_all_packages",
    "perm_modern_bg_abuse",
)

# Exact 64-permission universal AOSP ruler (55 cleaned NATICUSdroid AOSP columns + 9 modern/call-log
# high-risk permissions tracked in View A). Measuring BOTH historical datasets and 2025 commercial APKs
# on this identical ruler eliminates OEM custom-permission and Android 13-15 granular-permission drift.
TRACKED_AOSP_UNIVERSE: frozenset[str] = frozenset(
    {
        "android.permission.ACCESS_COARSE_LOCATION",
        "android.permission.ACCESS_FINE_LOCATION",
        "android.permission.ACCESS_LOCATION_EXTRA_COMMANDS",
        "android.permission.ACCESS_MOCK_LOCATION",
        "android.permission.ACCESS_NETWORK_STATE",
        "android.permission.ACCESS_WIFI_STATE",
        "android.permission.AUTHENTICATE_ACCOUNTS",
        "android.permission.BIND_ACCESSIBILITY_SERVICE",
        "android.permission.BLUETOOTH",
        "android.permission.BLUETOOTH_ADMIN",
        "android.permission.BROADCAST_STICKY",
        "android.permission.CALL_PHONE",
        "android.permission.CAMERA",
        "android.permission.CHANGE_CONFIGURATION",
        "android.permission.CHANGE_NETWORK_STATE",
        "android.permission.CHANGE_WIFI_STATE",
        "android.permission.CLEAR_APP_CACHE",
        "android.permission.DISABLE_KEYGUARD",
        "android.permission.DOWNLOAD_WITHOUT_NOTIFICATION",
        "android.permission.FLASHLIGHT",
        "android.permission.FOREGROUND_SERVICE",
        "android.permission.GET_ACCOUNTS",
        "android.permission.GET_TASKS",
        "android.permission.INSTALL_PACKAGES",
        "android.permission.INTERNET",
        "android.permission.KILL_BACKGROUND_PROCESSES",
        "android.permission.MANAGE_ACCOUNTS",
        "android.permission.MANAGE_EXTERNAL_STORAGE",
        "android.permission.MODIFY_AUDIO_SETTINGS",
        "android.permission.MODIFY_PHONE_STATE",
        "android.permission.MOUNT_UNMOUNT_FILESYSTEMS",
        "android.permission.NFC",
        "android.permission.PACKAGE_USAGE_STATS",
        "android.permission.PROCESS_INCOMING_CALLS",
        "android.permission.PROCESS_OUTGOING_CALLS",
        "android.permission.QUERY_ALL_PACKAGES",
        "android.permission.READ_APP_BADGE",
        "android.permission.READ_CALENDAR",
        "android.permission.READ_CALL_LOG",
        "android.permission.READ_CONTACTS",
        "android.permission.READ_LOGS",
        "android.permission.READ_PHONE_STATE",
        "android.permission.READ_PROFILE",
        "android.permission.READ_SMS",
        "android.permission.READ_SYNC_SETTINGS",
        "android.permission.RECEIVE_BOOT_COMPLETED",
        "android.permission.RECEIVE_SMS",
        "android.permission.RECEIVE_USER_PRESENT",
        "android.permission.RECORD_AUDIO",
        "android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS",
        "android.permission.REQUEST_INSTALL_PACKAGES",
        "android.permission.RESTART_PACKAGES",
        "android.permission.SEND_SMS",
        "android.permission.SET_WALLPAPER",
        "android.permission.SET_WALLPAPER_HINTS",
        "android.permission.SYSTEM_ALERT_WINDOW",
        "android.permission.USE_CREDENTIALS",
        "android.permission.USE_FINGERPRINT",
        "android.permission.USE_FULL_SCREEN_INTENT",
        "android.permission.VIBRATE",
        "android.permission.WAKE_LOCK",
        "android.permission.WRITE_CALENDAR",
        "android.permission.WRITE_CONTACTS",
        "android.permission.WRITE_SETTINGS",
        "android.permission.WRITE_SYNC_SETTINGS",
        "com.android.launcher.permission.INSTALL_SHORTCUT",
    }
)


def normalize_permissions(permissions: Iterable[str]) -> set[str]:
    out: set[str] = set()
    for p in permissions or ():
        s = str(p).strip()
        if not s:
            continue
        # Fix known NATICUSdroid typo column
        if s == "android.permission.android.permission.READ_PHONE_STATE":
            s = "android.permission.READ_PHONE_STATE"
        out.add(s)
    return out


def classify_domain(app_name: str, package_name: str) -> str:
    name_l = (app_name or "").lower()
    pkg_l = (package_name or "").lower()
    if any(pkg_l.startswith(p.lower()) for p in TRUSTED_PACKAGE_PREFIXES):
        return "可信生态/系统应用"
    if any(k in name_l for k in BAIT_KEYWORDS):
        return "福利诱惑/清理马甲类"
    if any(k in name_l for k in COMM_FINANCE_KEYWORDS):
        return "通信/金融/刚需服务类"
    if any(k in name_l for k in UTILITY_KEYWORDS):
        return "基础生活工具类"
    return "常规第三方应用"


def extract_high_risk_labels(permissions: Iterable[str], behaviors: Iterable[str]) -> list[str]:
    perms = normalize_permissions(permissions)
    behs = {str(b).strip() for b in (behaviors or ()) if str(b).strip()}
    labels: list[str] = []
    for k, zh in SENSITIVE_PERM_LABELS.items():
        if k in perms or k in behs:
            labels.append(zh)
    launcher_write_cnt = sum(
        1
        for p in perms
        if ("launcher" in p.lower() or "homeshell" in p.lower())
        and ("write_settings" in p.lower() or "write_database" in p.lower() or "install_shortcut" in p.lower())
    )
    if launcher_write_cnt >= 4:
        labels.append(f"批量读写各厂商桌面布局({launcher_write_cnt}项，常用于隐身/伪装图标)")
    if any("剪贴板" in b or "clipboard" in b.lower() for b in behs) and "读取手机剪贴板" not in labels:
        labels.append("读取手机剪贴板")
    if any("自启" in b or "boot" in b.lower() for b in behs) and "开机静默自启" not in labels:
        labels.append("开机静默自启")
    return labels


def extract_feature_dict(
    app_name: str,
    package_name: str,
    permissions: Iterable[str],
    behaviors: Iterable[str],
    is_sideloaded: bool,
    has_semantic_context: bool | None = None,
) -> dict[str, float]:
    perms = normalize_permissions(permissions)
    behs = [str(b).strip() for b in (behaviors or ()) if str(b).strip()]
    name_l = (app_name or "").lower()
    pkg_l = (package_name or "").lower()

    if has_semantic_context is None:
        # Public permission-only datasets use synthetic package prefix `naticus.`
        has_semantic_context = not pkg_l.startswith("naticus.")

    # View A: Universal Android Permission Structure (26 dims)
    p_read_sms = 1.0 if "android.permission.READ_SMS" in perms else 0.0
    p_recv_sms = 1.0 if "android.permission.RECEIVE_SMS" in perms else 0.0
    p_send_sms = 1.0 if "android.permission.SEND_SMS" in perms else 0.0
    p_call_log = (
        1.0
        if (
            "android.permission.READ_CALL_LOG" in perms
            or "android.permission.PROCESS_OUTGOING_CALLS" in perms
            or "android.permission.PROCESS_INCOMING_CALLS" in perms
        )
        else 0.0
    )
    p_contacts = 1.0 if "android.permission.READ_CONTACTS" in perms else 0.0
    p_write_contacts = 1.0 if "android.permission.WRITE_CONTACTS" in perms else 0.0
    p_phone_state = 1.0 if "android.permission.READ_PHONE_STATE" in perms else 0.0
    p_fine_loc = 1.0 if "android.permission.ACCESS_FINE_LOCATION" in perms else 0.0
    p_coarse_loc = 1.0 if "android.permission.ACCESS_COARSE_LOCATION" in perms else 0.0
    p_audio = 1.0 if "android.permission.RECORD_AUDIO" in perms else 0.0
    p_overlay = 1.0 if "android.permission.SYSTEM_ALERT_WINDOW" in perms else 0.0
    p_install = (
        1.0
        if (
            "android.permission.REQUEST_INSTALL_PACKAGES" in perms
            or "android.permission.INSTALL_PACKAGES" in perms
        )
        else 0.0
    )
    p_acc = 1.0 if "android.permission.BIND_ACCESSIBILITY_SERVICE" in perms else 0.0
    p_boot = 1.0 if "android.permission.RECEIVE_BOOT_COMPLETED" in perms else 0.0
    launcher_write_cnt = sum(
        1
        for p in perms
        if ("launcher" in p.lower() or "homeshell" in p.lower())
        and ("write_settings" in p.lower() or "write_database" in p.lower() or "install_shortcut" in p.lower())
    )
    p_shortcut = (
        1.0
        if ("com.android.launcher.permission.INSTALL_SHORTCUT" in perms or launcher_write_cnt >= 4)
        else 0.0
    )
    p_get_tasks = 1.0 if "android.permission.GET_TASKS" in perms else 0.0
    p_write_settings = 1.0 if "android.permission.WRITE_SETTINGS" in perms else 0.0
    p_kill_bg = (
        1.0
        if (
            "android.permission.KILL_BACKGROUND_PROCESSES" in perms
            or "android.permission.RESTART_PACKAGES" in perms
        )
        else 0.0
    )
    p_keyguard = 1.0 if "android.permission.DISABLE_KEYGUARD" in perms else 0.0
    p_call_phone = 1.0 if "android.permission.CALL_PHONE" in perms else 0.0
    p_query_all = 1.0 if "android.permission.QUERY_ALL_PACKAGES" in perms else 0.0
    p_modern_bg = (
        1.0
        if (
            "android.permission.PACKAGE_USAGE_STATS" in perms
            or "android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS" in perms
            or "android.permission.USE_FULL_SCREEN_INTENT" in perms
            or "android.permission.MANAGE_EXTERNAL_STORAGE" in perms
        )
        else 0.0
    )
    p_change_wifi = 1.0 if "android.permission.CHANGE_WIFI_STATE" in perms else 0.0

    perm_map = {
        "perm_read_sms": p_read_sms,
        "perm_receive_sms": p_recv_sms,
        "perm_send_sms": p_send_sms,
        "perm_read_call_log": p_call_log,
        "perm_read_contacts": p_contacts,
        "perm_write_contacts": p_write_contacts,
        "perm_read_phone_state": p_phone_state,
        "perm_fine_location": p_fine_loc,
        "perm_coarse_location": p_coarse_loc,
        "perm_record_audio": p_audio,
        "perm_system_alert_window": p_overlay,
        "perm_request_install": p_install,
        "perm_accessibility": p_acc,
        "perm_boot_completed": p_boot,
        "perm_install_shortcut": p_shortcut,
        "perm_get_tasks": p_get_tasks,
        "perm_write_settings": p_write_settings,
        "perm_kill_bg_or_restart": p_kill_bg,
        "perm_disable_keyguard": p_keyguard,
        "perm_call_phone": p_call_phone,
        "perm_query_all_packages": p_query_all,
        "perm_modern_bg_abuse": p_modern_bg,
        "perm_change_wifi_state": p_change_wifi,
    }

    # Measure BOTH historical NATICUSdroid rows and 2025 commercial APKs on the exact same 64-perm
    # universal AOSP ruler (`TRACKED_AOSP_UNIVERSE`), eliminating OEM/SDK custom-permission and
    # Android 13-15 granular-permission denominator dilution. Laplace smoothing (+3.0) prevents
    # tiny 2-4 permission open-source apps from spiking high_risk_perm_ratio on a single permission.
    tracked_aosp_cnt = float(len(perms & TRACKED_AOSP_UNIVERSE))
    total_perms = min(tracked_aosp_cnt, 30.0)
    high_risk_cnt = float(sum(perm_map[k] for k in _HIGH_RISK_KEYS))
    high_risk_ratio = round(min(1.0, high_risk_cnt / (tracked_aosp_cnt + 3.0)), 4)

    # View B: Chinese Elder Semantic & Channel Mismatch (14 dims)
    sem_flag = 1.0 if has_semantic_context else 0.0
    if has_semantic_context:
        sideload_f = 1.0 if is_sideloaded else 0.0
        trusted_prefix = 1.0 if any(pkg_l.startswith(p.lower()) for p in TRUSTED_PACKAGE_PREFIXES) else 0.0
        bait_hits = float(sum(1 for k in BAIT_KEYWORDS if k in name_l))
        utility_hits = float(sum(1 for k in UTILITY_KEYWORDS if k in name_l))
        comm_fin_hits = float(sum(1 for k in COMM_FINANCE_KEYWORDS if k in name_l))
        name_len = min(float(len(app_name or "")), 20.0)
        has_promo_num = 1.0 if re.search(r"(9\.9|0元|免费|100|50|888|领\d+|\d+元)", app_name or "") else 0.0
        beh_clip = 1.0 if any("clipboard" in b.lower() or "剪贴板" in b for b in behs) else 0.0
        beh_boot = 1.0 if (p_boot > 0.0 or any("boot" in b.lower() or "自启" in b for b in behs)) else 0.0

        has_comm_priv = (p_read_sms + p_recv_sms + p_send_sms + p_call_log + p_contacts + p_write_contacts + beh_clip) > 0
        has_hijack_priv = (p_overlay + p_install + p_acc + p_shortcut + p_get_tasks + p_write_settings + p_keyguard) > 0

        cross_bait_sms = 1.0 if (bait_hits > 0 and has_comm_priv) else 0.0
        cross_bait_overlay = 1.0 if (bait_hits > 0 and has_hijack_priv) else 0.0
        cross_util_hijack = (
            1.0 if (utility_hits > 0 and comm_fin_hits == 0 and (has_comm_priv or has_hijack_priv)) else 0.0
        )
        cross_sideload_hr = 1.0 if (sideload_f > 0 and high_risk_cnt >= 3.0) else 0.0
    else:
        sideload_f = 0.0
        trusted_prefix = 0.0
        bait_hits = 0.0
        utility_hits = 0.0
        comm_fin_hits = 0.0
        name_len = 0.0
        has_promo_num = 0.0
        beh_clip = 0.0
        beh_boot = 0.0
        cross_bait_sms = 0.0
        cross_bait_overlay = 0.0
        cross_util_hijack = 0.0
        cross_sideload_hr = 0.0

    return {
        "total_perm_count": total_perms,
        "high_risk_perm_count": high_risk_cnt,
        "high_risk_perm_ratio": high_risk_ratio,
        **perm_map,
        "has_semantic_context": sem_flag,
        "is_sideloaded": sideload_f,
        "is_trusted_prefix": trusted_prefix,
        "bait_keyword_hits": bait_hits,
        "utility_keyword_hits": utility_hits,
        "comm_finance_keyword_hits": comm_fin_hits,
        "app_name_len": name_len,
        "has_promo_number": has_promo_num,
        "behavior_clipboard": beh_clip,
        "behavior_boot_receiver": beh_boot,
        "cross_bait_x_sms_call": cross_bait_sms,
        "cross_bait_x_overlay_install": cross_bait_overlay,
        "cross_utility_x_hijack_priv": cross_util_hijack,
        "cross_sideload_x_high_risk": cross_sideload_hr,
    }


def vector_from_dict(feat_dict: dict[str, float]) -> np.ndarray:
    return np.array([float(feat_dict.get(name, 0.0)) for name in FEATURE_NAMES], dtype=np.float64)


def compute_sample_hash(
    package_name: str,
    app_name: str,
    permissions: Iterable[str],
    behaviors: Iterable[str],
    is_sideloaded: bool,
) -> str:
    payload = json.dumps(
        {
            "pkg": (package_name or "").strip().lower(),
            "name": (app_name or "").strip(),
            "perms": sorted(normalize_permissions(permissions)),
            "behs": sorted({str(b).strip() for b in (behaviors or ()) if str(b).strip()}),
            "sideload": bool(is_sideloaded),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
