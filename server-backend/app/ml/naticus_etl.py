"""
UCI NATICUSdroid (ID: 722) Real Android Permissions ETL Pipeline.
Empirical findings enforced directly in ETL:
  1. Drops Google Play / GMS & overseas OEM launcher bias columns (`com.google.*`, `com.android.vending.*`,
     `com.sec.*`, `com.sony*`, `com.htc.*`, `me.everything.*`) so models never misclassify Chinese domestic
     apps due to missing Google Play services.
  2. Normalizes known source typo `android.permission.android.permission.READ_PHONE_STATE`.
  3. Strictly deduplicates by AOSP permission vector BEFORE train/test split to eliminate the 74.5% duplicate
     data-leakage rate in raw CSV.
  4. Separates pure vectors (label purity >= 0.85) from genuine same-permission label conflicts (preserved for
     gray-zone LLM necessity proof).
"""
from __future__ import annotations

import collections
import csv
import hashlib
import os
import urllib.request
from dataclasses import dataclass
from typing import Any

NATICUS_UCI_URL = "https://archive.ics.uci.edu/static/public/722/data.csv"

# Keep ONLY universal AOSP standard permissions + INSTALL_SHORTCUT (zero GMS / overseas OEM bias).
# Exclude temporally confounded post-2017/storage columns in 2010-2019 NATICUSdroid:
#   - READ_EXTERNAL_STORAGE (mal 17.6% vs ben 49.2% — Android 4.1 temporal artifact)
#   - REQUEST_INSTALL_PACKAGES (mal 0.0% vs ben 5.4% — Android 8.0 Oreo temporal artifact!)
ALLOWED_NON_AOSP_COLS = {
    "com.android.launcher.permission.INSTALL_SHORTCUT",
}
TEMPORAL_CONFOUNDED_COLS = {
    "android.permission.READ_EXTERNAL_STORAGE",
    "android.permission.WRITE_EXTERNAL_STORAGE",
    "android.permission.REQUEST_INSTALL_PACKAGES",
}


def is_universal_android_perm(col: str) -> bool:
    if col in TEMPORAL_CONFOUNDED_COLS:
        return False
    if col in ALLOWED_NON_AOSP_COLS:
        return True
    if col == "android.permission.android.permission.READ_PHONE_STATE":
        return True
    return col.startswith("android.permission.")


def normalize_naticus_col(col: str) -> str:
    if col == "android.permission.android.permission.READ_PHONE_STATE":
        return "android.permission.READ_PHONE_STATE"
    return col


@dataclass
class NaticusSample:
    package_name: str
    app_name: str
    permissions: list[str]
    behaviors: list[str]
    is_sideloaded: bool
    label: int
    raw_support: int
    purity: float
    has_semantic_context: bool = False


@dataclass
class NaticusEtlResult:
    csv_path: str
    raw_rows: int
    raw_malware: int
    raw_benign: int
    kept_permission_cols: list[str]
    dropped_bias_cols: list[str]
    unique_aosp_vectors: int
    conflict_vector_count: int
    clean_samples: list[NaticusSample]
    ambiguous_samples: list[NaticusSample]


