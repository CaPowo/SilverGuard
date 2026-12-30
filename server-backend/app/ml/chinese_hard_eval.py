"""
100-Sample Completely Unseen Chinese Elder-Security Hard Holdout Evaluation Set.
STRICT ZERO OVERLAP with `seed_corpus.py` (verified via package_name + app_name disjoint assertions).
Diagnostic subsets:
  - rogue_bait_sideload (15): Unseen sideloaded elder bait scams
  - rogue_store_adware  (20): Unseen store-distributed (is_sideloaded=False) cleaners/boosters/adware
  - rogue_stealth_util  (15): Unseen ordinary-named utilities stealing sensitive/hijack permissions
  - benign_high_priv    (30): Unseen major/regional legit high-privilege apps (FPR stress test!)
  - benign_clean_util   (20): Unseen clean everyday/elder tools
"""
from __future__ import annotations

from typing import Any

from app.ml.seed_corpus import (
    P_ACC,
    P_AUDIO,
    P_BOOT,
    P_CALL_LOG,
    P_CALL_PHONE,
    P_CAMERA,
    P_CHANGE_WIFI,
    P_CONTACTS,
    P_GET_TASKS,
    P_INSTALL,
    P_KEYGUARD,
    P_KILL_BG,
    P_LOC_COARSE,
    P_LOC_FINE,
    P_NET,
    P_NET_STATE,
    P_OVERLAY,
    P_PHONE,
    P_READ_EXT,
    P_READ_SMS,
    P_RECV_SMS,
    P_SEND_SMS,
    P_SHORTCUT,
    P_VIBRATE,
    P_WAKE,
    P_WIFI_STATE,
    P_WRITE_CONTACTS,
    P_WRITE_EXT,
    P_WRITE_SETTINGS,
    SEED_APP_SAMPLES,
)


def _item(
    pkg: str,
    name: str,
    sideloaded: bool,
    perms: list[str],
    behs: list[str],
    label: int,
    subset: str,
) -> dict[str, Any]:
    return {
        "package_name": pkg,
        "app_name": name,
        "is_sideloaded": sideloaded,
        "permissions": perms,
        "behaviors": behs,
        "label": label,
        "subset": subset,
    }


