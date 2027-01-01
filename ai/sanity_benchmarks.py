"""Sanity-check benchmarks on Paper 2 (UCI CKD) and Paper 3 (Italian DPC COVID-19 time-series)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import m2cgen as m2c
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, f1_score
from sklearn.model_selection import StratifiedShuffleSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier

AI_DIR = Path(__file__).resolve().parent
REPO_ROOT = AI_DIR.parent
sys.path.insert(0, str(AI_DIR / "community_analysis"))

from reference_implementation import analyze_community_patterns  # noqa: E402

UCI_ARFF = REPO_ROOT / "data" / "uci_ckd" / "Chronic_Kidney_Disease" / "chronic_kidney_disease.arff"
ITA_CSV = REPO_ROOT / "data" / "italian_covid_ts" / "dpc-covid19-ita-regioni.csv"
THAI_ILI_CSV = REPO_ROOT / "data" / "who_clinical" / "thai_influenza_plos.csv"
REPORT_PATH = AI_DIR / "reports" / "external_benchmarks.md"


def _load_uci_ckd(path: Path = UCI_ARFF) -> pd.DataFrame:
    """Parse UCI Chronic Kidney Disease ARFF safely (handles trailing commas/whitespace)."""
    attr_names: list[str] = []
    rows: list[list[str | None]] = []
    in_data = False
    for raw_line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("%"):
            continue
        lower = line.lower()
        if lower.startswith("@attribute"):
            parts = line.split()
            attr_names.append(parts[1].strip("'\""))
        elif lower.startswith("@data"):
            in_data = True
        elif in_data:
            vals = [v.strip().strip("\t") for v in line.split(",")]
            if len(vals) > len(attr_names):
                vals = vals[: len(attr_names)]
            if len(vals) == len(attr_names):
                rows.append([None if (v == "?" or v == "") else v for v in vals])

    df = pd.DataFrame(rows, columns=attr_names)
    numeric_cols = ["age", "bp", "sg", "al", "su", "bgr", "bu", "sc", "sod", "pot", "hemo", "pcv", "wbcc", "rbcc"]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["class"] = df["class"].astype(str).str.strip().str.lower()
    df = df[df["class"].isin(["ckd", "notckd"])].reset_index(drop=True)
    return df


def run_uci_ckd_benchmark(seed: int = 42) -> dict[str, Any]:
    """Sanity-check tree classifiers on UCI CKD (Paper 2, 400 instances)."""
    df = _load_uci_ckd()
    X = df.drop(columns=["class"])
    y = (df["class"] == "ckd").astype(int).to_numpy()

    num_cols = [c for c in X.columns if pd.api.types.is_numeric_dtype(X[c])]
    cat_cols = [c for c in X.columns if c not in num_cols]

    splitter = StratifiedShuffleSplit(n_splits=1, test_size=0.20, random_state=seed)
    tr_idx, te_idx = next(splitter.split(X, y))
    X_tr, X_te = X.iloc[tr_idx], X.iloc[te_idx]
    y_tr, y_te = y[tr_idx], y[te_idx]

    pre = ColumnTransformer(
        transformers=[
            ("num", SimpleImputer(strategy="median"), num_cols),
            (
                "cat",
                Pipeline(
                    [
                        ("imp", SimpleImputer(strategy="most_frequent")),
                        ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
                    ]
                ),
                cat_cols,
            ),
        ]
    )
    X_tr_enc = pre.fit_transform(X_tr)
    X_te_enc = pre.transform(X_te)

    results = []
    for name, clf in [
        ("DecisionTree_d6", DecisionTreeClassifier(max_depth=6, random_state=seed)),
        ("RandomForest_15_d8", RandomForestClassifier(n_estimators=15, max_depth=8, random_state=seed)),
    ]:
        clf.fit(X_tr_enc, y_tr)
        pred = clf.predict(X_te_enc)
        dart_kb = round(len(m2c.export_to_dart(clf).encode("utf-8")) / 1024.0, 2)
        results.append(
            {
                "model": name,
                "accuracy": round(float(accuracy_score(y_te, pred)), 4),
                "macro_f1": round(float(f1_score(y_te, pred, average="macro")), 4),
                "dart_kb": dart_kb,
            }
        )

    return {
        "rows_total": int(len(df)),
        "ckd_positive": int(y.sum()),
        "test_rows": int(len(y_te)),
        "models": results,
    }


def run_italian_dpc_benchmark() -> dict[str, Any]:
    """Sanity-check community anomaly detector on real Italian DPC early-wave data (Feb-Mar 2020)."""
    df = pd.read_csv(ITA_CSV)
    df["date"] = df["data"].astype(str).str.slice(0, 10)
    # 4-week onset window: 2020-02-24 .. 2020-03-22 (3 baseline weeks + active spike week 2020-03-16..2020-03-22)
    sub = df[(df["date"] >= "2020-02-24") & (df["date"] <= "2020-03-22")].copy()

    # Cap synthetic case objects per region-day cleanly via proportional 1:250 scaling so unit-case
    # representation exercises the exact Deliverable B visit-level logic deterministically.
    visits: list[dict[str, Any]] = []
    villages: dict[str, dict[str, Any]] = {}
    vid_counter = 1
    for _, row in sub.iterrows():
        region = str(row["denominazione_regione"])
        villages[region] = {
            "name": region,
            "lat": float(row["lat"]),
            "lng": float(row["long"]),
        }
        scaled_cases = max(0, int(round(max(0, float(row["nuovi_positivi"])) / 250.0)))
        for k in range(scaled_cases):
            visits.append(
                {
                    "visit_id": f"ita-{vid_counter}",
                    "patient_id": f"ita-p-{vid_counter}",
                    "visit_date": row["date"],
                    "village_id": region,
                    "lat": float(row["lat"]),
                    "lng": float(row["long"]),
                    "condition_id": "pneumonia_lrti",
                    "syndrome_group": "respiratory_infection",
                    "dedup_status": "unique",
                }
            )
            vid_counter += 1

    res = analyze_community_patterns(
        visits=visits,
        window_end="2020-03-22",
        villages_meta=villages,
        config={"max_cluster_distance_km": 150.0},
    )
    flagged = [a["village_id"] for a in res["alerts"]]
    quiet_regions = [
        r for r, summary in res["village_summary"].items()
        if summary["active_window_cases"] <= 1 and r not in flagged
    ]
    return {
        "window_range": "2020-02-24 to 2020-03-22 (1:250 case scaling)",
        "total_scaled_cases": len(visits),
        "regions_tracked": len(villages),
        "weekly_trend": [w["total_cases"] for w in res["weekly_trend"]],
        "flagged_regions": flagged,
        "quiet_unflagged_sample": quiet_regions[:6],
    }


def run_thai_ili_benchmark(seed: int = 42) -> dict[str, Any]:
    """Benchmark symptom-only PCR-confirmed Influenza prediction on Thai Outpatient ILI cohort."""
    df = pd.read_csv(THAI_ILI_CSV)
    sym_cols = [
        "Sec3_Fever",
        "Sec3_Cough",
        "Sec3_Sore",
        "Sec3_Breathing",
        "Sec3_Headache",
        "Sec3_Malaise",
        "Sec3_Runny",
        "Sec3_Generalized",
        "Sec3_Chill",
        "Sec3_Diarrhea",
        "Sec3_Injected_pharynx",
    ]
    work = pd.DataFrame()
    for c in sym_cols:
        s = df[c].astype(str).str.strip()
        work[c] = np.where(s == "Yes", 1.0, np.where(s == "No", 0.0, 0.5))
    work["is_male"] = np.where(df["Gender"].astype(str).str.strip() == "Male", 1.0, 0.0)
    age_num = pd.to_numeric(df["Age"], errors="coerce")
    work["age_child_under_15"] = np.where(age_num.isna(), 0.5, (age_num < 15).astype(float))
    work["target"] = pd.to_numeric(df["Flu_final_posneg"], errors="coerce").astype(int)

    feat_cols = [c for c in work.columns if c != "target"]
    dedup = work.drop_duplicates().reset_index(drop=True)
    X = dedup[feat_cols].to_numpy(dtype=float)
    y = dedup["target"].to_numpy(dtype=int)

    splitter = StratifiedShuffleSplit(n_splits=1, test_size=0.20, random_state=seed)
    tr_idx, te_idx = next(splitter.split(X, y))
    X_tr, X_te = X[tr_idx], X[te_idx]
    y_tr, y_te = y[tr_idx], y[te_idx]

    models_out = []
    for name, clf in [
        ("DecisionTree_d6_balanced", DecisionTreeClassifier(max_depth=6, min_samples_leaf=5, class_weight="balanced", random_state=seed)),
        ("RandomForest_20_d8_balanced", RandomForestClassifier(n_estimators=20, max_depth=8, min_samples_leaf=3, class_weight="balanced", random_state=seed)),
    ]:
        clf.fit(X_tr, y_tr)
        pred = clf.predict(X_te)
        dart_kb = round(len(m2c.export_to_dart(clf).encode("utf-8")) / 1024.0, 2)
        models_out.append(
            {
                "model": name,
                "accuracy": round(float(accuracy_score(y_te, pred)), 4),
                "macro_f1": round(float(f1_score(y_te, pred, average="macro")), 4),
                "dart_kb": dart_kb,
            }
        )

    return {
        "raw_rows": int(len(df)),
        "dedup_rows": int(len(dedup)),
        "flu_positive_dedup": int(y.sum()),
        "test_rows": int(len(y_te)),
        "models": models_out,
    }


def main() -> None:
    uci_res = run_uci_ckd_benchmark()
    ita_res = run_italian_dpc_benchmark()
    thai_res = run_thai_ili_benchmark()

    lines = [
        "# GramCare AI — External Dataset Sanity Benchmarks (Paper 2, Paper 3 & Thai ILI)",
        "",
        "These benchmarks cross-check GramCare's modeling and community-detection pipelines on verified literature datasets.",
        "",
        "## 1. Deliverable A Methodology Check — UCI Chronic Kidney Disease (Paper 2)",
        "",
        f"- **Dataset:** `data/uci_ckd/Chronic_Kidney_Disease/chronic_kidney_disease.arff` (`{uci_res['rows_total']}` clinical rows, `{uci_res['ckd_positive']}` CKD positive, `{uci_res['test_rows']}` held-out test rows).",
        "",
        "| Model | Held-Out Accuracy | Held-Out Macro-F1 | Dart Size (KB) |",
        "|---|---:|---:|---:|",
    ]
    for m in uci_res["models"]:
        lines.append(f"| `{m['model']}` | {m['accuracy']:.4f} | {m['macro_f1']:.4f} | {m['dart_kb']:.2f} |")

    lines.extend(
        [
            "",
            "## 2. General Outpatient Influenza/ILI Clinical Check — Thai PLOS Cohort (All Ages)",
            "",
            f"- **Dataset:** `data/who_clinical/thai_influenza_plos.csv` (`{thai_res['raw_rows']}` raw encounters → `{thai_res['dedup_rows']}` deduplicated symptom+demographic profiles, `{thai_res['flu_positive_dedup']}` PCR-confirmed Flu positive, `{thai_res['test_rows']}` held-out test rows).",
            "",
            "| Model | Held-Out Accuracy | Held-Out Macro-F1 | Dart Size (KB) |",
            "|---|---:|---:|---:|",
        ]
    )
    for m in thai_res["models"]:
        lines.append(f"| `{m['model']}` | {m['accuracy']:.4f} | {m['macro_f1']:.4f} | {m['dart_kb']:.2f} |")

    lines.extend(
        [
            "",
            "## 3. Deliverable B Anomaly Check — Italian Civil Protection COVID-19 Time-Series (Paper 3)",
            "",
            f"- **Dataset:** `data/italian_covid_ts/dpc-covid19-ita-regioni.csv` (`{ita_res['window_range']}`, `{ita_res['regions_tracked']}` regions, `{ita_res['total_scaled_cases']}` scaled case units).",
            f"- **4-Week Trend (`2020-02-24` → `2020-03-22`):** `{ita_res['weekly_trend']}`",
            f"- **Flagged Hotspot Regions:** `{ita_res['flagged_regions']}`",
            f"- **Low-Activity Unflagged Regions (sample):** `{ita_res['quiet_unflagged_sample']}`",
        ]
    )

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"uci_ckd": uci_res, "thai_ili": thai_res, "italian_dpc": ita_res}, indent=2))


if __name__ == "__main__":
    main()
