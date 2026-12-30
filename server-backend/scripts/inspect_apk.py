"""
Real Android APK Static Manifest Extractor & 5-Algorithm Live Risk Evaluator (using Android SDK aapt2).
Safely inspects any `.apk` WITHOUT installing it on a phone/emulator:
  1. Uses `aapt2 dump badging` & `aapt2 dump permissions` & `aapt2 dump xmltree AndroidManifest.xml`
     to extract real `package_name`, Chinese `app_name`, `version_name`, ALL requested permissions,
     and exported `BOOT_COMPLETED` / `BIND_ACCESSIBILITY_SERVICE` receivers/services.
  2. Runs ALL 5 v2 models (`rule_tree`, `logistic_regression`, `random_forest`, `gbdt`, `mlp`)
     loaded from PostgreSQL `ml_model_versions`, shows Three-Zone routing (SAFE / GRAY-LLM / CRITICAL),
     and highlights modern Android 11+ permissions not yet covered in FeatureVector v2.

Usage:
  uv run python scripts/inspect_apk.py path/to/app.apk
  uv run python scripts/inspect_apk.py path/to/apk_folder/ --sideloaded
  uv run python scripts/inspect_apk.py path/to/app.apk --save-label 1
"""
from __future__ import annotations

import argparse
import asyncio
import glob
import json
import os
import re
import shutil
import subprocess
import sys
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.db import dispose_engine, get_session_factory
from app.ml.features import FEATURE_LABELS_ZH, extract_feature_dict, extract_high_risk_labels
from app.ml.registry import model_registry
from app.services.policy_store import get_policy, load_policy_from_db

MODERN_WATCH_PERMS = (
    "android.permission.QUERY_ALL_PACKAGES",
    "android.permission.PACKAGE_USAGE_STATS",
    "android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS",
    "android.permission.MANAGE_EXTERNAL_STORAGE",
    "android.permission.SCHEDULE_EXACT_ALARM",
    "android.permission.POST_NOTIFICATIONS",
    "android.permission.USE_FULL_SCREEN_INTENT",
    "android.permission.SYSTEM_OVERLAY_WINDOW",
    "android.permission.FOREGROUND_SERVICE",
    "android.permission.READ_MEDIA_IMAGES",
    "android.permission.READ_MEDIA_VIDEO",
)


def find_aapt2() -> str:
    in_path = shutil.which("aapt2")
    if in_path:
        return in_path
    candidates: list[str] = []
    for root in (
        os.environ.get("ANDROID_HOME", ""),
        os.environ.get("ANDROID_SDK_ROOT", ""),
        r"D:\Android SDK",
        r"C:\Android\Sdk",
        os.path.expanduser(r"~\AppData\Local\Android\Sdk"),
    ):
        if not root or not os.path.isdir(root):
            continue
        candidates.extend(glob.glob(os.path.join(root, "build-tools", "*", "aapt2.exe")))
        candidates.extend(glob.glob(os.path.join(root, "build-tools", "*", "aapt2")))
    if not candidates:
        raise FileNotFoundError("未找到 aapt2 可执行文件，请确认已安装 Android SDK build-tools")
    candidates.sort(reverse=True)
    return candidates[0]


