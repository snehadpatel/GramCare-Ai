"""Reproducible candidate training, regularization comparison, and model selection for GramCare AI."""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Any

import joblib
import m2cgen as m2c
import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score, top_k_accuracy_score
from sklearn.model_selection import StratifiedKFold
from sklearn.naive_bayes import BernoulliNB
from sklearn.tree import DecisionTreeClassifier

from preprocessing import (
    CONTRACTS_DIR,
    DEFAULT_PREPARED_DIR,
    RANDOM_SEED,
    UNKNOWN_VALUE,
    build_unknown_augmented_dataset,
    load_contracts,
    make_unknown_test_set,
)

AI_DIR = Path(__file__).resolve().parent
MODELS_DIR = AI_DIR / "models"


def _candidate_specs(seed: int) -> list[dict[str, Any]]:
    """Return ordered list of regularized dual-mode candidate classifiers to benchmark."""
    return [
        {
            "name": "BernoulliNB_baseline",
            "family": "NaiveBayes",
            "train_on_augmented": False,
            "supports_m2cgen": False,
            "factory": lambda: BernoulliNB(alpha=1.0),
            "notes": "Simple probabilistic baseline; m2cgen does not support BernoulliNB export to Dart.",
        },
        {
            "name": "LogisticRegression_C05_balanced",
            "family": "Linear",
            "train_on_augmented": True,
            "supports_m2cgen": True,
            "factory": lambda: LogisticRegression(
                C=0.5, max_iter=600, class_weight="balanced", random_state=seed
            ),
            "notes": "L2-regularized linear baseline for 55-feature dual-mode classification.",
        },
        {
            "name": "DecisionTree_d6_leaf10_balanced",
            "family": "DecisionTree",
            "train_on_augmented": True,
            "supports_m2cgen": True,
            "factory": lambda: DecisionTreeClassifier(
                max_depth=6, min_samples_leaf=10, class_weight="balanced", random_state=seed
            ),
            "notes": "Regularized compact single-tree baseline.",
        },
        {
            "name": "ExtraTrees_60_d8_leaf10_balanced",
            "family": "ExtraTrees",
            "train_on_augmented": True,
            "supports_m2cgen": True,
            "factory": lambda: ExtraTreesClassifier(
                n_estimators=60, max_depth=8, min_samples_leaf=10, class_weight="balanced", random_state=seed
            ),
            "notes": "Regularized randomized trees ensemble across dual-mode features.",
        },
        {
            "name": "RandomForest_40_d7_leaf10_balanced",
            "family": "RandomForest",
            "train_on_augmented": True,
            "supports_m2cgen": True,
            "factory": lambda: RandomForestClassifier(
                n_estimators=40, max_depth=7, min_samples_leaf=10, class_weight="balanced", random_state=seed
            ),
            "notes": "Compact regularized 40-tree ensemble balancing CHW rapid-test and symptom-only accuracy.",
        },
        {
            "name": "RandomForest_60_d7_leaf10_balanced",
            "family": "RandomForest",
            "train_on_augmented": True,
            "supports_m2cgen": True,
            "factory": lambda: RandomForestClassifier(
                n_estimators=60, max_depth=7, min_samples_leaf=10, class_weight="balanced", random_state=seed
            ),
            "notes": "Regularized 60-tree depth-7 ensemble (leaf=10 across 6x dual-mode views keeps ~2 distinct patients per leaf).",
        },
        {
            "name": "RandomForest_60_d8_leaf10_balanced",
            "family": "RandomForest",
            "train_on_augmented": True,
            "supports_m2cgen": True,
            "factory": lambda: RandomForestClassifier(
                n_estimators=60, max_depth=8, min_samples_leaf=10, class_weight="balanced", random_state=seed
            ),
            "notes": "Regularized 60-tree depth-8 ensemble.",
        },
        {
            "name": "RandomForest_60_d7_leaf12_balanced",
            "family": "RandomForest",
            "train_on_augmented": True,
            "supports_m2cgen": True,
            "factory": lambda: RandomForestClassifier(
                n_estimators=60, max_depth=7, min_samples_leaf=12, class_weight="balanced", random_state=seed
            ),
            "notes": "Strongly regularized 60-tree ensemble (leaf=12).",
        },
        {
            "name": "RandomForest_80_d8_leaf12_balanced",
            "family": "RandomForest",
            "train_on_augmented": True,
            "supports_m2cgen": True,
            "factory": lambda: RandomForestClassifier(
                n_estimators=80, max_depth=8, min_samples_leaf=12, class_weight="balanced", random_state=seed
            ),
            "notes": "80-tree depth-8 leaf-12 ensemble with balanced class weights.",
        },
    ]


