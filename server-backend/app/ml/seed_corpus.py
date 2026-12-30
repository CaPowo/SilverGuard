"""
Expanded 360-Sample Balanced Chinese Elder-Security Domain Corpus (`SEED_CORPUS`, v2).
Strict 1:1 Class Balance (180 Rogue + 180 Benign) to prevent `has_semantic_context` bias:
  - R1 (60 Rogue): Bait sideloaded elder-scam apps (领鸡蛋 / 领红包 / 走路赚钱 / 领话费)
  - R2 (60 Rogue, Hard Positives): Store-distributed (is_sideloaded=False) adware / fake cleaners / WiFi boosters
  - R3 (60 Rogue, Hard Positives): Ordinary utility names (NO bait keywords) stealing SMS/Overlay/Accessibility/Shortcut
  - B1 (90 Benign, Hard Negatives): Major legitimate high-privilege domestic apps (WeChat, Alipay, Banks, Telecom, Maps, Accessibility)
  - B2 (90 Benign): Clean daily & elder-friendly utility apps
"""
from __future__ import annotations

from typing import Any

# Standard Android permission constants
P_NET = "android.permission.INTERNET"
P_NET_STATE = "android.permission.ACCESS_NETWORK_STATE"
P_WIFI_STATE = "android.permission.ACCESS_WIFI_STATE"
P_CHANGE_WIFI = "android.permission.CHANGE_WIFI_STATE"
P_READ_SMS = "android.permission.READ_SMS"
P_RECV_SMS = "android.permission.RECEIVE_SMS"
P_SEND_SMS = "android.permission.SEND_SMS"
P_CALL_LOG = "android.permission.READ_CALL_LOG"
P_CALL_PHONE = "android.permission.CALL_PHONE"
P_CONTACTS = "android.permission.READ_CONTACTS"
P_WRITE_CONTACTS = "android.permission.WRITE_CONTACTS"
P_OVERLAY = "android.permission.SYSTEM_ALERT_WINDOW"
P_INSTALL = "android.permission.REQUEST_INSTALL_PACKAGES"
P_ACC = "android.permission.BIND_ACCESSIBILITY_SERVICE"
P_BOOT = "android.permission.RECEIVE_BOOT_COMPLETED"
P_SHORTCUT = "com.android.launcher.permission.INSTALL_SHORTCUT"
P_GET_TASKS = "android.permission.GET_TASKS"
P_WRITE_SETTINGS = "android.permission.WRITE_SETTINGS"
P_KILL_BG = "android.permission.KILL_BACKGROUND_PROCESSES"
P_KEYGUARD = "android.permission.DISABLE_KEYGUARD"
P_LOC_FINE = "android.permission.ACCESS_FINE_LOCATION"
P_LOC_COARSE = "android.permission.ACCESS_COARSE_LOCATION"
P_AUDIO = "android.permission.RECORD_AUDIO"
P_PHONE = "android.permission.READ_PHONE_STATE"
P_CAMERA = "android.permission.CAMERA"
P_READ_EXT = "android.permission.READ_EXTERNAL_STORAGE"
P_WRITE_EXT = "android.permission.WRITE_EXTERNAL_STORAGE"
P_WAKE = "android.permission.WAKE_LOCK"
P_VIBRATE = "android.permission.VIBRATE"
P_QUERY_ALL = "android.permission.QUERY_ALL_PACKAGES"
P_USAGE = "android.permission.PACKAGE_USAGE_STATS"
P_IGNORE_BATT = "android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS"
P_FULLSCREEN = "android.permission.USE_FULL_SCREEN_INTENT"
P_FG_SVC = "android.permission.FOREGROUND_SERVICE"
P_BT = "android.permission.BLUETOOTH"
P_MOD_AUDIO = "android.permission.MODIFY_AUDIO_SETTINGS"
P_CHG_NET = "android.permission.CHANGE_NETWORK_STATE"
P_GET_ACC = "android.permission.GET_ACCOUNTS"
P_USER_PRESENT = "android.permission.RECEIVE_USER_PRESENT"
P_READ_SYNC = "android.permission.READ_SYNC_SETTINGS"
P_WRITE_SYNC = "android.permission.WRITE_SYNC_SETTINGS"
P_CLEAR_CACHE = "android.permission.CLEAR_APP_CACHE"
P_FLASH = "android.permission.FLASHLIGHT"
P_NFC = "android.permission.NFC"
P_FINGER = "android.permission.USE_FINGERPRINT"
P_MANAGE_EXT = "android.permission.MANAGE_EXTERNAL_STORAGE"

# Realistic normal commercial Android SDK background permissions (shared by BOTH modern legit
# super-apps and modern commercial store adware/cleaners, eliminating permission-count shortcuts).
_COMMERCIAL_SDK_NORMAL = [
    P_NET, P_NET_STATE, P_WIFI_STATE, P_WAKE, P_VIBRATE, P_FG_SVC,
    P_BT, P_MOD_AUDIO, P_CHG_NET, P_GET_ACC, P_USER_PRESENT, P_READ_SYNC, P_WRITE_SYNC,
]


def _make(
    pkg: str,
    name: str,
    sideloaded: bool,
    perms: list[str],
    behs: list[str],
    label: int,
    cohort: str,
) -> dict[str, Any]:
    return {
        "package_name": pkg,
        "app_name": name,
        "is_sideloaded": sideloaded,
        "permissions": perms,
        "behaviors": behs,
        "label": label,
        "cohort": cohort,
    }


