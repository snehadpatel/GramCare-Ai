"""Automated dataset audit script verifying schema, duplicates, collisions, and class balance."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from preprocessing import (
    DEFAULT_PREPARED_DIR,
    DEFAULT_RAW_DTA,
    DIAGNOSIS_MAP,
    _who_imci_fast_breathing,
    load_contracts,
)

AI_DIR = Path(__file__).resolve().parent
REPO_ROOT = AI_DIR.parent
REPORTS_DIR = AI_DIR / "reports"


def run_audit(
    raw_dta: Path = DEFAULT_RAW_DTA,
    prepared_dir: Path = DEFAULT_PREPARED_DIR,
    reports_dir: Path = REPORTS_DIR,
) -> dict[str, Any]:
    """Audit raw clinical dataset, scoped feature frequencies, duplicates, and label conflicts."""
    features_contract, conditions_contract = load_contracts()
    feature_ids = [f["feature_id"] for f in features_contract["features"]]
    source_cols = [f["source_column"] for f in features_contract["features"]]

    df_num = pd.read_stata(raw_dta, convert_categoricals=False).copy()
    df_cat = pd.read_stata(raw_dta, convert_categoricals=True)

    raw_rows = int(len(df_num))
    raw_cols = int(df_num.shape[1])
    raw_diag_counts = df_cat["finaldiagcat1"].astype(str).value_counts().to_dict()

    df_num["condition_id"] = df_cat["finaldiagcat1"].astype(str).map(DIAGNOSIS_MAP)
    scoped = df_num[df_num["condition_id"].notna()].copy()
    scoped_rows = int(len(scoped))

    # Derive WHO-IMCI & demographic features matching preprocessing.py
    scoped["high_fever_38_5"] = np.where(scoped["tempa"].isna(), np.nan, (scoped["tempa"] >= 38.5).astype(float))
    scoped["very_high_fever_39_5"] = np.where(scoped["tempa"].isna(), np.nan, (scoped["tempa"] >= 39.5).astype(float))
    scoped["fast_breathing_who_imci"] = scoped.apply(_who_imci_fast_breathing, axis=1)
    sex_series = df_cat.loc[scoped.index, "sex"].astype(str).str.upper()
    scoped["is_male"] = np.where(sex_series.isin(["M", "F"]), (sex_series == "M").astype(float), np.nan)
    scoped["age_infant_under_1yr"] = np.where(scoped["age"].isna(), np.nan, (scoped["age"] < 12.0).astype(float))
    scoped["age_child_1_to_3yr"] = np.where(
        scoped["age"].isna(), np.nan, ((scoped["age"] >= 12.0) & (scoped["age"] < 36.0)).astype(float)
    )
    scoped["age_child_3_to_5yr"] = np.where(
        scoped["age"].isna(), np.nan, ((scoped["age"] >= 36.0) & (scoped["age"] < 60.0)).astype(float)
    )
    scoped["age_5plus_yr"] = np.where(
        scoped["age"].isna(), np.nan, (scoped["age"] >= 60.0).astype(float)
    )
    scoped["fever_gt_5_days"] = np.where(
        scoped["feverd"].isna(), np.nan, (scoped["feverd"] > 5.0).astype(float)
    )
    scoped["vomiting_gt_1_day"] = np.where(
        scoped["vomitingd"].isna(),
        np.where(scoped["vomiting"] == 0, 0.0, np.nan),
        (scoped["vomitingd"] > 1.0).astype(float),
    )
    rdt_s = df_cat.loc[scoped.index, "rdtmalaria"].astype(str).str.upper()
    ul_s = df_cat.loc[scoped.index, "urineleuco"].astype(str).str.upper()
    un_s = df_cat.loc[scoped.index, "urinenitri"].astype(str).str.upper()
    scoped["malaria_rdt_positive"] = np.where(
        rdt_s == "P", 1.0, np.where(rdt_s == "N", 0.0, np.nan)
    )
    scoped["urine_dipstick_leukocytes"] = np.where(
        ul_s == "P", 1.0, np.where(ul_s == "N", 0.0, np.nan)
    )
    scoped["urine_dipstick_nitrites"] = np.where(
        un_s == "P", 1.0, np.where(un_s == "N", 0.0, np.nan)
    )

    feature_stats = []
    for fid, scol in zip(feature_ids, source_cols):
        series = scoped[scol]
        na_cnt = int(series.isna().sum())
        pos_cnt = int((series == 1.0).sum())
        feature_stats.append(
            {
                "feature_id": fid,
                "source_column": scol,
                "missing_count": na_cnt,
                "present_count": pos_cnt,
                "present_pct": round(100.0 * pos_cnt / max(scoped_rows, 1), 2),
            }
        )

    rename_map = dict(zip(source_cols, feature_ids))
    scoped_clean = scoped[["condition_id", *source_cols]].fillna(0.5).rename(columns=rename_map)
    exact_dups_scoped = int(scoped_clean.duplicated().sum())
    deduped = scoped_clean.drop_duplicates().reset_index(drop=True)
    feat_collisions = int((deduped.groupby(feature_ids)["condition_id"].nunique() > 1).sum())

    # Near-duplicate check: pairs differing by <= 1 feature inside same class
    X_bin = deduped[feature_ids].to_numpy(dtype=float)
    same_class_hamming_1 = 0
    for cid, grp in deduped.groupby("condition_id"):
        arr = grp[feature_ids].to_numpy(dtype=float)
        if len(arr) > 1:
            dists = np.abs(arr[:, None, :] - arr[None, :, :]).sum(axis=2)
            tri = np.triu(dists, k=1)
            same_class_hamming_1 += int(((tri > 0) & (tri <= 1.0)).sum())

    prep_summary = json.loads((prepared_dir / "prep_summary.json").read_text(encoding="utf-8"))

    audit = {
        "dataset": "data/who_clinical/feverstudyanalnew.dta",
        "doi": "10.5281/zenodo.166713",
        "raw_rows": raw_rows,
        "raw_columns": raw_cols,
        "distinct_raw_finaldiagcat1": len(raw_diag_counts),
        "raw_finaldiagcat1_counts": raw_diag_counts,
        "scoped_rows_before_dedup": scoped_rows,
        "exact_duplicates_on_selected_features": exact_dups_scoped,
        "scoped_rows_after_dedup": int(len(deduped)),
        "cross_class_exact_feature_collisions": feat_collisions,
        "within_class_1bit_near_duplicate_pairs": same_class_hamming_1,
        "age_months_min": round(float(scoped["age"].min()), 2),
        "age_months_max": round(float(scoped["age"].max()), 2),
        "splits": prep_summary["splits"],
        "feature_frequencies": feature_stats,
    }

    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / "dataset_audit.json").write_text(json.dumps(audit, indent=2) + "\n", encoding="utf-8")

    md = [
        "# GramCare AI — Dataset Audit Report",
        "",
        f"- **Dataset:** `{audit['dataset']}` (DOI: `{audit['doi']}`, License: `CC BY 4.0`)",
        f"- **Raw Dimensions:** `{raw_rows}` patient rows × `{raw_cols}` clinical/lab columns (`{len(raw_diag_counts)}` distinct `finaldiagcat1` labels)",
        f"- **Scoped Subset (5 Target Conditions):** `{scoped_rows}` rows before dedup → `{audit['scoped_rows_after_dedup']}` unique rows (`{exact_dups_scoped}` exact duplicates removed before splitting)",
        f"- **Cross-Class Label Collisions:** `{feat_collisions}` identical {len(feature_ids)}-feature vectors appear under multiple conditions (grouped strictly by `feat_key` before splitting so zero collisions leak across train/val/test)",
        f"- **Within-Class 1-Feature Near-Duplicate Pairs:** `{same_class_hamming_1}` pairs",
        f"- **Age Range:** `{audit['age_months_min']}` to `{audit['age_months_max']}` months (pediatric outpatient cohort)",
        "",
        "## Scoped Class Distribution (After Deduplication)",
        "",
        "| Condition ID | Total | Train | Val | Held-Out Test |",
        "|---|---:|---:|---:|---:|",
    ]
    tr_c = prep_summary["splits"]["train_class_counts"]
    va_c = prep_summary["splits"]["val_class_counts"]
    te_c = prep_summary["splits"]["test_class_counts"]
    for c in conditions_contract["conditions"]:
        cid = c["condition_id"]
        tot = tr_c.get(cid, 0) + va_c.get(cid, 0) + te_c.get(cid, 0)
        md.append(f"| `{cid}` | {tot} | {tr_c.get(cid, 0)} | {va_c.get(cid, 0)} | {te_c.get(cid, 0)} |")

    md.extend(
        [
            "",
            "## Feature Missingness & Prevalence (Scoped Subset)",
            "",
            "| Feature ID | Missing | Present Count | Present (%) |",
            "|---|---:|---:|---:|",
        ]
    )
    for fs in feature_stats:
        md.append(
            f"| `{fs['feature_id']}` | {fs['missing_count']} | {fs['present_count']} | {fs['present_pct']:.2f}% |"
        )

    (reports_dir / "dataset_audit.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return audit


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit GramCare primary clinical dataset.")
    parser.add_argument("--raw-dta", type=Path, default=DEFAULT_RAW_DTA)
    parser.add_argument("--prepared-dir", type=Path, default=DEFAULT_PREPARED_DIR)
    parser.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)
    args = parser.parse_args()
    audit = run_audit(raw_dta=args.raw_dta, prepared_dir=args.prepared_dir, reports_dir=args.reports_dir)
    print(json.dumps({k: v for k, v in audit.items() if k != "feature_frequencies"}, indent=2))


if __name__ == "__main__":
    main()