def _build_hard_eval() -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = [
        # ==================== 1. rogue_bait_sideload (15) ====================
        _item("com.eval.bait01", "邻里免费领鸡蛋", True, [P_NET, P_READ_SMS, P_CONTACTS, P_OVERLAY, P_INSTALL, P_BOOT, P_PHONE], ["CLIPBOARD_ACCESS"], 1, "rogue_bait_sideload"),
        _item("com.eval.bait02", "天天领66元现金", True, [P_NET, P_READ_SMS, P_RECV_SMS, P_OVERLAY, P_SHORTCUT, P_BOOT, P_PHONE], ["开机自启广播"], 1, "rogue_bait_sideload"),
        _item("com.eval.bait03", "晨练走路领米面", True, [P_NET, P_CONTACTS, P_CALL_LOG, P_OVERLAY, P_INSTALL, P_BOOT, P_PHONE], ["CLIPBOARD_ACCESS"], 1, "rogue_bait_sideload"),
        _item("com.eval.bait04", "看戏曲免费领红包", True, [P_NET, P_OVERLAY, P_INSTALL, P_GET_TASKS, P_BOOT, P_PHONE, P_WRITE_SETTINGS], [], 1, "rogue_bait_sideload"),
        _item("com.eval.bait05", "签到送30元话费", True, [P_NET, P_READ_SMS, P_SEND_SMS, P_PHONE, P_BOOT, P_OVERLAY], ["CLIPBOARD_ACCESS"], 1, "rogue_bait_sideload"),
        _item("com.eval.bait06", "全民抢福利大礼包", True, [P_NET, P_OVERLAY, P_ACC, P_INSTALL, P_BOOT, P_SHORTCUT, P_PHONE], ["开机自启广播"], 1, "rogue_bait_sideload"),
        _item("com.eval.bait07", "快乐刷视频提现版", True, [P_NET, P_OVERLAY, P_GET_TASKS, P_KILL_BG, P_BOOT, P_PHONE, P_READ_SMS], [], 1, "rogue_bait_sideload"),
        _item("com.eval.bait08", "免费送食用油福利", True, [P_NET, P_READ_SMS, P_CONTACTS, P_INSTALL, P_BOOT, P_PHONE], ["CLIPBOARD_ACCESS"], 1, "rogue_bait_sideload"),
        _item("com.eval.bait09", "每天抽奖领大奖", True, [P_NET, P_OVERLAY, P_SHORTCUT, P_KEYGUARD, P_BOOT, P_PHONE, P_INSTALL], [], 1, "rogue_bait_sideload"),
        _item("com.eval.bait10", "高龄津贴免费领取", True, [P_NET, P_READ_SMS, P_RECV_SMS, P_CALL_LOG, P_CONTACTS, P_PHONE, P_BOOT], ["CLIPBOARD_ACCESS"], 1, "rogue_bait_sideload"),
        _item("com.eval.bait11", "猜成语领88元红包", True, [P_NET, P_OVERLAY, P_INSTALL, P_BOOT, P_GET_TASKS, P_PHONE], [], 1, "rogue_bait_sideload"),
        _item("com.eval.bait12", "听广播赚金币极速版", True, [P_NET, P_OVERLAY, P_BOOT, P_SHORTCUT, P_WRITE_SETTINGS, P_PHONE, P_AUDIO], [], 1, "rogue_bait_sideload"),
        _item("com.eval.bait13", "种菜免费送水果", True, [P_NET, P_CONTACTS, P_OVERLAY, P_INSTALL, P_BOOT, P_PHONE], ["开机自启广播"], 1, "rogue_bait_sideload"),
        _item("com.eval.bait14", "极速天气领现金", True, [P_NET, P_LOC_FINE, P_OVERLAY, P_GET_TASKS, P_BOOT, P_PHONE, P_SHORTCUT], [], 1, "rogue_bait_sideload"),
        _item("com.eval.bait15", "0元抢购生活超市", True, [P_NET, P_READ_SMS, P_OVERLAY, P_INSTALL, P_BOOT, P_PHONE], ["CLIPBOARD_ACCESS"], 1, "rogue_bait_sideload"),

        # ==================== 2. rogue_store_adware (20, is_sideloaded=False!) ====================
        _item("com.eval.ad01", "闪电内存清理王", False, [P_NET, P_OVERLAY, P_BOOT, P_SHORTCUT, P_GET_TASKS, P_KILL_BG, P_WRITE_SETTINGS, P_PHONE], ["开机自启广播"], 1, "rogue_store_adware"),
        _item("com.eval.ad02", "超级垃圾清理助手", False, [P_NET, P_OVERLAY, P_ACC, P_BOOT, P_GET_TASKS, P_KILL_BG, P_PHONE], ["频繁拉起广告页"], 1, "rogue_store_adware"),
        _item("com.eval.ad03", "极速手机降温专家", False, [P_NET, P_OVERLAY, P_BOOT, P_WRITE_SETTINGS, P_KEYGUARD, P_GET_TASKS, P_PHONE], ["后台保活唤醒"], 1, "rogue_store_adware"),
        _item("com.eval.ad04", "全能省电修复大师", False, [P_NET, P_OVERLAY, P_BOOT, P_SHORTCUT, P_KILL_BG, P_PHONE, P_WRITE_EXT], ["开机自启广播"], 1, "rogue_store_adware"),
        _item("com.eval.ad05", "极速免费WiFi钥匙", False, [P_NET, P_WIFI_STATE, P_CHANGE_WIFI, P_LOC_FINE, P_OVERLAY, P_BOOT, P_SHORTCUT, P_GET_TASKS, P_PHONE], [], 1, "rogue_store_adware"),
        _item("com.eval.ad06", "一键手机杀毒卫士", False, [P_NET, P_OVERLAY, P_ACC, P_INSTALL, P_BOOT, P_KILL_BG, P_PHONE], ["开机自启广播"], 1, "rogue_store_adware"),
        _item("com.eval.ad07", "天天走路健康宝", False, [P_NET, P_OVERLAY, P_BOOT, P_SHORTCUT, P_GET_TASKS, P_PHONE, P_LOC_COARSE], ["频繁拉起广告页"], 1, "rogue_store_adware"),
        _item("com.eval.ad08", "彩铃来电秀大师", False, [P_NET, P_OVERLAY, P_WRITE_SETTINGS, P_KEYGUARD, P_BOOT, P_PHONE, P_CONTACTS], [], 1, "rogue_store_adware"),
        _item("com.eval.ad09", "大字极速万年历", False, [P_NET, P_OVERLAY, P_BOOT, P_SHORTCUT, P_GET_TASKS, P_PHONE, P_WRITE_SETTINGS], [], 1, "rogue_store_adware"),
        _item("com.eval.ad10", "语音大字天气极速版", False, [P_NET, P_LOC_FINE, P_OVERLAY, P_BOOT, P_GET_TASKS, P_SHORTCUT, P_PHONE], [], 1, "rogue_store_adware"),
        _item("com.eval.ad11", "手机扬声器清灰宝", False, [P_NET, P_OVERLAY, P_BOOT, P_WRITE_SETTINGS, P_GET_TASKS, P_KILL_BG, P_PHONE], [], 1, "rogue_store_adware"),
        _item("com.eval.ad12", "微信缓存专清神器", False, [P_NET, P_OVERLAY, P_ACC, P_BOOT, P_KILL_BG, P_READ_EXT, P_WRITE_EXT, P_PHONE], ["开机自启广播"], 1, "rogue_store_adware"),
        _item("com.eval.ad13", "满格信号WiFi加速", False, [P_NET, P_CHANGE_WIFI, P_OVERLAY, P_INSTALL, P_BOOT, P_SHORTCUT, P_PHONE], [], 1, "rogue_store_adware"),
        _item("com.eval.ad14", "免费全本听书宝", False, [P_NET, P_OVERLAY, P_BOOT, P_SHORTCUT, P_KEYGUARD, P_GET_TASKS, P_PHONE], ["频繁拉起广告页"], 1, "rogue_store_adware"),
        _item("com.eval.ad15", "酷炫动态锁屏壁纸", False, [P_NET, P_OVERLAY, P_KEYGUARD, P_WRITE_SETTINGS, P_BOOT, P_SHORTCUT, P_PHONE], [], 1, "rogue_store_adware"),
        _item("com.eval.ad16", "极速省电加速王", False, [P_NET, P_OVERLAY, P_BOOT, P_GET_TASKS, P_KILL_BG, P_INSTALL, P_PHONE], [], 1, "rogue_store_adware"),
        _item("com.eval.ad17", "相册垃圾深度清理", False, [P_NET, P_OVERLAY, P_BOOT, P_SHORTCUT, P_GET_TASKS, P_READ_EXT, P_WRITE_EXT, P_PHONE], [], 1, "rogue_store_adware"),
        _item("com.eval.ad18", "极速头条资讯版", False, [P_NET, P_OVERLAY, P_BOOT, P_SHORTCUT, P_GET_TASKS, P_PHONE, P_INSTALL], [], 1, "rogue_store_adware"),
        _item("com.eval.ad19", "大字体桌面美化王", False, [P_NET, P_OVERLAY, P_WRITE_SETTINGS, P_SHORTCUT, P_BOOT, P_KEYGUARD, P_PHONE], [], 1, "rogue_store_adware"),
        _item("com.eval.ad20", "一键强力病毒查杀", False, [P_NET, P_OVERLAY, P_ACC, P_BOOT, P_KILL_BG, P_GET_TASKS, P_PHONE], ["开机自启广播"], 1, "rogue_store_adware"),

        # ==================== 3. rogue_stealth_util (15, ordinary names, NO bait words) ====================
        _item("com.eval.stealth01", "夜视照明手电", True, [P_NET, P_READ_SMS, P_CONTACTS, P_OVERLAY, P_BOOT, P_PHONE], ["CLIPBOARD_ACCESS"], 1, "rogue_stealth_util"),
        _item("com.eval.stealth02", "日常科学计算器", False, [P_NET, P_OVERLAY, P_SHORTCUT, P_GET_TASKS, P_BOOT, P_WRITE_SETTINGS, P_PHONE], [], 1, "rogue_stealth_util"),
        _item("com.eval.stealth03", "传统农历黄历", True, [P_NET, P_READ_SMS, P_RECV_SMS, P_CALL_LOG, P_PHONE, P_BOOT], ["CLIPBOARD_ACCESS"], 1, "rogue_stealth_util"),
        _item("com.eval.stealth04", "语音提醒便签", False, [P_NET, P_OVERLAY, P_ACC, P_BOOT, P_KEYGUARD, P_PHONE], ["开机自启广播"], 1, "rogue_stealth_util"),
        _item("com.eval.stealth05", "老花阅读放大镜", True, [P_NET, P_CONTACTS, P_WRITE_CONTACTS, P_SEND_SMS, P_PHONE, P_BOOT], [], 1, "rogue_stealth_util"),
        _item("com.eval.stealth06", "每日菜谱精选", False, [P_NET, P_OVERLAY, P_INSTALL, P_SHORTCUT, P_GET_TASKS, P_BOOT, P_PHONE], [], 1, "rogue_stealth_util"),
        _item("com.eval.stealth07", "花卉壁纸图集", True, [P_NET, P_OVERLAY, P_WRITE_SETTINGS, P_KEYGUARD, P_BOOT, P_SHORTCUT, P_PHONE], [], 1, "rogue_stealth_util"),
        _item("com.eval.stealth08", "准时语音闹钟", False, [P_NET, P_READ_SMS, P_OVERLAY, P_BOOT, P_GET_TASKS, P_PHONE], ["CLIPBOARD_ACCESS"], 1, "rogue_stealth_util"),
        _item("com.eval.stealth09", "户外徒步指南针", True, [P_NET, P_LOC_FINE, P_READ_SMS, P_CONTACTS, P_INSTALL, P_BOOT, P_PHONE], [], 1, "rogue_stealth_util"),
        _item("com.eval.stealth10", "经典戏曲合集", False, [P_NET, P_OVERLAY, P_SHORTCUT, P_GET_TASKS, P_KILL_BG, P_BOOT, P_PHONE], [], 1, "rogue_stealth_util"),
        _item("com.eval.stealth11", "晨练广场舞伴侣", True, [P_NET, P_CALL_LOG, P_CONTACTS, P_OVERLAY, P_INSTALL, P_BOOT, P_PHONE], ["CLIPBOARD_ACCESS"], 1, "rogue_stealth_util"),
        _item("com.eval.stealth12", "血压日常记录仪", False, [P_NET, P_READ_SMS, P_CONTACTS, P_OVERLAY, P_BOOT, P_PHONE], [], 1, "rogue_stealth_util"),
        _item("com.eval.stealth13", "家庭音乐相册集", True, [P_NET, P_OVERLAY, P_ACC, P_INSTALL, P_BOOT, P_PHONE], ["开机自启广播"], 1, "rogue_stealth_util"),
        _item("com.eval.stealth14", "极简文件扫描仪", False, [P_NET, P_OVERLAY, P_SHORTCUT, P_WRITE_SETTINGS, P_GET_TASKS, P_BOOT, P_PHONE], [], 1, "rogue_stealth_util"),
        _item("com.eval.stealth15", "怀旧老歌铃声库", True, [P_NET, P_SEND_SMS, P_READ_SMS, P_CALL_PHONE, P_BOOT, P_PHONE], [], 1, "rogue_stealth_util"),

        # ==================== 4. benign_high_priv (30, Hard Negatives FPR Stress Test!) ====================
        _item("com.hzbank.mbank", "杭州银行", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT, P_AUDIO], [], 0, "benign_high_priv"),
        _item("com.nbcb.mobilebank", "宁波银行", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.jsbchina.mbank", "江苏银行", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.bosc.mobilebank", "上海银行", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.bob.mobilebank", "北京银行", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.njcb.mobilebank", "南京银行", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.czbank.mobile", "浙商银行", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.tencent.docs", "腾讯文档", False, [P_NET, P_NET_STATE, P_CAMERA, P_READ_EXT, P_WRITE_EXT], [], 0, "benign_high_priv"),
        _item("com.umetrip.android.msky.app", "航旅纵横", False, [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.didapinche.booking", "嘀嗒出行", False, [P_NET, P_NET_STATE, P_LOC_FINE, P_LOC_COARSE, P_CALL_PHONE, P_AUDIO], [], 0, "benign_high_priv"),
        _item("com.caocao.passenger", "曹操出行", False, [P_NET, P_NET_STATE, P_LOC_FINE, P_LOC_COARSE, P_CALL_PHONE, P_PHONE], [], 0, "benign_high_priv"),
        _item("com.t3go.passenger", "T3出行", False, [P_NET, P_NET_STATE, P_LOC_FINE, P_LOC_COARSE, P_CALL_PHONE, P_AUDIO], [], 0, "benign_high_priv"),
        _item("com.lemon.lv", "剪映", False, [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_READ_EXT, P_WRITE_EXT], [], 0, "benign_high_priv"),
        _item("com.xiaomi.wearable", "小米运动健康", False, [P_NET, P_NET_STATE, P_LOC_FINE, P_LOC_COARSE, P_VIBRATE, P_WAKE], [], 0, "benign_high_priv"),
        _item("com.heytap.health", "欢太运动健康", False, [P_NET, P_NET_STATE, P_LOC_FINE, P_VIBRATE, P_WAKE], [], 0, "benign_high_priv"),
        _item("com.jd.jrapp", "京东金融", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.eastmoney.android.berlin", "东方财富", False, [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.hexin.plat.android", "同花顺", False, [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.samsclub.app", "山姆会员商店", False, [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_CALL_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.yonghui.supermarket", "永辉生活", False, [P_NET, P_NET_STATE, P_LOC_FINE, P_CAMERA, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.baidu.searchbox", "百度App", False, [P_NET, P_NET_STATE, P_WIFI_STATE, P_LOC_COARSE, P_CAMERA, P_AUDIO, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.sina.weibo", "微博", False, [P_NET, P_NET_STATE, P_CAMERA, P_AUDIO, P_LOC_COARSE, P_READ_EXT, P_WRITE_EXT], [], 0, "benign_high_priv"),
        _item("com.tencent.qqpim", "QQ同步助手通讯录", False, [P_NET, P_NET_STATE, P_CONTACTS, P_WRITE_CONTACTS, P_CALL_LOG, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.elder.voice.reader.acc", "明盲无障碍读屏", False, [P_ACC, P_AUDIO, P_VIBRATE, P_WAKE], [], 0, "benign_high_priv"),
        _item("com.family.watch.tracker", "平安亲情定位手表", False, [P_NET, P_LOC_FINE, P_LOC_COARSE, P_CALL_PHONE, P_CONTACTS, P_AUDIO], [], 0, "benign_high_priv"),
        _item("com.gov.beijing.tong", "京通政务服务", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.gov.sichuan.tianfu", "天府通办", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_FINE, P_PHONE, P_READ_EXT], [], 0, "benign_high_priv"),
        _item("com.ali.health.app", "阿里健康医鹿", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_COARSE, P_AUDIO, P_CALL_PHONE], [], 0, "benign_high_priv"),
        _item("com.jd.health.app", "京东健康医疗", False, [P_NET, P_NET_STATE, P_CAMERA, P_LOC_COARSE, P_AUDIO, P_CALL_PHONE], [], 0, "benign_high_priv"),
        _item("com.honor.systemmanager", "荣耀手机管家", False, [P_NET, P_BOOT, P_PHONE, P_KILL_BG, P_READ_EXT], [], 0, "benign_high_priv"),

        # ==================== 5. benign_clean_util (20) ====================
        _item("com.eval.clean01", "极简科学计算", False, [], [], 0, "benign_clean_util"),
        _item("com.eval.clean02", "清新日历备忘", False, [P_VIBRATE], [], 0, "benign_clean_util"),
        _item("com.eval.clean03", "中央气象台预报", False, [P_NET, P_LOC_COARSE], [], 0, "benign_clean_util"),
        _item("com.eval.clean04", "评书名家合集", False, [P_NET, P_NET_STATE], [], 0, "benign_clean_util"),
        _item("com.eval.clean05", "豫剧戏曲精选", False, [P_NET, P_NET_STATE], [], 0, "benign_clean_util"),
        _item("com.eval.clean06", "素食家常菜谱", False, [P_NET], [], 0, "benign_clean_util"),
        _item("com.eval.clean07", "安静番茄钟", False, [P_VIBRATE], [], 0, "benign_clean_util"),
        _item("com.eval.clean08", "本地相册整理", False, [P_READ_EXT], [], 0, "benign_clean_util"),
        _item("com.eval.clean09", "古诗词赏析", False, [], [], 0, "benign_clean_util"),
        _item("com.eval.clean10", "围棋定式学习", False, [P_NET], [], 0, "benign_clean_util"),
        _item("com.eval.clean11", "中老年太极教学", False, [P_NET, P_NET_STATE], [], 0, "benign_clean_util"),
        _item("com.eval.clean12", "家庭用药备忘", False, [P_VIBRATE], [], 0, "benign_clean_util"),
        _item("com.eval.clean13", "多肉养花笔记", False, [P_NET, P_CAMERA], [], 0, "benign_clean_util"),
        _item("com.eval.clean14", "极简二维码工具", False, [P_CAMERA], [], 0, "benign_clean_util"),
        _item("com.eval.clean15", "中国国家地理", False, [P_NET, P_NET_STATE], [], 0, "benign_clean_util"),
        _item("com.eval.clean16", "极简Markdown笔记", False, [P_READ_EXT], [], 0, "benign_clean_util"),
        _item("com.eval.clean17", "每日英语听力", False, [P_NET, P_AUDIO], [], 0, "benign_clean_util"),
        _item("com.eval.clean18", "静心冥想呼吸", False, [P_WAKE], [], 0, "benign_clean_util"),
        _item("com.eval.clean19", "经典象棋残局", False, [], [], 0, "benign_clean_util"),
        _item("com.eval.clean20", "离线公交路线", False, [], [], 0, "benign_clean_util"),
    ]

    assert len(rows) == 100, f"Expected 100 hard eval rows, got {len(rows)}"
    seed_pkgs = {s["package_name"] for s in SEED_APP_SAMPLES}
    seed_names = {s["app_name"] for s in SEED_APP_SAMPLES}
    eval_pkgs = {r["package_name"] for r in rows}
    eval_names = {r["app_name"] for r in rows}
    assert len(eval_pkgs) == 100, "Duplicate package_name in CHINESE_HARD_EVAL_SAMPLES"
    assert seed_pkgs.isdisjoint(eval_pkgs), f"Package overlap: {seed_pkgs & eval_pkgs}"
    assert seed_names.isdisjoint(eval_names), f"Name overlap: {seed_names & eval_names}"
    return rows


CHINESE_HARD_EVAL_SAMPLES: list[dict[str, Any]] = _build_hard_eval()