def train_and_select(
    prepared_dir: Path = DEFAULT_PREPARED_DIR,
    models_dir: Path = MODELS_DIR,
    seed: int = RANDOM_SEED,
) -> dict[str, Any]:
    """Train dual-mode candidates, measure 5-fold CV hybrid & symptom-only metrics + gap, and select winner."""
    features_contract, conditions_contract = load_contracts()
    feature_ids = [f["feature_id"] for f in features_contract["features"]]
    poc_ids = set(features_contract.get("optional_poc_feature_ids", []))
    poc_indices = tuple(i for i, fid in enumerate(feature_ids) if fid in poc_ids)
    class_indices = [c["class_index"] for c in conditions_contract["conditions"]]

    train_df = pd.read_csv(prepared_dir / "train_clean.csv")
    val_df = pd.read_csv(prepared_dir / "val_clean.csv")

    X_train_clean = train_df[feature_ids].to_numpy(dtype=float)
    y_train_clean = train_df["class_index"].to_numpy(dtype=int)

    X_val_clean = val_df[feature_ids].to_numpy(dtype=float)
    y_val_clean = val_df["class_index"].to_numpy(dtype=int)
    X_val_symp = X_val_clean.copy()
    if poc_indices:
        X_val_symp[:, list(poc_indices)] = UNKNOWN_VALUE
    X_val_unk35 = make_unknown_test_set(X_val_clean, mask_rate=0.35, seed=seed + 50)

    X_train_aug, y_train_aug = build_unknown_augmented_dataset(
        X_train_clean, y_train_clean, seed=seed, poc_indices=poc_indices
    )

    # 5-fold CV on combined train+val pool (never touching held-out test!) to measure true generalization gap
    pool_df = pd.concat([train_df, val_df], ignore_index=True)
    X_pool = pool_df[feature_ids].to_numpy(dtype=float)
    y_pool = pool_df["class_index"].to_numpy(dtype=int)
    skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)

    results: list[dict[str, Any]] = []
    fitted_models: dict[str, Any] = {}

    for spec in _candidate_specs(seed):
        clf = spec["factory"]()
        X_fit = X_train_aug if spec["train_on_augmented"] else X_train_clean
        y_fit = y_train_aug if spec["train_on_augmented"] else y_train_clean

        t0 = time.perf_counter()
        clf.fit(X_fit, y_fit)
        train_sec = time.perf_counter() - t0

        proba_train = clf.predict_proba(X_train_clean)
        pred_train = np.argmax(proba_train, axis=1)
        proba_val = clf.predict_proba(X_val_clean)
        pred_val = np.argmax(proba_val, axis=1)
        proba_val_symp = clf.predict_proba(X_val_symp)
        pred_val_symp = np.argmax(proba_val_symp, axis=1)
        proba_unk = clf.predict_proba(X_val_unk35)
        pred_unk = np.argmax(proba_unk, axis=1)

        # 5-fold CV train-vs-val gap across BOTH full hybrid (POC) and symptom-only mode
        cv_tr_f1s, cv_va_f1s, cv_tr_accs, cv_va_accs = [], [], [], []
        cv_symp_accs, cv_symp_f1s = [], []
        for f_idx, (ti, vi) in enumerate(skf.split(X_pool, y_pool)):
            if spec["train_on_augmented"]:
                X_fold_fit, y_fold_fit = build_unknown_augmented_dataset(
                    X_pool[ti], y_pool[ti], seed=seed + f_idx, poc_indices=poc_indices
                )
            else:
                X_fold_fit, y_fold_fit = X_pool[ti], y_pool[ti]
            c_fold = spec["factory"]().fit(X_fold_fit, y_fold_fit)
            pt = c_fold.predict(X_pool[ti])
            pv = c_fold.predict(X_pool[vi])
            cv_tr_accs.append(accuracy_score(y_pool[ti], pt))
            cv_va_accs.append(accuracy_score(y_pool[vi], pv))
            cv_tr_f1s.append(f1_score(y_pool[ti], pt, average="macro"))
            cv_va_f1s.append(f1_score(y_pool[vi], pv, average="macro"))

            X_vi_symp = X_pool[vi].copy()
            if poc_indices:
                X_vi_symp[:, list(poc_indices)] = UNKNOWN_VALUE
            pv_symp = c_fold.predict(X_vi_symp)
            cv_symp_accs.append(accuracy_score(y_pool[vi], pv_symp))
            cv_symp_f1s.append(f1_score(y_pool[vi], pv_symp, average="macro"))

        dart_bytes = None
        m2cgen_ok = False
        if spec["supports_m2cgen"]:
            try:
                dart_code = m2c.export_to_dart(clf)
                dart_bytes = len(dart_code.encode("utf-8"))
                m2cgen_ok = True
            except Exception:
                m2cgen_ok = False

        cv_tr_f1 = float(np.mean(cv_tr_f1s))
        cv_va_f1 = float(np.mean(cv_va_f1s))
        cv_gap_f1 = cv_tr_f1 - cv_va_f1

        row = {
            "name": spec["name"],
            "family": spec["family"],
            "train_rows": int(len(X_fit)),
            "train_clean_accuracy": round(float(accuracy_score(y_train_clean, pred_train)), 4),
            "train_clean_macro_f1": round(float(f1_score(y_train_clean, pred_train, average="macro")), 4),
            "val_clean_accuracy": round(float(accuracy_score(y_val_clean, pred_val)), 4),
            "val_clean_macro_f1": round(float(f1_score(y_val_clean, pred_val, average="macro")), 4),
            "val_clean_weighted_f1": round(float(f1_score(y_val_clean, pred_val, average="weighted")), 4),
            "val_clean_top3_accuracy": round(
                float(top_k_accuracy_score(y_val_clean, proba_val, k=3, labels=class_indices)), 4
            ),
            "val_symp_accuracy": round(float(accuracy_score(y_val_clean, pred_val_symp)), 4),
            "val_symp_macro_f1": round(float(f1_score(y_val_clean, pred_val_symp, average="macro")), 4),
            "val_unk35_accuracy": round(float(accuracy_score(y_val_clean, pred_unk)), 4),
            "val_unk35_macro_f1": round(float(f1_score(y_val_clean, pred_unk, average="macro")), 4),
            "cv5_train_accuracy": round(float(np.mean(cv_tr_accs)), 4),
            "cv5_val_accuracy": round(float(np.mean(cv_va_accs)), 4),
            "cv5_train_macro_f1": round(cv_tr_f1, 4),
            "cv5_val_macro_f1": round(cv_va_f1, 4),
            "cv5_symp_accuracy": round(float(np.mean(cv_symp_accs)), 4),
            "cv5_symp_macro_f1": round(float(np.mean(cv_symp_f1s)), 4),
            "cv5_macro_f1_gap": round(cv_gap_f1, 4),
            "m2cgen_dart_supported": m2cgen_ok,
            "dart_code_kb": round(dart_bytes / 1024.0, 2) if dart_bytes is not None else None,
            "train_seconds": round(train_sec, 4),
            "notes": spec["notes"],
        }
        results.append(row)
        fitted_models[spec["name"]] = clf

    # Select best deployable candidate maximizing dual-mode 5-fold CV macro-F1 + unk35 while keeping cv5_macro_f1_gap <= 0.08
    eligible = [
        r
        for r in results
        if r["m2cgen_dart_supported"]
        and r["dart_code_kb"] is not None
        and r["dart_code_kb"] < 1024.0
        and r["cv5_macro_f1_gap"] <= 0.08
    ]
    if not eligible:
        raise RuntimeError("No candidate met m2cgen + <1MB + <=0.08 CV generalization gap criteria.")

    selected_row = max(
        eligible,
        key=lambda r: (
            0.45 * r["cv5_val_macro_f1"]
            + 0.25 * r["cv5_symp_macro_f1"]
            + 0.15 * r["val_clean_macro_f1"]
            + 0.15 * r["val_unk35_macro_f1"],
            -r["cv5_macro_f1_gap"],
        ),
    )
    selected_name = selected_row["name"]
    selected_model = fitted_models[selected_name]

    dt_candidates = [r for r in results if r["family"] == "DecisionTree" and r["m2cgen_dart_supported"]]
    best_dt_row = max(dt_candidates, key=lambda r: r["cv5_val_macro_f1"])
    best_dt_model = fitted_models[best_dt_row["name"]]

    models_dir.mkdir(parents=True, exist_ok=True)
    selected_path = models_dir / "gramcare_symptom_model.joblib"
    dt_path = models_dir / "gramcare_dt_baseline.joblib"
    nb_path = models_dir / "gramcare_nb_baseline.joblib"

    joblib.dump(selected_model, selected_path)
    joblib.dump(best_dt_model, dt_path)
    joblib.dump(fitted_models["BernoulliNB_baseline"], nb_path)

    model_sha256 = hashlib.sha256(selected_path.read_bytes()).hexdigest()

    comparison_payload = {
        "seed": seed,
        "selected_model_name": selected_name,
        "best_decision_tree_name": best_dt_row["name"],
        "candidates": results,
    }
    with (models_dir / "validation_comparison.json").open("w", encoding="utf-8") as f:
        json.dump(comparison_payload, f, indent=2)

    manifest = {
        "schema_version": features_contract["schema_version"],
        "model_version": "gramcare-symptoms-v2.0",
        "selected_candidate": selected_name,
        "estimator_class": type(selected_model).__name__,
        "estimator_params": selected_model.get_params(),
        "feature_count": len(feature_ids),
        "class_count": len(class_indices),
        "max_returned_conditions": 3,
        "min_returned_score": 0.05,
        "score_type": "uncalibrated_model_score",
        "notice": "AI-assisted possible conditions only; not a medical diagnosis.",
        "dart_export_tool": f"m2cgen=={m2c.__version__}",
        "dart_code_kb": selected_row["dart_code_kb"],
        "joblib_artifact": "models/gramcare_symptom_model.joblib",
        "joblib_sha256": model_sha256,
        "random_seed": seed,
    }
    with (CONTRACTS_DIR / "model_manifest.json").open("w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    return comparison_payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Train and compare GramCare symptom classifiers.")
    parser.add_argument("--prepared-dir", type=Path, default=DEFAULT_PREPARED_DIR)
    parser.add_argument("--models-dir", type=Path, default=MODELS_DIR)
    parser.add_argument("--seed", type=int, default=RANDOM_SEED)
    args = parser.parse_args()

    payload = train_and_select(prepared_dir=args.prepared_dir, models_dir=args.models_dir, seed=args.seed)
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