def _run_aapt2(aapt2: str, args: list[str]) -> str:
    proc = subprocess.run(
        [aapt2, *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    return proc.stdout + "\n" + proc.stderr


def parse_apk_with_aapt2(apk_path: str, aapt2: str) -> dict[str, Any]:
    badging = _run_aapt2(aapt2, ["dump", "badging", apk_path])
    perms_out = _run_aapt2(aapt2, ["dump", "permissions", apk_path])
    manifest_xml = _run_aapt2(aapt2, ["dump", "xmltree", apk_path, "--file", "AndroidManifest.xml"])

    pkg_m = re.search(r"package:\s+name='([^']+)'", badging)
    ver_m = re.search(r"versionName='([^']*)'", badging)
    sdk_m = re.search(r"targetSdkVersion:'([^']*)'", badging)

    # Prefer Simplified Chinese label if present, fallback to default application-label
    zh_label_m = re.search(r"application-label-zh-CN:'([^']+)'", badging) or re.search(
        r"application-label-zh:'([^']+)'", badging
    )
    def_label_m = re.search(r"application-label:'([^']+)'", badging)

    package_name = pkg_m.group(1) if pkg_m else os.path.basename(apk_path)
    app_name = (zh_label_m.group(1) if zh_label_m else (def_label_m.group(1) if def_label_m else package_name)).strip()
    version_name = ver_m.group(1) if ver_m else ""
    target_sdk = sdk_m.group(1) if sdk_m else ""

    perms = sorted(set(re.findall(r"uses-permission:\s+name='([^']+)'", perms_out)))
    if not perms:
        perms = sorted(set(re.findall(r"uses-permission:\s+name='([^']+)'", badging)))

    # Detect runtime/component signals directly from binary AndroidManifest.xml
    behaviors: list[str] = []
    if "android.intent.action.BOOT_COMPLETED" in manifest_xml or "android.permission.RECEIVE_BOOT_COMPLETED" in perms:
        behaviors.append("开机自启广播")
    if "android.accessibilityservice.AccessibilityService" in manifest_xml:
        if "android.permission.BIND_ACCESSIBILITY_SERVICE" not in perms:
            perms.append("android.permission.BIND_ACCESSIBILITY_SERVICE")
        behaviors.append("声明无障碍服务组件")
    if "android.intent.action.USER_PRESENT" in manifest_xml:
        behaviors.append("监听解锁屏幕唤醒")
    if "android.intent.action.PACKAGE_ADDED" in manifest_xml:
        behaviors.append("监听应用安装广播")

    modern_hits = [p.split(".")[-1] for p in MODERN_WATCH_PERMS if p in perms]

    return {
        "file": os.path.basename(apk_path),
        "size_mb": round(os.path.getsize(apk_path) / (1024 * 1024), 2),
        "package_name": package_name,
        "app_name": app_name,
        "version_name": version_name,
        "target_sdk": target_sdk,
        "permissions": sorted(set(perms)),
        "behaviors": behaviors,
        "modern_watch_perms": modern_hits,
    }


def _zone_tag(score: int, t_low: int, t_high: int) -> str:
    if score < t_low:
        return f"安全直出 (<{t_low}, 0-Token)"
    if score >= t_high:
        return f"极危直出 (>={t_high})"
    return f"灰区交LLM复核 ([{t_low},{t_high}))"


async def evaluate_apks(
    apk_paths: list[str],
    is_sideloaded: bool,
    save_label: int | None,
    as_json: bool,
) -> None:
    aapt2 = find_aapt2()
    factory = get_session_factory()

    results: list[dict[str, Any]] = []
    async with factory() as db:
        await load_policy_from_db(db)
        await model_registry.load_active_from_db(db)
        policy = get_policy()
        t_low = int(policy.get("ml_threshold_low", 35))
        t_high = int(policy.get("ml_threshold_high", 85))

        for path in apk_paths:
            info = parse_apk_with_aapt2(path, aapt2)
            preview = await model_registry.predict_preview_all_models(
                db=db,
                app_name=info["app_name"],
                package_name=info["package_name"],
                permissions=info["permissions"],
                behaviors=info["behaviors"],
                is_sideloaded=is_sideloaded,
            )
            high_labels = extract_high_risk_labels(info["permissions"], info["behaviors"])
            feat_vec = extract_feature_dict(
                info["app_name"],
                info["package_name"],
                info["permissions"],
                info["behaviors"],
                is_sideloaded,
            )
            active_cmp = next(
                (c for c in preview["comparisons"] if c["is_active"]),
                preview["comparisons"][0],
            )
            entry = {
                **info,
                "is_sideloaded": is_sideloaded,
                "total_permissions": len(info["permissions"]),
                "high_risk_labels": high_labels,
                "active_algorithm": active_cmp["algorithm"],
                "active_score": active_cmp["score"],
                "routing_zone": _zone_tag(active_cmp["score"], t_low, t_high),
                "comparisons": preview["comparisons"],
                "active_features": {
                    FEATURE_LABELS_ZH.get(k, k): v
                    for k, v in feat_vec.items()
                    if v > 0 and k not in ("has_semantic_context", "app_name_len", "total_perm_count")
                },
            }
            results.append(entry)

            if save_label is not None:
                await model_registry.upsert_feature_sample(
                    db=db,
                    package_name=info["package_name"],
                    app_name=info["app_name"],
                    permissions=info["permissions"],
                    behaviors=info["behaviors"],
                    is_sideloaded=is_sideloaded,
                    label=save_label,
                    label_source="ADMIN_CONFIRMED",
                    sample_weight=3.00,
                    is_verified=True,
                )
        if save_label is not None:
            await db.commit()

    await dispose_engine()

    if as_json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return

    for r in results:
        print("=" * 86)
        print(
            f"APK: {r['file']} ({r['size_mb']} MB) | 应用名: {r['app_name']} | 包名: {r['package_name']} "
            f"| v{r['version_name']} (targetSdk={r['target_sdk']}) | 侧载={r['is_sideloaded']}"
        )
        print(f"  总声明权限: {r['total_permissions']} 项 | 命中高危标签({len(r['high_risk_labels'])}): {', '.join(r['high_risk_labels']) or '无'}")
        if r["behaviors"]:
            print(f"  Manifest 敏感组件: {', '.join(r['behaviors'])}")
        if r["modern_watch_perms"]:
            print(f"  现代 Android 11+ 观察权限: {', '.join(r['modern_watch_perms'])}")
        print(f"  线上激活模型 [{r['active_algorithm']}]: {r['active_score']} 分 -> {r['routing_zone']}")
        print("  5 算法同屏打分对比:")
        for c in r["comparisons"]:
            mark = " *ACTIVE*" if c["is_active"] else ""
            print(f"    - {c['algorithm']:20s}: {c['score']:3d} 分 (p={c['probability']:.3f}){mark}")
        print("  主要触发 40 维特征:")
        for zh, val in list(r["active_features"].items())[:10]:
            print(f"    · {zh}: {val:g}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Static aapt2 real-APK evaluator against SilverGuard v2 ML models")
    parser.add_argument("target", help="Path to a single .apk file or a directory of .apk files")
    parser.add_argument("--sideloaded", action="store_true", help="Simulate non-store sideloaded install channel")
    parser.add_argument("--save-label", type=int, choices=[0, 1], default=None, help="Optionally save to PG app_feature_samples")
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args()

    if os.path.isdir(args.target):
        apks = sorted(glob.glob(os.path.join(args.target, "*.apk")))
    elif os.path.isfile(args.target):
        apks = [args.target]
    else:
        raise SystemExit(f"Target not found: {args.target}")

    if not apks:
        raise SystemExit(f"No .apk files found under: {args.target}")

    asyncio.run(evaluate_apks(apks, args.sideloaded, args.save_label, args.json))


if __name__ == "__main__":
    main()
