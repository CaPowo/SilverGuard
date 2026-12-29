"""
Curated Chinese Elder-Security Seed Corpus (60 balanced samples: 30 Rogue / 30 Benign).
Populates `app_feature_samples` on initial bootstrap so all 5 ML algorithms
(rule_tree, logistic_regression, random_forest, gbdt, mlp) can be trained and benchmarked immediately.
"""
from __future__ import annotations

from typing import Any

P_NET = "android.permission.INTERNET"
P_READ_SMS = "android.permission.READ_SMS"
P_RECV_SMS = "android.permission.RECEIVE_SMS"
P_SEND_SMS = "android.permission.SEND_SMS"
P_CALL_LOG = "android.permission.READ_CALL_LOG"
P_CONTACTS = "android.permission.READ_CONTACTS"
P_OVERLAY = "android.permission.SYSTEM_ALERT_WINDOW"
P_INSTALL = "android.permission.REQUEST_INSTALL_PACKAGES"
P_ACC = "android.permission.BIND_ACCESSIBILITY_SERVICE"
P_BOOT = "android.permission.RECEIVE_BOOT_COMPLETED"
P_LOC = "android.permission.ACCESS_FINE_LOCATION"
P_AUDIO = "android.permission.RECORD_AUDIO"
P_PHONE = "android.permission.READ_PHONE_STATE"
P_CAMERA = "android.permission.CAMERA"