def _build_seed_corpus() -> list[dict[str, Any]]:
    samples: list[dict[str, Any]] = []

    # =========================================================================
    # R1: 60 Rogue Bait Sideloaded Elder-Scam Apps (label=1, is_sideloaded=True)
    # =========================================================================
    r1_names = [
        ("edu.hdu.demo.freeeggs", "天天免费领鸡蛋"),
        ("com.free.eggs.gift01", "领鸡蛋"),
        ("com.free.eggs.gift02", "社区福利免费领鸡蛋"),
        ("com.free.oil.bonus01", "领米面"),
        ("com.free.oil.bonus02", "免费送5斤大米"),
        ("com.cash.walk.step01", "走路赚"),
        ("com.cash.walk.step02", "天天计步领红包"),
        ("com.cash.walk.step03", "赚金币"),
        ("com.cash.walk.step04", "每日步数领现金"),
        ("com.cash.walk.step05", "领现金"),
        ("com.redpkt.grab01", "抢红包"),
        ("com.redpkt.grab02", "免费领888元红包"),
        ("com.redpkt.grab03", "看视频赚钱红包版"),
        ("com.redpkt.grab04", "刷视频领现金极速版"),
        ("com.redpkt.grab05", "惊喜抽奖免费领"),
        ("com.tel.fee.free01", "免费领50元话费"),
        ("com.tel.fee.free02", "签到免费充话费"),
        ("com.tel.fee.free03", "天天领100元话费"),
        ("com.elder.health.gift01", "中医养生领鸡蛋"),
        ("com.elder.health.gift02", "养生打卡领现金"),
        ("com.elder.dance.gift01", "广场舞领红包"),
        ("com.elder.dance.gift02", "跳广场舞赚金币"),
        ("com.elder.opera.gift01", "听戏曲免费领福利"),
        ("com.elder.opera.gift02", "免费听书领现金"),
        ("com.weather.gift01", "看天气领红包极速版"),
        ("com.calendar.gift01", "老黄历天天领福利"),
        ("com.shop.free01", "0元购免费领日用品"),
        ("com.shop.free02", "一元购抽奖领大奖"),
        ("com.shop.free03", "9.9福利超市免费送"),
        ("com.search.bonus01", "极速搜索领现金"),
        ("com.news.cash01", "看头条赚金币提现"),
        ("com.news.cash02", "读新闻免费领红包"),
        ("com.novel.cash01", "免费看小说领100元"),
        ("com.puzzle.cash01", "成语答题领红包"),
        ("com.puzzle.cash02", "猜歌名提现极速版"),
        ("com.drink.cash01", "喝水打卡领现金"),
        ("com.sleep.cash01", "早起签到赚金币"),
        ("com.charge.cash01", "充电赚钱领福利"),
        ("com.wifi.gift01", "连WiFi免费领鸡蛋"),
        ("com.clean.gift01", "清理手机领50元红包"),
        ("com.boost.gift01", "强力清理免费送礼"),
        ("com.antivirus.gift01", "病毒查杀免费领"),
        ("com.battery.gift01", "省电王签到领现金"),
        ("com.photo.gift01", "老照片修复免费领"),
        ("com.call.gift01", "视频通话领红包"),
        ("com.radio.gift01", "收音机听书赚金币"),
        ("com.cook.gift01", "家常菜谱领福利"),
        ("com.chess.gift01", "象棋对弈领现金"),
        ("com.mahjong.gift01", "天天麻将免费领奖"),
        ("com.farm.gift01", "开心种菜免费领鸡蛋"),
        ("com.tree.gift01", "浇水种果树免费送"),
        ("com.lottery.gift01", "幸运大转盘领大奖"),
        ("com.subsidy.fake01", "银龄补贴免费领"),
        ("com.subsidy.fake02", "养老金福利领取"),
        ("com.subsidy.fake03", "惠民消费券天天领"),
        ("com.mall.fake01", "拼团抽奖0元免费送"),
        ("com.live.fake01", "看直播领50元红包"),
        ("com.short.fake01", "极速短视频赚金币"),
        ("com.note.fake01", "语音记事免费领奖"),
        ("com.alarm.fake01", "大字闹钟领福利"),
    ]
    r1_perm_profiles = [
        # Mix of classic IMEI-era, modern Android 10+ (no READ_PHONE_STATE), & lean 4-perm Accessibility/Overlay bait
        ([P_NET, P_NET_STATE, P_READ_SMS, P_RECV_SMS, P_CONTACTS, P_CALL_LOG, P_OVERLAY, P_INSTALL, P_BOOT, P_PHONE, P_SHORTCUT], ["CLIPBOARD_ACCESS", "开机自启广播"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_WAKE, P_READ_SMS, P_OVERLAY, P_INSTALL, P_BOOT, P_GET_TASKS, P_QUERY_ALL, P_IGNORE_BATT], ["CLIPBOARD_ACCESS"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_CHG_NET, P_CHANGE_WIFI, P_VIBRATE, P_WAKE, P_ACC, P_OVERLAY, P_INSTALL, P_MANAGE_EXT], ["声明无障碍服务组件"]),
        ([P_NET, P_READ_SMS, P_SEND_SMS, P_RECV_SMS, P_PHONE, P_INSTALL, P_BOOT, P_KEYGUARD], ["CLIPBOARD_ACCESS"]),
        ([P_NET, P_WIFI_STATE, P_VIBRATE, P_OVERLAY, P_INSTALL, P_SHORTCUT, P_GET_TASKS, P_KILL_BG, P_BOOT, P_LOC_FINE, P_QUERY_ALL], ["开机自启广播"]),
        ([P_NET, P_READ_SMS, P_CONTACTS, P_AUDIO, P_LOC_FINE, P_OVERLAY, P_WRITE_SETTINGS, P_PHONE, P_USAGE], ["CLIPBOARD_ACCESS"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_CHG_NET, P_WAKE, P_BOOT, P_INSTALL, P_FULLSCREEN, P_MANAGE_EXT, P_PHONE], ["开机自启广播"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_CHG_NET, P_VIBRATE, P_OVERLAY, P_INSTALL, P_USAGE, P_QUERY_ALL, P_MANAGE_EXT], []),
    ]
    for i, (pkg, name) in enumerate(r1_names):
        perms, behs = r1_perm_profiles[i % len(r1_perm_profiles)]
        samples.append(_make(pkg, name, True, list(perms), list(behs), 1, "R1_BAIT_SIDELOAD"))

    # =========================================================================
    # R2: 60 Rogue Store-Distributed Adware/Cleaners (Hard Positives: is_sideloaded=False!)
    # =========================================================================
    r2_names = [
        ("com.store.clean.master01", "清理王"),
        ("com.store.clean.master02", "清理宝"),
        ("com.store.clean.master03", "全能垃圾清理王"),
        ("com.store.clean.master04", "极速清"),
        ("com.store.clean.master05", "微信专清极速版"),
        ("com.store.clean.master06", "清理盾"),
        ("com.store.clean.master07", "大字版清理大师"),
        ("com.store.clean.master08", "超强内存清理神器"),
        ("com.store.clean.master09", "手机瘦身清理助手"),
        ("com.store.clean.master10", "安心清理卫士"),
        ("com.store.power.saver01", "省电王"),
        ("com.store.power.saver02", "省电宝"),
        ("com.store.power.saver03", "电池修复省电宝"),
        ("com.store.power.saver04", "降温王"),
        ("com.store.power.saver05", "极速降温大师"),
        ("com.store.power.saver06", "电池健康优化管家"),
        ("com.store.wifi.key01", "WiFi万能极速钥匙"),
        ("com.store.wifi.key02", "免费WiFi信号增强"),
        ("com.store.wifi.key03", "全能WiFi连网大师"),
        ("com.store.wifi.key04", "极速WiFi管家"),
        ("com.store.wifi.key05", "随身免费WiFi助手"),
        ("com.store.wifi.key06", "一键畅连WiFi宝"),
        ("com.store.virus.scan01", "全能病毒查杀大师"),
        ("com.store.virus.scan02", "手机杀毒安全卫士"),
        ("com.store.virus.scan03", "极速安全查杀宝"),
        ("com.store.virus.scan04", "隐私清理杀毒王"),
        ("com.store.walk.ad01", "快乐走路计步宝"),
        ("com.store.walk.ad02", "趣步健康计步器"),
        ("com.store.walk.ad03", "天天健步领福利"),
        ("com.store.walk.ad04", "活力走步赚金币"),
        ("com.store.weather.ad01", "精准天气预报极速版"),
        ("com.store.weather.ad02", "大字语音天气管家"),
        ("com.store.weather.ad03", "实时气象清理助手"),
        ("com.store.weather.ad04", "天天好天气领红包"),
        ("com.store.cal.ad01", "中华老黄历万年历"),
        ("com.store.cal.ad02", "吉日万年历极速版"),
        ("com.store.cal.ad03", "顺历大字老黄历"),
        ("com.store.cal.ad04", "福气日历领福利"),
        ("com.store.book.ad01", "免费听书大全"),
        ("com.store.book.ad02", "畅听评书小说王"),
        ("com.store.book.ad03", "极速免费小说阅读"),
        ("com.store.book.ad04", "大字看小说极速版"),
        ("com.store.caller.ad01", "炫彩来电秀铃声"),
        ("com.store.caller.ad02", "热门来电视频秀"),
        ("com.store.caller.ad03", "酷炫主题壁纸大全"),
        ("com.store.caller.ad04", "动态锁屏壁纸王"),
        ("com.store.browser.ad01", "极速上网浏览器"),
        ("com.store.browser.ad02", "省流头条浏览器"),
        ("com.store.file.ad01", "全能文件清理管家"),
        ("com.store.file.ad02", "相册瘦身清理大师"),
        ("com.store.sound.ad01", "超大音量放大器"),
        ("com.store.sound.ad02", "手机清灰排水神器"),
        ("com.store.net.ad01", "网络测速加速大师"),
        ("com.store.net.ad02", "5G信号增强神器"),
        ("com.store.font.ad01", "老人大字体助手"),
        ("com.store.font.ad02", "超大桌面图标管家"),
        ("com.store.video.ad01", "广场舞高清视频极速版"),
        ("com.store.video.ad02", "经典戏曲大全极速版"),
        ("com.store.health.ad01", "每日养生堂极速版"),
        ("com.store.health.ad02", "中医经络养生宝"),
    ]
    r2_perm_profiles = [
        # Classic commercial store adware + modern lean 2025-2026 ad-SDK wrapper fingerprints (3~5 high-risk perms, no READ_PHONE_STATE)
        (_COMMERCIAL_SDK_NORMAL + [P_CLEAR_CACHE, P_CAMERA, P_READ_SMS, P_RECV_SMS, P_CONTACTS, P_OVERLAY, P_INSTALL, P_ACC, P_SHORTCUT, P_GET_TASKS, P_WRITE_SETTINGS, P_KILL_BG, P_AUDIO, P_QUERY_ALL, P_USAGE, P_MANAGE_EXT], ["声明无障碍服务组件", "频繁拉起广告页"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_OVERLAY, P_BOOT, P_SHORTCUT, P_GET_TASKS, P_WRITE_SETTINGS, P_KILL_BG, P_PHONE, P_QUERY_ALL, P_IGNORE_BATT], ["开机自启广播"]),
        (_COMMERCIAL_SDK_NORMAL + [P_OVERLAY, P_ACC, P_BOOT, P_GET_TASKS, P_KILL_BG, P_KEYGUARD, P_INSTALL, P_SHORTCUT, P_WRITE_SETTINGS, P_USAGE, P_FULLSCREEN, P_QUERY_ALL], ["开机自启广播", "频繁拉起广告页"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_CHG_NET, P_CHANGE_WIFI, P_FG_SVC, P_VIBRATE, P_WAKE, P_CAMERA, P_LOC_COARSE, P_INSTALL, P_QUERY_ALL, P_AUDIO, P_MANAGE_EXT], []),
        (_COMMERCIAL_SDK_NORMAL + [P_FLASH, P_OVERLAY, P_WRITE_SETTINGS, P_KEYGUARD, P_GET_TASKS, P_BOOT, P_INSTALL, P_SHORTCUT, P_KILL_BG, P_IGNORE_BATT, P_FULLSCREEN], ["后台保活唤醒"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_CHG_NET, P_CHANGE_WIFI, P_VIBRATE, P_WAKE, P_OVERLAY, P_INSTALL, P_USAGE, P_QUERY_ALL, P_MANAGE_EXT], []),
        ([P_NET, P_OVERLAY, P_SHORTCUT, P_INSTALL, P_ACC, P_BOOT, P_PHONE, P_CONTACTS, P_QUERY_ALL, P_USAGE], ["CLIPBOARD_ACCESS", "开机自启广播"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_CHG_NET, P_CHANGE_WIFI, P_FG_SVC, P_BOOT, P_GET_TASKS, P_INSTALL, P_LOC_FINE], ["开机自启广播"]),
    ]
    for i, (pkg, name) in enumerate(r2_names):
        perms, behs = r2_perm_profiles[i % len(r2_perm_profiles)]
        samples.append(_make(pkg, name, False, list(perms), list(behs), 1, "R2_STORE_ADWARE"))

    # =========================================================================
    # R3: 60 Rogue Stealth Ordinary-Named Utilities (Hard Positives: NO bait words!)
    # =========================================================================
    r3_names = [
        ("com.stealth.torch01", "手电筒"),
        ("com.stealth.torch02", "亮光手电筒"),
        ("com.stealth.torch03", "夜间照明手电"),
        ("com.stealth.torch04", "强光灯"),
        ("com.stealth.calc01", "计算器"),
        ("com.stealth.calc02", "大字语音计算器"),
        ("com.stealth.calc03", "生活换算计算器"),
        ("com.stealth.calc04", "房贷日常计算器"),
        ("com.stealth.cal01", "老黄历"),
        ("com.stealth.cal02", "万年历"),
        ("com.stealth.cal03", "节气日历通"),
        ("com.stealth.cal04", "家庭日程日历"),
        ("com.stealth.weather01", "天气通"),
        ("com.stealth.weather02", "本地气象预报"),
        ("com.stealth.weather03", "十五日天气查询"),
        ("com.stealth.weather04", "穿衣天气助手"),
        ("com.stealth.note01", "随手记便签"),
        ("com.stealth.note02", "语音记事本"),
        ("com.stealth.note03", "生活备忘录"),
        ("com.stealth.note04", "大字记事便签"),
        ("com.stealth.alarm01", "准点大字闹钟"),
        ("com.stealth.alarm02", "语音报时闹钟"),
        ("com.stealth.alarm03", "定时提醒闹钟"),
        ("com.stealth.compass01", "户外指南针"),
        ("com.stealth.compass02", "精准水平仪指南针"),
        ("com.stealth.magnifier01", "高清放大镜"),
        ("com.stealth.magnifier02", "老人阅读放大镜"),
        ("com.stealth.magnifier03", "老花镜助手"),
        ("com.stealth.recipe01", "家常美味菜谱"),
        ("com.stealth.recipe02", "四季养生食谱"),
        ("com.stealth.recipe03", "炖汤食谱大全"),
        ("com.stealth.recipe04", "糖尿病饮食菜谱"),
        ("com.stealth.wall01", "风景静态壁纸"),
        ("com.stealth.wall02", "花卉高清壁纸"),
        ("com.stealth.wall03", "山水书画壁纸"),
        ("com.stealth.ring01", "经典老歌铃声"),
        ("com.stealth.ring02", "大声来电铃声"),
        ("com.stealth.ring03", "自然音效铃声"),
        ("com.stealth.step01", "简易计步器"),
        ("com.stealth.step02", "每日健走记录"),
        ("com.stealth.step03", "晨练步数统计"),
        ("com.stealth.scan01", "二维码扫描工具"),
        ("com.stealth.scan02", "文档拍照扫描"),
        ("com.stealth.scan03", "识字拍照翻译"),
        ("com.stealth.album01", "本地电子相册"),
        ("com.stealth.album02", "音乐相册制作"),
        ("com.stealth.album03", "家庭影集相册"),
        ("com.stealth.radio01", "经典戏曲听书"),
        ("com.stealth.radio02", "京剧豫剧唱段"),
        ("com.stealth.radio03", "评书相声电台"),
        ("com.stealth.dance01", "晨练广场舞教学"),
        ("com.stealth.dance02", "太极八段锦教程"),
        ("com.stealth.novel01", "离线电子书阅读"),
        ("com.stealth.novel02", "经典名著听书"),
        ("com.stealth.ruler01", "手机直尺测量"),
        ("com.stealth.rec01", "会议录音笔"),
        ("com.stealth.mirror01", "随身化妆镜"),
        ("com.stealth.unit01", "单位换算工具"),
        ("com.stealth.bus01", "本地公交查询"),
        ("com.stealth.med01", "吃药定时提醒"),
    ]
    r3_perm_profiles = [
        ([P_NET, P_NET_STATE, P_READ_SMS, P_RECV_SMS, P_CONTACTS, P_BOOT, P_OVERLAY, P_QUERY_ALL], ["CLIPBOARD_ACCESS"]),
        (_COMMERCIAL_SDK_NORMAL + [P_OVERLAY, P_INSTALL, P_SHORTCUT, P_GET_TASKS, P_BOOT, P_WRITE_SETTINGS, P_KILL_BG, P_QUERY_ALL], ["开机自启广播"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_CHG_NET, P_CHANGE_WIFI, P_FG_SVC, P_VIBRATE, P_WAKE, P_INSTALL, P_QUERY_ALL, P_AUDIO, P_MANAGE_EXT], []),
        ([P_NET, P_WIFI_STATE, P_ACC, P_OVERLAY, P_BOOT, P_KEYGUARD, P_KILL_BG, P_USAGE, P_IGNORE_BATT], ["开机自启广播"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_CHG_NET, P_CHANGE_WIFI, P_FG_SVC, P_BOOT, P_GET_TASKS, P_INSTALL, P_LOC_FINE], ["开机自启广播"]),
        ([P_NET, P_CONTACTS, P_WRITE_CONTACTS, P_SEND_SMS, P_PHONE, P_GET_TASKS, P_BOOT], ["CLIPBOARD_ACCESS"]),
        ([P_NET, P_NET_STATE, P_WIFI_STATE, P_CHG_NET, P_VIBRATE, P_OVERLAY, P_INSTALL, P_USAGE, P_QUERY_ALL, P_MANAGE_EXT], []),
        (_COMMERCIAL_SDK_NORMAL + [P_OVERLAY, P_WRITE_SETTINGS, P_INSTALL, P_BOOT, P_SHORTCUT, P_PHONE, P_AUDIO, P_FULLSCREEN], ["开机自启广播"]),
    ]
    for i, (pkg, name) in enumerate(r3_names):
        perms, behs = r3_perm_profiles[i % len(r3_perm_profiles)]
        sideloaded = (i % 2 == 0)  # Half store, half sideloaded
        samples.append(_make(pkg, name, sideloaded, list(perms), list(behs), 1, "R3_STEALTH_UTILITY"))

    # =========================================================================
    # B1: 90 Benign High-Privilege Major Domestic Apps (Hard Negatives! label=0)
    # =========================================================================
    b1_specs: list[tuple[str, str, list[str]]] = [
        # Social & communication
        ("com.tencent.mm", "微信", [P_NET, P_NET_STATE, P_WIFI_STATE, P_CAMERA, P_AUDIO, P_LOC_FINE, P_LOC_COARSE, P_CONTACTS, P_READ_EXT, P_WRITE_EXT, P_VIBRATE, P_WAKE]),
        ("com.tencent.mobileqq", "QQ", [P_NET, P_NET_STATE, P_WIFI_STATE, P_CAMERA, P_AUDIO, P_LOC_FINE, P_CONTACTS, P_READ_EXT, P_WRITE_EXT, P_VIBRATE, P_PHONE]),
        ("com.alibaba.android.rimet", "钉钉", [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_LOC_FINE, P_CONTACTS, P_READ_EXT, P_WRITE_EXT, P_WAKE]),
        ("com.tencent.wework", "企业微信", [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_LOC_FINE, P_CONTACTS, P_READ_EXT, P_WRITE_EXT]),
        ("com.ss.android.lark", "飞书", [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_LOC_COARSE, P_READ_EXT, P_WRITE_EXT]),
        ("com.android.dialer", "电话", [P_CALL_LOG, P_CALL_PHONE, P_CONTACTS, P_WRITE_CONTACTS, P_PHONE, P_AUDIO]),
        ("com.android.mms", "短信", [P_READ_SMS, P_RECV_SMS, P_SEND_SMS, P_CONTACTS, P_PHONE]),
        ("com.android.contacts", "通讯录", [P_CONTACTS, P_WRITE_CONTACTS, P_CALL_LOG, P_CALL_PHONE]),
        # Payment & Major Banks (legitimately use phone state, location, camera, storage, sometimes overlay/SMS autofill)
        ("com.eg.android.AlipayGphone", "支付宝", [P_NET, P_NET_STATE, P_WIFI_STATE, P_CAMERA, P_LOC_FINE, P_LOC_COARSE, P_PHONE, P_CONTACTS, P_READ_EXT, P_WRITE_EXT, P_AUDIO]),
        ("com.unionpay", "云闪付", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT, P_WRITE_EXT]),
        ("com.icbc", "中国工商银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_LOC_COARSE, P_PHONE, P_CONTACTS, P_AUDIO, P_READ_EXT, P_WRITE_EXT]),
        ("com.chinamworld.main", "中国建设银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_CONTACTS, P_AUDIO, P_READ_EXT, P_WRITE_EXT]),
        ("com.abchina.ebank", "中国农业银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_AUDIO, P_READ_EXT, P_WRITE_EXT]),
        ("com.cmbchina.ccd.pluto.cmbActivity", "招商银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_CONTACTS, P_AUDIO, P_READ_EXT]),
        ("com.boc.bocsoft.mobile.boc", "中国银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_AUDIO, P_READ_EXT, P_WRITE_EXT]),
        ("com.bankcomm.Bankcomm", "交通银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_CONTACTS, P_READ_EXT]),
        ("com.yitong.mbank.psbc", "邮储银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT, P_WRITE_EXT]),
        ("com.pingan.paces.ccms", "平安口袋银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_AUDIO, P_READ_EXT]),
        ("com.spdb.mobilebank.per", "浦发银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT]),
        ("com.cib.cibmb", "兴业银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT]),
        ("com.ecitic.bank.mobile", "中信银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT]),
        ("com.cebbank.mobile.cemb", "光大银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT]),
        ("com.cmbc.cn.mobile", "民生银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT]),
        ("com.hxb.mobile", "华夏银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT]),
        ("com.cgbchina.xpt", "广发银行", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT]),
        # Telecom carriers
        ("com.greenpoint.android.mc10086.activity", "中国移动营业厅", [P_NET, P_NET_STATE, P_WIFI_STATE, P_LOC_FINE, P_PHONE, P_CONTACTS, P_CALL_PHONE, P_CAMERA, P_READ_EXT]),
        ("com.sinovatech.unicom.ui", "中国联通营业厅", [P_NET, P_NET_STATE, P_WIFI_STATE, P_LOC_FINE, P_PHONE, P_CONTACTS, P_CALL_PHONE, P_CAMERA]),
        ("com.ct.client", "中国电信营业厅", [P_NET, P_NET_STATE, P_WIFI_STATE, P_LOC_FINE, P_PHONE, P_CONTACTS, P_CALL_PHONE, P_CAMERA]),
        # Maps, Navigation, Ride-hailing, Local Life
        ("com.autonavi.minimap", "高德地图", [P_NET, P_NET_STATE, P_WIFI_STATE, P_CHANGE_WIFI, P_LOC_FINE, P_LOC_COARSE, P_AUDIO, P_CAMERA, P_PHONE, P_READ_EXT, P_WRITE_EXT, P_WAKE]),
        ("com.baidu.baidumap", "百度地图", [P_NET, P_NET_STATE, P_WIFI_STATE, P_CHANGE_WIFI, P_LOC_FINE, P_LOC_COARSE, P_AUDIO, P_CAMERA, P_PHONE, P_READ_EXT, P_WRITE_EXT]),
        ("com.tencent.map", "腾讯地图", [P_NET, P_NET_STATE, P_WIFI_STATE, P_LOC_FINE, P_LOC_COARSE, P_AUDIO, P_PHONE, P_READ_EXT]),
        ("com.sdu.didi.psnger", "滴滴出行", [P_NET, P_NET_STATE, P_LOC_FINE, P_LOC_COARSE, P_AUDIO, P_CALL_PHONE, P_PHONE, P_CAMERA]),
        ("com.sankuai.meituan", "美团", [P_NET, P_NET_STATE, P_WIFI_STATE, P_LOC_FINE, P_LOC_COARSE, P_CAMERA, P_AUDIO, P_CALL_PHONE, P_READ_EXT, P_WRITE_EXT]),
        ("me.ele", "饿了么", [P_NET, P_NET_STATE, P_LOC_FINE, P_LOC_COARSE, P_CAMERA, P_CALL_PHONE, P_READ_EXT]),
        ("com.MobileTicket", "铁路12306", [P_NET, P_NET_STATE, P_LOC_COARSE, P_CAMERA, P_PHONE, P_READ_EXT]),
        ("com.sf.activity", "顺丰速运", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_CALL_PHONE, P_CONTACTS]),
        ("com.cainiao.wireless", "菜鸟裹裹", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_CALL_PHONE, P_READ_EXT]),
        ("ctrip.android.view", "携程旅行", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_AUDIO, P_CALL_PHONE, P_READ_EXT]),
        ("com.wudaokou.hippo", "盒马鲜生", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_READ_EXT]),
        ("com.jingdong.app.mall", "京东", [P_NET, P_NET_STATE, P_WIFI_STATE, P_LOC_COARSE, P_CAMERA, P_AUDIO, P_READ_EXT, P_WRITE_EXT]),
        ("com.taobao.taobao", "淘宝", [P_NET, P_NET_STATE, P_WIFI_STATE, P_LOC_COARSE, P_CAMERA, P_AUDIO, P_READ_EXT, P_WRITE_EXT]),
        ("com.xunmeng.pinduoduo", "拼多多", [P_NET, P_NET_STATE, P_WIFI_STATE, P_LOC_COARSE, P_CAMERA, P_AUDIO, P_READ_EXT]),
        # Official Gov, Medical & Anti-Fraud
        ("com.hicorenational.antifraud", "国家反诈中心", [P_NET, P_NET_STATE, P_PHONE, P_CALL_LOG, P_READ_SMS, P_OVERLAY, P_CAMERA, P_AUDIO, P_LOC_COARSE]),
        ("com.tmri.app.main", "交管12123", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT]),
        ("cn.gov.tax.its", "个人所得税", [P_NET, P_NET_STATE, P_CAMERA, P_PHONE, P_READ_EXT]),
        ("com.hanweb.android.zhejiang.activity", "浙里办", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_AUDIO, P_PHONE, P_READ_EXT]),
        ("com.gd.yueshengshi", "粤省事", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT]),
        ("com.wondersgroup.hs.sh", "随申办", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT]),
        ("cn.hsa.app", "国家医保服务平台", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_COARSE, P_PHONE, P_READ_EXT]),
        ("com.med.guahao.official", "微医挂号", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_COARSE, P_AUDIO, P_CALL_PHONE]),
        ("com.haodf.android", "好大夫在线", [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_LOC_COARSE, P_READ_EXT]),
        ("com.pingan.papd", "平安健康医疗", [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_LOC_COARSE, P_READ_EXT]),
        ("com.gov.einsurance.card", "电子社保卡", [P_NET, P_NET_STATE, P_CAMERA, P_LOC_COARSE, P_PHONE]),
        ("com.gov.rail.metro", "城市地铁出行", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_WIFI_STATE]),
        # Official Guardian, Accessibility, OEM Security & Smart Devices
        ("edu.hdu.silverguard", "银龄守护盾", [P_NET, P_NET_STATE, P_ACC, P_OVERLAY, P_BOOT, P_WAKE]),
        ("com.huawei.systemmanager", "华为手机管家", [P_NET, P_BOOT, P_PHONE, P_KILL_BG, P_WRITE_SETTINGS, P_READ_EXT]),
        ("com.miui.securitycenter", "小米安全中心", [P_NET, P_BOOT, P_PHONE, P_KILL_BG, P_WRITE_SETTINGS, P_READ_EXT]),
        ("com.coloros.phonemanager", "OPPO手机管家", [P_NET, P_BOOT, P_PHONE, P_KILL_BG, P_READ_EXT]),
        ("com.vivo.abe.manager", "vivo安全中心", [P_NET, P_BOOT, P_PHONE, P_KILL_BG, P_READ_EXT]),
        ("com.huawei.smarthome", "华为智慧生活", [P_NET, P_WIFI_STATE, P_CHANGE_WIFI, P_LOC_FINE, P_CAMERA, P_AUDIO]),
        ("com.xiaomi.smarthome", "米家智能家居", [P_NET, P_WIFI_STATE, P_CHANGE_WIFI, P_LOC_FINE, P_CAMERA, P_AUDIO]),
        ("com.xtc.watch", "小天才定位手表", [P_NET, P_LOC_FINE, P_LOC_COARSE, P_AUDIO, P_CAMERA, P_CONTACTS, P_CALL_PHONE]),
        ("com.elder.watch.guard", "亲情老人定位手表", [P_NET, P_LOC_FINE, P_LOC_COARSE, P_AUDIO, P_CALL_PHONE, P_CONTACTS]),
        ("com.nirenr.talkman", "天坦无障碍读屏", [P_ACC, P_AUDIO, P_VIBRATE, P_WAKE]),
        ("com.dianming.phoneapp", "点明无障碍读屏助手", [P_ACC, P_AUDIO, P_PHONE, P_WAKE]),
        ("com.google.android.marvin.talkback", "系统无障碍读屏", [P_ACC, P_AUDIO, P_VIBRATE]),
        ("com.iflytek.inputmethod", "讯飞语音输入法", [P_NET, P_AUDIO, P_VIBRATE, P_READ_EXT]),
        ("com.sohu.inputmethod.sogou", "搜狗输入法", [P_NET, P_AUDIO, P_VIBRATE, P_READ_EXT]),
        ("com.baidu.input", "百度输入法", [P_NET, P_AUDIO, P_VIBRATE, P_READ_EXT]),
        # Video, Meetings, Media, Cloud (legit multi-permission apps)
        ("com.ss.android.ugc.aweme", "抖音", [P_NET, P_NET_STATE, P_WIFI_STATE, P_CAMERA, P_AUDIO, P_LOC_COARSE, P_READ_EXT, P_WRITE_EXT]),
        ("com.smile.gifmaker", "快手", [P_NET, P_NET_STATE, P_WIFI_STATE, P_CAMERA, P_AUDIO, P_LOC_COARSE, P_READ_EXT, P_WRITE_EXT]),
        ("com.tencent.wemeet.app", "腾讯会议", [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_OVERLAY, P_WAKE, P_READ_EXT]),
        ("com.xingin.xhs", "小红书", [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_LOC_COARSE, P_READ_EXT, P_WRITE_EXT]),
        ("com.zhihu.android", "知乎", [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_READ_EXT]),
        ("tv.danmaku.bili", "哔哩哔哩", [P_NET, P_NET_STATE, P_WIFI_STATE, P_CAMERA, P_AUDIO, P_READ_EXT, P_WRITE_EXT]),
        ("com.tencent.qqlive", "腾讯视频", [P_NET, P_NET_STATE, P_WIFI_STATE, P_READ_EXT, P_WRITE_EXT, P_WAKE]),
        ("com.qiyi.video", "爱奇艺", [P_NET, P_NET_STATE, P_WIFI_STATE, P_READ_EXT, P_WRITE_EXT, P_WAKE]),
        ("com.youku.phone", "优酷视频", [P_NET, P_NET_STATE, P_WIFI_STATE, P_READ_EXT, P_WRITE_EXT, P_WAKE]),
        ("com.baidu.netdisk", "百度网盘", [P_NET, P_NET_STATE, P_WIFI_STATE, P_READ_EXT, P_WRITE_EXT, P_CAMERA, P_WAKE]),
        ("com.alicloud.databox", "阿里云盘", [P_NET, P_NET_STATE, P_READ_EXT, P_WRITE_EXT, P_CAMERA]),
        ("cn.wps.moffice_eng", "WPS办公", [P_NET, P_NET_STATE, P_READ_EXT, P_WRITE_EXT, P_CAMERA]),
        ("com.dianping.v1", "大众点评", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_CALL_PHONE, P_READ_EXT]),
        ("com.Qunar", "去哪儿旅行", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_CALL_PHONE]),
        ("com.tongcheng.android", "同程旅行", [P_NET, P_NET_STATE, P_LOC_FINE, P_CALL_PHONE]),
        ("com.taobao.trip", "飞猪旅行", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_CALL_PHONE]),
        ("com.jingyao.easybike", "哈啰出行", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_WIFI_STATE]),
        ("com.sankuai.meituan.takeoutnew", "美团外卖", [P_NET, P_NET_STATE, P_LOC_FINE, P_CALL_PHONE, P_CAMERA]),
        ("com.yaya.zone", "叮咚买菜", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA]),
        ("com.gotokeep.keep", "Keep健身", [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_AUDIO, P_WAKE]),
        ("com.huawei.health", "华为运动健康", [P_NET, P_NET_STATE, P_LOC_FINE, P_LOC_COARSE, P_WAKE, P_VIBRATE]),
    ]
    from app.ml.features import COMM_FINANCE_KEYWORDS, TRUSTED_PACKAGE_PREFIXES

    # Real 2025-2026 official/comm-finance domestic super-apps (WeChat/DingTalk/Banks/Maps/Gov)
    # legitimately declare self-update, floating voice/nav window, widget shortcut & boot push.
    _SUPERAPP_SELF_UPDATE_PERMS = [
        P_OVERLAY, P_INSTALL, P_BOOT, P_SHORTCUT, P_GET_TASKS, P_WRITE_SETTINGS, P_QUERY_ALL, P_IGNORE_BATT,
    ]
    for i, (pkg, name, perms) in enumerate(b1_specs):
        extra: list[str] = []
        pkg_l = pkg.lower()
        name_l = name.lower()
        is_official_or_cf = any(pkg_l.startswith(p.lower()) for p in TRUSTED_PACKAGE_PREFIXES) or any(
            k in name_l for k in COMM_FINANCE_KEYWORDS
        )
        if not pkg.startswith("com.android.") and pkg != "edu.hdu.silverguard":
            if i % 2 == 0:
                extra.extend(_COMMERCIAL_SDK_NORMAL)
            if is_official_or_cf and i % 2 == 0:
                extra.extend(_SUPERAPP_SELF_UPDATE_PERMS)
        full_perms = list(dict.fromkeys(list(perms) + extra))
        samples.append(_make(pkg, name, False, full_perms, [], 0, "B1_HIGH_PRIV_LEGIT"))

    # =========================================================================
    # B2: 90 Benign Everyday & Elder-Friendly Clean Utilities (label=0)
    # =========================================================================
    b2_specs: list[tuple[str, str, list[str]]] = [
        ("com.android.calculator2", "计算器", []),
        ("com.android.deskclock", "时钟", [P_BOOT, P_VIBRATE, P_WAKE]),
        ("com.android.calendar", "系统日历", [P_VIBRATE]),
        ("com.android.settings", "系统设置", [P_WIFI_STATE, P_CHANGE_WIFI]),
        ("com.android.camera2", "系统相机", [P_CAMERA, P_AUDIO, P_READ_EXT, P_WRITE_EXT]),
        ("com.android.gallery3d", "系统图库", [P_READ_EXT, P_WRITE_EXT]),
        ("com.android.soundrecorder", "系统录音机", [P_AUDIO, P_WRITE_EXT]),
        ("com.android.notes", "系统便签", [P_READ_EXT]),
        ("com.android.compass", "系统指南针", [P_LOC_COARSE]),
        ("com.android.weather", "系统天气", [P_NET, P_LOC_COARSE]),
        ("com.official.moji.weather", "墨迹天气", [P_NET, P_NET_STATE, P_LOC_COARSE]),
        ("com.caiyun.weather", "彩云天气", [P_NET, P_NET_STATE, P_LOC_COARSE]),
        ("com.china.weather.official", "中国天气通", [P_NET, P_NET_STATE, P_LOC_COARSE]),
        ("com.ximalaya.ting.android", "喜马拉雅听书", [P_NET, P_NET_STATE, P_AUDIO, P_WAKE]),
        ("com.music.classic.opera", "梨园戏曲听书", [P_NET, P_NET_STATE]),
        ("com.opera.peking.classic", "京剧名段欣赏", [P_NET, P_NET_STATE]),
        ("com.opera.yueju.app", "越剧戏曲大全", [P_NET, P_NET_STATE]),
        ("com.opera.huangmei.app", "黄梅戏经典选段", [P_NET, P_NET_STATE]),
        ("com.elder.dance.tangdou", "糖豆广场舞", [P_NET, P_NET_STATE, P_CAMERA, P_READ_EXT]),
        ("com.elder.taiji.lesson", "太极八段锦养生", [P_NET, P_NET_STATE]),
        ("com.cooking.xiachufang", "下厨房食谱", [P_NET, P_NET_STATE, P_CAMERA, P_READ_EXT]),
        ("com.cooking.douguo", "豆果美食菜谱", [P_NET, P_NET_STATE, P_READ_EXT]),
        ("com.cooking.home.soup", "家常煲汤菜谱", [P_NET]),
        ("com.clean.notes.simple", "极简记事便签", [P_NET]),
        ("com.clean.memo.voice", "语音备忘录纯净版", [P_AUDIO]),
        ("com.clean.album.family", "家庭相册", [P_CAMERA, P_READ_EXT]),
        ("com.edu.xuexi.video", "学习强国", [P_NET, P_NET_STATE, P_AUDIO, P_READ_EXT]),
        ("com.cctv.yangshipin", "央视频", [P_NET, P_NET_STATE, P_WAKE]),
        ("com.cntv.news", "央视新闻", [P_NET, P_NET_STATE]),
        ("com.peopledaily.news", "人民日报", [P_NET, P_NET_STATE]),
        ("com.thepaper.news", "澎湃新闻", [P_NET, P_NET_STATE]),
        ("com.xinhua.news", "新华社新闻", [P_NET, P_NET_STATE]),
        ("com.tencent.weread", "微信读书", [P_NET, P_NET_STATE, P_READ_EXT]),
        ("com.dragon.read.official", "番茄免费小说", [P_NET, P_NET_STATE, P_READ_EXT]),
        ("com.netease.cloudmusic", "网易云音乐", [P_NET, P_NET_STATE, P_AUDIO, P_WAKE]),
        ("com.tencent.qqmusic", "QQ音乐", [P_NET, P_NET_STATE, P_AUDIO, P_WAKE]),
        ("com.kugou.android.lite", "酷狗音乐", [P_NET, P_NET_STATE, P_AUDIO, P_WAKE]),
        ("com.dedao.luojilab", "得到听书", [P_NET, P_NET_STATE, P_AUDIO]),
        ("com.douban.frodo", "豆瓣", [P_NET, P_NET_STATE, P_CAMERA]),
        ("com.chess.tiantian.official", "天天象棋", [P_NET, P_NET_STATE]),
        ("com.weiqi.official.board", "弈客围棋", [P_NET, P_NET_STATE]),
        ("com.poker.doudizhu.clean", "欢乐斗地主", [P_NET, P_NET_STATE]),
        ("com.calligraphy.practice", "书法临摹字帖", [P_NET, P_READ_EXT]),
        ("com.poetry.tangsong", "唐诗宋词鉴赏", []),
        ("com.idiom.dict.clean", "汉语成语词典", []),
        ("com.xinhua.dict.official", "新华字典官方版", [P_NET, P_AUDIO]),
        ("com.translate.youdao", "网易有道词典", [P_NET, P_CAMERA, P_AUDIO]),
        ("com.clean.torch.pure", "纯净手电筒", [P_CAMERA]),
        ("com.clean.magnifier.pure", "极简放大镜", [P_CAMERA]),
        ("com.clean.calendar.pure", "极简万年历", [P_NET, P_NET_STATE, P_WIFI_STATE, P_LOC_FINE, P_LOC_COARSE, P_VIBRATE, P_WAKE]),
        ("com.clean.lunar.pure", "简约农历日历", [P_NET, P_NET_STATE, P_QUERY_ALL]),
        ("com.clean.clock.big", "老人大字时钟", [P_VIBRATE, P_FULLSCREEN]),
        ("com.clean.alarm.med", "按时吃药提醒", [P_VIBRATE, P_WAKE, P_FULLSCREEN]),
        ("com.clean.water.remind", "每日喝水记录", [P_VIBRATE]),
        ("com.clean.bp.log", "家庭血压记录本", []),
        ("com.clean.sugar.log", "血糖健康记录", []),
        ("com.clean.step.pure", "纯净计步器", [P_NET, P_NET_STATE, P_FG_SVC]),
        ("com.clean.unit.calc", "日常单位换算", [P_NET, P_NET_STATE, P_WIFI_STATE, P_QUERY_ALL]),
        ("com.clean.ruler.pure", "极简直尺测量", [P_OVERLAY, P_FULLSCREEN]),
        ("com.clean.level.pure", "简易水平仪", [P_NET, P_NET_STATE, P_KILL_BG, P_QUERY_ALL, P_MANAGE_EXT]),
        ("com.clean.qr.pure", "极简二维码扫描", [P_CAMERA]),
        ("com.clean.pdf.reader", "极简PDF阅读器", [P_READ_EXT]),
        ("com.clean.ebook.local", "本地电子书阅读", [P_READ_EXT]),
        ("com.clean.radio.fm", "中国广播电台", [P_NET, P_NET_STATE]),
        ("com.clean.podcast.fm", "小宇宙播客", [P_NET, P_NET_STATE, P_WAKE]),
        ("com.clean.flower.id", "形色识花植物", [P_NET, P_CAMERA]),
        ("com.clean.bird.guide", "观鸟图鉴手册", [P_NET]),
        ("com.clean.garden.care", "阳台养花指南", [P_NET]),
        ("com.clean.tea.culture", "中国茶文化百科", [P_NET]),
        ("com.clean.travel.note", "马蜂窝游记", [P_NET, P_LOC_COARSE]),
        ("com.clean.bus.official", "车来了公交查询", [P_NET, P_LOC_COARSE]),
        ("com.clean.subway.map", "全国地铁线路图", [P_NET]),
        ("com.clean.express.check", "快递100查询", [P_NET, P_CAMERA]),
        ("com.clean.post.china", "中国邮政微邮局", [P_NET, P_CAMERA]),
        ("com.clean.library.digital", "国家数字图书馆", [P_NET, P_READ_EXT]),
        ("com.clean.museum.palace", "数字故宫导览", [P_NET, P_AUDIO]),
        ("com.clean.museum.national", "国家博物馆导览", [P_NET, P_AUDIO]),
        ("com.clean.yoga.gentle", "中老年舒缓健身", [P_NET]),
        ("com.clean.sleep.white", "助眠白噪音", [P_WAKE]),
        ("com.clean.breath.calm", "呼吸引导放松", [P_VIBRATE]),
        ("com.clean.sudoku.game", "经典数独益智", []),
        ("com.clean.memory.train", "长辈益智记忆训练", []),
        ("com.clean.photo.frame", "简约电子相框", [P_READ_EXT]),
        ("com.clean.weather.widget", "极简桌面天气", [P_NET, P_LOC_COARSE]),
        ("com.clean.grocery.list", "买菜清单备忘", []),
        ("com.clean.ledger.home", "家庭日常记账本", []),
        ("com.clean.timetable.train", "列车时刻表离线版", []),
        ("com.clean.emergency.card", "长辈紧急联系卡", [P_CALL_PHONE]),
        ("com.clean.firstaid.guide", "家庭急救知识手册", []),
        ("com.clean.pension.calc", "养老金测算小工具", []),
    ]
    for pkg, name, perms in b2_specs:
        samples.append(_make(pkg, name, False, perms, [], 0, "B2_CLEAN_UTILITY"))

    assert len(samples) == 360, f"Expected 360 seed samples, got {len(samples)}"
    assert len({s["package_name"] for s in samples}) == 360, "Duplicate package_name in SEED_APP_SAMPLES"
    assert sum(1 for s in samples if s["label"] == 1) == 180
    assert sum(1 for s in samples if s["label"] == 0) == 180
    return samples


SEED_APP_SAMPLES: list[dict[str, Any]] = _build_seed_corpus()