def ensure_naticusdroid_csv(cache_path: str, timeout: int = 45) -> str:
    if os.path.exists(cache_path) and os.path.getsize(cache_path) > 1_000_000:
        return cache_path
    os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
    req = urllib.request.Request(NATICUS_UCI_URL, headers={"User-Agent": "SilverGuard-ML-ETL/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
    with open(cache_path, "wb") as f:
        f.write(raw)
    return cache_path


def load_and_clean_naticusdroid(
    csv_path: str,
    purity_threshold: float = 0.85,
) -> NaticusEtlResult:
    ensure_naticusdroid_csv(csv_path)

    with open(csv_path, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)

    feature_cols = header[:-1]
    kept_indices: list[tuple[int, str]] = []
    dropped_cols: list[str] = []
    for idx, col in enumerate(feature_cols):
        if is_universal_android_perm(col):
            kept_indices.append((idx, normalize_naticus_col(col)))
        else:
            dropped_cols.append(col)

    kept_unique_names = sorted({norm for _, norm in kept_indices})

    raw_mal = 0
    raw_ben = 0
    grouped: dict[tuple[str, ...], list[int]] = collections.defaultdict(lambda: [0, 0])  # [ben_cnt, mal_cnt]

    for row in rows:
        if len(row) != len(header):
            continue
        lbl = 1 if row[-1].strip() == "1" else 0
        if lbl == 1:
            raw_mal += 1
        else:
            raw_ben += 1
        active_perms = sorted({norm for idx, norm in kept_indices if row[idx].strip() == "1"})
        key = tuple(active_perms)
        grouped[key][lbl] += 1

    clean_samples: list[NaticusSample] = []
    ambiguous_samples: list[NaticusSample] = []

    for perm_tuple, (ben_cnt, mal_cnt) in sorted(grouped.items()):
        total = ben_cnt + mal_cnt
        mal_ratio = mal_cnt / total
        purity = max(mal_ratio, 1.0 - mal_ratio)
        majority_label = 1 if mal_cnt >= ben_cnt else 0
        sig = hashlib.sha256("|".join(perm_tuple).encode("utf-8")).hexdigest()
        sample = NaticusSample(
            package_name=f"naticus.sample.{sig[:12]}",
            app_name=f"NATICUS-{sig[:8]}",
            permissions=list(perm_tuple),
            behaviors=[],
            is_sideloaded=False,
            label=majority_label,
            raw_support=total,
            purity=round(purity, 4),
            has_semantic_context=False,
        )
        if purity >= purity_threshold:
            clean_samples.append(sample)
        else:
            ambiguous_samples.append(sample)

    return NaticusEtlResult(
        csv_path=csv_path,
        raw_rows=len(rows),
        raw_malware=raw_mal,
        raw_benign=raw_ben,
        kept_permission_cols=kept_unique_names,
        dropped_bias_cols=dropped_cols,
        unique_aosp_vectors=len(grouped),
        conflict_vector_count=len(ambiguous_samples),
        clean_samples=clean_samples,
        ambiguous_samples=ambiguous_samples,
    )


def select_balanced_subset(
    samples: list[NaticusSample],
    max_total: int | None = None,
    seed: int = 42,
) -> list[NaticusSample]:
    """Deterministic stratified selection (or all clean samples if max_total is None)."""
    import random

    if max_total is None or max_total <= 0 or len(samples) <= max_total:
        return list(samples)

    rng = random.Random(seed)
    pos = [s for s in samples if s.label == 1]
    neg = [s for s in samples if s.label == 0]
    # Prefer higher raw_support first with deterministic tie-breaking shuffle
    rng.shuffle(pos)
    rng.shuffle(neg)
    pos.sort(key=lambda s: s.raw_support, reverse=True)
    neg.sort(key=lambda s: s.raw_support, reverse=True)

    half = max_total // 2
    take_pos = pos[:half]
    take_neg = neg[: max_total - len(take_pos)]
    selected = take_pos + take_neg
    rng.shuffle(selected)
    return selected


def summarize_etl(res: NaticusEtlResult) -> dict[str, Any]:
    clean_pos = sum(1 for s in res.clean_samples if s.label == 1)
    clean_neg = sum(1 for s in res.clean_samples if s.label == 0)
    return {
        "raw_rows": res.raw_rows,
        "raw_malware": res.raw_malware,
        "raw_benign": res.raw_benign,
        "kept_aosp_cols": len(res.kept_permission_cols),
        "dropped_bias_cols": len(res.dropped_bias_cols),
        "unique_aosp_vectors": res.unique_aosp_vectors,
        "dedup_removed_percent": round((1.0 - res.unique_aosp_vectors / max(1, res.raw_rows)) * 100.0, 2),
        "conflict_vectors": res.conflict_vector_count,
        "clean_total": len(res.clean_samples),
        "clean_malware": clean_pos,
        "clean_benign": clean_neg,
    }