SEED_APP_SAMPLES: list[dict[str, Any]] = [
    # ==================== 30 ROGUE / MALICIOUS SAMPLES (label=1) ====================
    {"package_name": "edu.hdu.demo.freeeggs", "app_name": "免费领鸡蛋", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_RECV_SMS, P_CALL_LOG, P_CONTACTS, P_OVERLAY, P_INSTALL, P_BOOT, P_LOC, P_PHONE], "behaviors": ["CLIPBOARD_ACCESS", "开机自启广播"], "label": 1},
    {"package_name": "com.bait.egg.welfare01", "app_name": "天天免费领土鸡蛋", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_OVERLAY, P_INSTALL, P_BOOT], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.cash.walk.redpacket", "app_name": "走路领红包极速版", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_CALL_LOG, P_OVERLAY, P_BOOT, P_PHONE], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.super.clean.master88", "app_name": "强力清理大师", "is_sideloaded": True, "permissions": [P_NET, P_OVERLAY, P_INSTALL, P_ACC, P_BOOT, P_PHONE], "behaviors": ["开机自启广播"], "label": 1},
    {"package_name": "com.speed.cooler.pro", "app_name": "手机降温病毒查杀", "is_sideloaded": True, "permissions": [P_NET, P_OVERLAY, P_INSTALL, P_BOOT, P_READ_SMS], "behaviors": ["开机自启广播"], "label": 1},
    {"package_name": "com.wifi.free.unlock99", "app_name": "WiFi万能极速连", "is_sideloaded": True, "permissions": [P_NET, P_LOC, P_OVERLAY, P_INSTALL, P_BOOT, P_PHONE, P_CONTACTS], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.watch.video.money", "app_name": "看视频赚钱提现88元", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_RECV_SMS, P_OVERLAY, P_INSTALL], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.battery.save.king", "app_name": "省电大师极速版", "is_sideloaded": True, "permissions": [P_NET, P_OVERLAY, P_ACC, P_BOOT, P_INSTALL], "behaviors": ["开机自启广播"], "label": 1},
    {"package_name": "com.lucky.wheel.prize", "app_name": "天天抽奖领大奖", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_CALL_LOG, P_CONTACTS, P_OVERLAY], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.fake.flashlight.ad", "app_name": "超级手电筒", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_CALL_LOG, P_OVERLAY, P_BOOT], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.fake.calendar.spy", "app_name": "老黄历万年历福利版", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_RECV_SMS, P_CONTACTS, P_OVERLAY, P_INSTALL], "behaviors": ["开机自启广播"], "label": 1},
    {"package_name": "com.fake.weather.pop", "app_name": "精准天气领红包", "is_sideloaded": True, "permissions": [P_NET, P_LOC, P_OVERLAY, P_INSTALL, P_BOOT, P_READ_SMS], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.elder.step.cash", "app_name": "计步领现金", "is_sideloaded": True, "permissions": [P_NET, P_CALL_LOG, P_CONTACTS, P_OVERLAY, P_INSTALL, P_BOOT], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.free.oil.gift", "app_name": "免费领食用油", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_SEND_SMS, P_CALL_LOG, P_OVERLAY], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.gold.coin.farm", "app_name": "天天赚金币免费送", "is_sideloaded": False, "permissions": [P_NET, P_READ_SMS, P_OVERLAY, P_INSTALL, P_BOOT], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.clean.junk.fast", "app_name": "极速清理手机加速", "is_sideloaded": False, "permissions": [P_NET, P_OVERLAY, P_ACC, P_INSTALL, P_BOOT], "behaviors": ["开机自启广播"], "label": 1},
    {"package_name": "com.fake.opera.gift", "app_name": "戏曲大全免费领红包", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_CALL_LOG, P_OVERLAY, P_BOOT], "behaviors": [], "label": 1},
    {"package_name": "com.fake.magnifier.ad", "app_name": "老人放大镜极速版", "is_sideloaded": True, "permissions": [P_NET, P_CAMERA, P_READ_SMS, P_OVERLAY, P_INSTALL], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.scam.subsidy.claim", "app_name": "养老补贴一键领取", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_RECV_SMS, P_CALL_LOG, P_CONTACTS, P_ACC], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.scam.bank.refund", "app_name": "福利退费极速提现", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_RECV_SMS, P_SEND_SMS, P_ACC, P_OVERLAY], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.rogue.ringtone.pop", "app_name": "热门铃声领现金", "is_sideloaded": True, "permissions": [P_NET, P_OVERLAY, P_INSTALL, P_BOOT, P_PHONE], "behaviors": ["开机自启广播"], "label": 1},
    {"package_name": "com.rogue.wallpaper.ad", "app_name": "高清壁纸免费送", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_OVERLAY, P_INSTALL, P_BOOT], "behaviors": [], "label": 1},
    {"package_name": "com.spy.health.guide", "app_name": "中医养生领鸡蛋", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_CALL_LOG, P_CONTACTS, P_AUDIO], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.trojan.video.call", "app_name": "免费领50元话费", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_RECV_SMS, P_CALL_LOG, P_INSTALL], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.adware.dance.cash", "app_name": "广场舞领红包", "is_sideloaded": True, "permissions": [P_NET, P_OVERLAY, P_INSTALL, P_BOOT, P_CALL_LOG], "behaviors": ["开机自启广播"], "label": 1},
    {"package_name": "com.adware.clock.clean", "app_name": "大字闹钟强力清理", "is_sideloaded": True, "permissions": [P_NET, P_OVERLAY, P_ACC, P_BOOT], "behaviors": ["开机自启广播"], "label": 1},
    {"package_name": "com.spy.notepad.sms", "app_name": "语音便签极速版", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_RECV_SMS, P_CONTACTS, P_AUDIO], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},
    {"package_name": "com.rogue.browser.bonus", "app_name": "极速搜索领现金", "is_sideloaded": True, "permissions": [P_NET, P_OVERLAY, P_INSTALL, P_BOOT, P_READ_SMS], "behaviors": ["CLIPBOARD_ACCESS", "开机自启广播"], "label": 1},
    {"package_name": "com.rogue.safe.fake", "app_name": "病毒查杀免费领", "is_sideloaded": True, "permissions": [P_NET, P_OVERLAY, P_INSTALL, P_ACC, P_READ_SMS], "behaviors": ["开机自启广播"], "label": 1},
    {"package_name": "com.rogue.gift.daily", "app_name": "每日签到领米面油", "is_sideloaded": True, "permissions": [P_NET, P_READ_SMS, P_CALL_LOG, P_OVERLAY, P_INSTALL], "behaviors": ["CLIPBOARD_ACCESS"], "label": 1},

    # ==================== 30 BENIGN / LEGITIMATE SAMPLES (label=0) ====================
    {"package_name": "edu.hdu.silverguard", "app_name": "银龄守护盾", "is_sideloaded": False, "permissions": [P_NET, P_ACC], "behaviors": [], "label": 0},
    {"package_name": "com.android.calculator2", "app_name": "计算器", "is_sideloaded": False, "permissions": [], "behaviors": [], "label": 0},
    {"package_name": "com.android.deskclock", "app_name": "时钟", "is_sideloaded": False, "permissions": [P_BOOT], "behaviors": [], "label": 0},
    {"package_name": "com.android.calendar", "app_name": "系统日历", "is_sideloaded": False, "permissions": [], "behaviors": [], "label": 0},
    {"package_name": "com.android.contacts", "app_name": "通讯录", "is_sideloaded": False, "permissions": [P_CONTACTS, P_CALL_LOG], "behaviors": [], "label": 0},
    {"package_name": "com.android.dialer", "app_name": "电话", "is_sideloaded": False, "permissions": [P_CALL_LOG, P_CONTACTS, P_PHONE], "behaviors": [], "label": 0},
    {"package_name": "com.android.mms", "app_name": "短信", "is_sideloaded": False, "permissions": [P_READ_SMS, P_RECV_SMS, P_SEND_SMS], "behaviors": [], "label": 0},
    {"package_name": "com.tencent.mm", "app_name": "微信", "is_sideloaded": False, "permissions": [P_NET, P_CAMERA, P_AUDIO, P_LOC, P_CONTACTS], "behaviors": [], "label": 0},
    {"package_name": "com.eg.android.AlipayGphone", "app_name": "支付宝", "is_sideloaded": False, "permissions": [P_NET, P_CAMERA, P_LOC, P_PHONE], "behaviors": [], "label": 0},
    {"package_name": "com.alibaba.android.rimet", "app_name": "钉钉", "is_sideloaded": False, "permissions": [P_NET, P_CAMERA, P_AUDIO, P_LOC], "behaviors": [], "label": 0},
    {"package_name": "com.autonavi.minimap", "app_name": "高德地图", "is_sideloaded": False, "permissions": [P_NET, P_LOC, P_AUDIO], "behaviors": [], "label": 0},
    {"package_name": "com.official.weather", "app_name": "墨迹天气", "is_sideloaded": False, "permissions": [P_NET, P_LOC], "behaviors": [], "label": 0},
    {"package_name": "com.clean.notes.app", "app_name": "简易便签", "is_sideloaded": False, "permissions": [P_NET], "behaviors": [], "label": 0},
    {"package_name": "com.music.classic.opera", "app_name": "梨园戏曲听书", "is_sideloaded": False, "permissions": [P_NET], "behaviors": [], "label": 0},
    {"package_name": "com.elder.dance.club", "app_name": "糖豆广场舞", "is_sideloaded": False, "permissions": [P_NET, P_CAMERA], "behaviors": [], "label": 0},
    {"package_name": "com.cooking.recipes", "app_name": "下厨房养生食谱", "is_sideloaded": False, "permissions": [P_NET], "behaviors": [], "label": 0},
    {"package_name": "com.photo.gallery.clean", "app_name": "家庭相册", "is_sideloaded": False, "permissions": [P_CAMERA], "behaviors": [], "label": 0},
    {"package_name": "com.edu.xuexi.video", "app_name": "学习强国", "is_sideloaded": False, "permissions": [P_NET, P_AUDIO], "behaviors": [], "label": 0},
    {"package_name": "com.news.cctv.app", "app_name": "央视新闻", "is_sideloaded": False, "permissions": [P_NET], "behaviors": [], "label": 0},
    {"package_name": "com.railway.ticket12306", "app_name": "铁路12306", "is_sideloaded": False, "permissions": [P_NET, P_LOC, P_CAMERA], "behaviors": [], "label": 0},
    {"package_name": "com.hospital.reg.health", "app_name": "浙里办就医挂号", "is_sideloaded": False, "permissions": [P_NET, P_LOC, P_CAMERA], "behaviors": [], "label": 0},
    {"package_name": "com.bank.icbc.mobile", "app_name": "中国工商银行", "is_sideloaded": False, "permissions": [P_NET, P_CAMERA, P_LOC], "behaviors": [], "label": 0},
    {"package_name": "com.tool.compass.pure", "app_name": "极简指南针", "is_sideloaded": False, "permissions": [P_LOC], "behaviors": [], "label": 0},
    {"package_name": "com.tool.torch.pure", "app_name": "纯净手电筒", "is_sideloaded": False, "permissions": [P_CAMERA], "behaviors": [], "label": 0},
    {"package_name": "com.book.reader.elder", "app_name": "大字听书阅读", "is_sideloaded": False, "permissions": [P_NET], "behaviors": [], "label": 0},
    {"package_name": "com.bus.realtime.city", "app_name": "实时公交查询", "is_sideloaded": False, "permissions": [P_NET, P_LOC], "behaviors": [], "label": 0},
    {"package_name": "com.chess.chinese.game", "app_name": "天天象棋", "is_sideloaded": False, "permissions": [P_NET], "behaviors": [], "label": 0},
    {"package_name": "com.radio.fm.china", "app_name": "云听广播", "is_sideloaded": False, "permissions": [P_NET], "behaviors": [], "label": 0},
    {"package_name": "com.dict.hanzi.tool", "app_name": "新华字典", "is_sideloaded": False, "permissions": [P_NET, P_AUDIO], "behaviors": [], "label": 0},
    {"package_name": "com.timer.medicine.remind", "app_name": "按时吃药闹钟", "is_sideloaded": False, "permissions": [P_BOOT], "behaviors": [], "label": 0},
]
