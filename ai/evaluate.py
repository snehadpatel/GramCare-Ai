"""Reproducible held-out evaluation and report generation for GramCare AI."""

from __future__ import annotations

import os

os.environ.setdefault("MPLCONFIGDIR", "/tmp/gramcare_mpl")

import argparse
import csv
import json
from pathlib import Path
from typing import Any

import joblib
import matplotlib
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    top_k_accuracy_score,
)

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from inference import analyze_symptoms, load_model_bundle  # noqa: E402
from preprocessing import DEFAULT_PREPARED_DIR, load_contracts  # noqa: E402

AI_DIR = Path(__file__).resolve().parent
MODELS_DIR = AI_DIR / "models"
REPORTS_DIR = AI_DIR / "reports"


def _top_confusions(cm: np.ndarray, labels: list[str], top_n: int = 8) -> list[tuple[str, str, int]]:
    """Extract largest off-diagonal confusion counts."""
    pairs: list[tuple[str, str, int]] = []
    for i in range(len(labels)):
        for j in range(len(labels)):
            if i != j and cm[i, j] > 0:
                pairs.append((labels[i], labels[j], int(cm[i, j])))
    pairs.sort(key=lambda item: -item[2])
    return pairs[:top_n]


def _run_abstention_checks(
    model: Any,
    features_contract: dict[str, Any],
    conditions_contract: dict[str, Any],
    manifest: dict[str, Any],
) -> list[dict[str, Any]]:
    """Evaluate abstention and low-information handling on edge-case payloads."""
    feature_ids = [f["feature_id"] for f in features_contract["features"]]
    cases = [
        ("all_unknown", {fid: None for fid in feature_ids}),
        ("all_absent", {fid: 0 for fid in feature_ids}),
        ("only_two_assessed", {"fever": 1, "cough": 1}),
        ("only_absent_few_assessed", {"fever": 0, "cough": 0, "headache": 0, "diarrhea": 0}),
        ("single_nonspecific_fever", {"fever": 1, "cough": 0, "diarrhea": 0, "skin_rash": 0}),
        ("conflicting_multi_system", {"cough": 1, "fast_breathing_who_imci": 1, "diarrhea": 1, "painful_urination": 1, "skin_rash": 1}),
    ]
    results = []
    for case_name, syms in cases:
        res = analyze_symptoms(
            {"schema_version": "1.0", "symptoms": syms},
            model=model,
            features_contract=features_contract,
            conditions_contract=conditions_contract,
            manifest=manifest,
        )
        top_cond = res["possible_conditions"][0]["condition_id"] if res["possible_conditions"] else None
        top_score = res["possible_conditions"][0]["score"] if res["possible_conditions"] else None
        results.append(
            {
                "case": case_name,
                "status": res["status"],
                "top_condition": top_cond,
                "top_score": top_score,
                "assessed_count": res["assessed_symptom_count"],
                "present_count": res["present_symptom_count"],
            }
        )
    return results


def evaluate_all(
    prepared_dir: Path = DEFAULT_PREPARED_DIR,
    models_dir: Path = MODELS_DIR,
    reports_dir: Path = REPORTS_DIR,
) -> dict[str, Any]:
    """Run held-out evaluation on test_clean and test_unknown35 and emit all reports."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    model, features_contract, conditions_contract, manifest = load_model_bundle()
    dt_model = joblib.load(models_dir / "gramcare_dt_baseline.joblib")
    nb_model = joblib.load(models_dir / "gramcare_nb_baseline.joblib")
    with (models_dir / "validation_comparison.json").open("r", encoding="utf-8") as f:
        val_comp = json.load(f)

    feature_ids = [f["feature_id"] for f in features_contract["features"]]
    conditions_sorted = sorted(conditions_contract["conditions"], key=lambda c: c["class_index"])
    class_indices = [c["class_index"] for c in conditions_sorted]
    class_ids = [c["condition_id"] for c in conditions_sorted]
    class_labels = [c["label"] for c in conditions_sorted]

    test_clean_df = pd.read_csv(prepared_dir / "test_clean.csv")
    test_unk_df = pd.read_csv(prepared_dir / "test_unknown35.csv")
    with (prepared_dir / "prep_summary.json").open("r", encoding="utf-8") as f:
        prep_summary = json.load(f)

    X_test_clean = test_clean_df[feature_ids].to_numpy(dtype=float)
    y_test = test_clean_df["class_index"].to_numpy(dtype=int)
    X_test_unk35 = test_unk_df[feature_ids].to_numpy(dtype=float)

    # Selected model held-out predictions
    proba_clean = model.predict_proba(X_test_clean)
    pred_clean = np.argmax(proba_clean, axis=1)
    proba_unk35 = model.predict_proba(X_test_unk35)
    pred_unk35 = np.argmax(proba_unk35, axis=1)

    # Per-class metrics (clean held-out)
    cls_report = classification_report(
        y_test,
        pred_clean,
        labels=class_indices,
        target_names=class_ids,
        output_dict=True,
        zero_division=0,
    )

    csv_path = reports_dir / "class_metrics.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["class_index", "condition_id", "display_label", "precision", "recall", "f1_score", "support"])
        for c in conditions_sorted:
            cid = c["condition_id"]
            row = cls_report[cid]
            writer.writerow(
                [
                    c["class_index"],
                    cid,
                    c["label"],
                    f"{row['precision']:.4f}",
                    f"{row['recall']:.4f}",
                    f"{row['f1-score']:.4f}",
                    int(row["support"]),
                ]
            )

    # Confusion matrix PNG
    cm = confusion_matrix(y_test, pred_clean, labels=class_indices)
    fig, ax = plt.subplots(figsize=(10, 8))
    sns.heatmap(
        cm,
        annot=True,
        fmt="d",
        cmap="Blues",
        xticklabels=class_ids,
        yticklabels=class_ids,
        ax=ax,
    )
    ax.set_xlabel("Predicted Possible Condition", fontsize=11)
    ax.set_ylabel("Reference Label (Held-Out Test)", fontsize=11)
    ax.set_title(
        f"GramCare Held-Out Confusion Matrix — {manifest['selected_candidate']} (n={len(y_test)})",
        fontsize=12,
    )
    plt.xticks(rotation=30, ha="right")
    plt.yticks(rotation=0)
    plt.tight_layout()
    fig.savefig(reports_dir / "confusion_matrix.png", dpi=180)
    plt.close(fig)

    clean_metrics = {
        "accuracy": round(float(accuracy_score(y_test, pred_clean)), 4),
        "macro_f1": round(float(f1_score(y_test, pred_clean, average="macro")), 4),
        "weighted_f1": round(float(f1_score(y_test, pred_clean, average="weighted")), 4),
        "top3_accuracy": round(
            float(top_k_accuracy_score(y_test, proba_clean, k=3, labels=class_indices)), 4
        ),
    }
    unk35_metrics = {
        "accuracy": round(float(accuracy_score(y_test, pred_unk35)), 4),
        "macro_f1": round(float(f1_score(y_test, pred_unk35, average="macro")), 4),
        "weighted_f1": round(float(f1_score(y_test, pred_unk35, average="weighted")), 4),
        "top3_accuracy": round(
            float(top_k_accuracy_score(y_test, proba_unk35, k=3, labels=class_indices)), 4
        ),
    }

    # Test-set comparison across selected RF, best DT, and BernoulliNB
    test_comparison = []
    for name, est in [
        (manifest["selected_candidate"], model),
        (val_comp["best_decision_tree_name"], dt_model),
        ("BernoulliNB_baseline", nb_model),
    ]:
        p_c = est.predict_proba(X_test_clean)
        y_c = np.argmax(p_c, axis=1)
        p_u = est.predict_proba(X_test_unk35)
        y_u = np.argmax(p_u, axis=1)
        test_comparison.append(
            {
                "name": name,
                "test_clean_accuracy": round(float(accuracy_score(y_test, y_c)), 4),
                "test_clean_macro_f1": round(float(f1_score(y_test, y_c, average="macro")), 4),
                "test_clean_top3_accuracy": round(
                    float(top_k_accuracy_score(y_test, p_c, k=3, labels=class_indices)), 4
                ),
                "test_unk35_accuracy": round(float(accuracy_score(y_test, y_u)), 4),
                "test_unk35_macro_f1": round(float(f1_score(y_test, y_u, average="macro")), 4),
            }
        )

    confusions = _top_confusions(cm, class_ids)
    abstention_rows = _run_abstention_checks(model, features_contract, conditions_contract, manifest)

    # Write evaluation.md
    eval_lines = [
        "# GramCare AI — Held-Out Evaluation Report",
        "",
        f"**Model Version:** `{manifest['model_version']}`  ",
        f"**Selected Estimator:** `{manifest['selected_candidate']}` (`{manifest['estimator_class']}`)  ",
        f"**Source Clinical Dataset:** Swiss TPH / WHO-IMCI Tanzania Fever Cohort (`10.5281/zenodo.166713`, CC BY 4.0)  ",
        f"**Held-Out Test Split Size:** `{len(y_test)}` deduplicated clinical encounters (group-split by `feat_key`; zero overlap with train/val)",
        "",
        "> **Evaluation Integrity Note:** Metrics below are measured on real de-identified outpatient pediatric encounters (`feverstudyanalnew.dta`) using only field-assessable symptoms, WHO-IMCI signs, and basic age/sex attributes (all lab tests and X-rays excluded). Outputs are decision support only.",
        "",
        "## 1. Aggregate Held-Out Metrics",
        "",
        "| Evaluation Condition | Accuracy | Macro-F1 | Weighted-F1 | Top-3 Accuracy |",
        "|---|---:|---:|---:|---:|",
        f"| Clean complete symptoms (`test_clean.csv`) | {clean_metrics['accuracy']:.4f} | {clean_metrics['macro_f1']:.4f} | {clean_metrics['weighted_f1']:.4f} | {clean_metrics['top3_accuracy']:.4f} |",
        f"| Partial assessment — 35% unknown/null (`test_unknown35.csv`) | {unk35_metrics['accuracy']:.4f} | {unk35_metrics['macro_f1']:.4f} | {unk35_metrics['weighted_f1']:.4f} | {unk35_metrics['top3_accuracy']:.4f} |",
        "",
        "## 2. Per-Class Metrics (Held-Out Clean Test)",
        "",
        "| Class | Precision | Recall | F1-Score | Support |",
        "|---|---:|---:|---:|---:|",
    ]
    for c in conditions_sorted:
        r = cls_report[c["condition_id"]]
        eval_lines.append(
            f"| `{c['condition_id']}` ({c['label']}) | {r['precision']:.4f} | {r['recall']:.4f} | {r['f1-score']:.4f} | {int(r['support'])} |"
        )

    eval_lines.extend(
        [
            "",
            "## 3. Class Imbalance & Error Analysis",
            "",
            f"- **Class Support Range (Held-Out Test):** `urinary_tract_infection` (`{int(cls_report['urinary_tract_infection']['support'])}`) to `upper_respiratory_infection` (`{int(cls_report['upper_respiratory_infection']['support'])}`).",
            f"- **Cross-Class Feature Collisions:** `{prep_summary['cross_class_feature_collisions']}` unique {len(feature_ids)}-feature combinations appear under more than one clinical diagnosis without lab tests.",
            "- **Top Confusion Pairs (True → Predicted, Count):**",
        ]
    )
    for true_lbl, pred_lbl, cnt in confusions:
        eval_lines.append(f"  - `{true_lbl}` → `{pred_lbl}`: `{cnt}`")

    eval_lines.extend(
        [
            "",
            "Confusion matrix visualization: `ai/reports/confusion_matrix.png`.",
            "",
            "## 4. Abstention & Unknown-Input Verification",
            "",
            "| Test Case | Status | Top Condition | Top Score | Assessed | Present |",
            "|---|---|---|---:|---:|---:|",
        ]
    )
    for row in abstention_rows:
        score_str = f"{row['top_score']:.4f}" if row["top_score"] is not None else "—"
        cond_str = f"`{row['top_condition']}`" if row["top_condition"] else "—"
        eval_lines.append(
            f"| `{row['case']}` | `{row['status']}` | {cond_str} | {score_str} | {row['assessed_count']} | {row['present_count']} |"
        )

    (reports_dir / "evaluation.md").write_text("\n".join(eval_lines) + "\n", encoding="utf-8")

    # Write model_comparison.md
    comp_lines = [
        "# GramCare AI — Model Comparison & Selection Rationale",
        "",
        "## 1. Validation & 5-Fold CV Generalization Comparison (All Candidates)",
        "",
        "| Candidate | Family | CV5 Train F1 | CV5 Val F1 | CV5 F1 Gap | Val Clean Macro-F1 | Val 35%-Unk F1 | m2cgen Dart? | Dart Size (KB) |",
        "|---|---|---:|---:|---:|---:|---:|:---:|---:|",
    ]
    for r in val_comp["candidates"]:
        kb = f"{r['dart_code_kb']:.2f}" if r["dart_code_kb"] is not None else "—"
        sup = "Yes" if r["m2cgen_dart_supported"] else "No"
        comp_lines.append(
            f"| `{r['name']}` | {r['family']} | {r['cv5_train_macro_f1']:.4f} | {r['cv5_val_macro_f1']:.4f} | {r['cv5_macro_f1_gap']:.4f} | {r['val_clean_macro_f1']:.4f} | {r['val_unk35_macro_f1']:.4f} | {sup} | {kb} |"
        )

    comp_lines.extend(
        [
            "",
            "## 2. Final Held-Out Test Comparison (Selected vs Baselines)",
            "",
            "| Model | Test Clean Acc | Test Clean Macro-F1 | Test Top-3 Acc | Test 35%-Unknown Acc | Test 35%-Unknown Macro-F1 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for r in test_comparison:
        comp_lines.append(
            f"| `{r['name']}` | {r['test_clean_accuracy']:.4f} | {r['test_clean_macro_f1']:.4f} | {r['test_clean_top3_accuracy']:.4f} | {r['test_unk35_accuracy']:.4f} | {r['test_unk35_macro_f1']:.4f} |"
        )

    comp_lines.extend(
        [
            "",
            "## 3. Selection Rationale",
            "",
            f"- **Selected Model:** `{manifest['selected_candidate']}` (`{manifest['estimator_class']}`).",
            "- **Why not `BernoulliNB_baseline`?** `BernoulliNB` cannot be transpiled by `m2cgen` to Dart and degrades sharply when unknown/null features (`0.5`) are present.",
            "- **Why not a single Decision Tree?** While ultra-compact (`7–19 KB`), a single tree has higher variance on small real clinical datasets (`n=415` train encounters).",
            f"- **Why `{manifest['selected_candidate']}` wins:** Combines class-balanced weighting for minority conditions (`malaria`, `urinary_tract_infection`), strong top-3 differential coverage, zero-dependency `m2cgen` Dart export (`{manifest['dart_code_kb']} KB` `< 1 MB`), and faithful leave-one-symptom-out explanations.",
        ]
    )
    (reports_dir / "model_comparison.md").write_text("\n".join(comp_lines) + "\n", encoding="utf-8")

    # Write limitations.md
    lim_lines = [
        "# GramCare AI — Limitations & Scope Boundaries",
        "",
        "1. **Pediatric Outpatient Cohort:** The primary clinical dataset (`10.5281/zenodo.166713`, Swiss TPH Tanzania Fever Study) covers children aged `2.1` to `131.0` months (`~0.2–10.9` years) presenting with fever (`99.6%` febrile). Generalization to adults or afebrile primary-care visits is unverified.",
        "2. **Symptom-Only Ceiling Without Lab Diagnostics:** Laboratory tests (`rdtmalaria`, `bsmalaria`, `urinecult`, `bloodcult`, `xray`) were intentionally excluded because field health workers collect structured symptoms offline. Overlapping febrile conditions (`malaria` vs `urinary_tract_infection` vs `upper_respiratory_infection`) cannot be definitively separated without point-of-care testing — making human review and Top-3 differential framing essential.",
        "3. **Sample Size & Class Imbalance:** After strict deduplication, the 5 scoped classes total `641` unique encounters (`urinary_tract_infection` has `49` total, `12` in held-out test), so minority-class F1 variance is non-trivial.",
        "4. **Uncalibrated Model Scores:** Random Forest balanced tree-vote fractions (`score_type: \"uncalibrated_model_score\"`) represent relative ranking scores, **not** calibrated clinical probabilities.",
        "5. **Excluded Low-Support Conditions:** Rare classes in the cohort (`typhoiddoc`: 33, `otitis`: 25, `skin`: 15, `meningitis`: 2) and undifferentiated fevers (`152`) are outside the 5 target classes and trigger `uncertain` / referral guidance when presentation is atypical.",
        "6. **Decision Support Only:** Outputs must never be presented as definitive medical diagnoses or treatment prescriptions.",
        "7. **Community Pattern Detection Boundaries:** While WHO GHO surveillance data (`data/who_surveillance/`) provides macro epidemiological context, Deliverable B thresholds and village scenarios (`DEMO / SIMULATED DATA`) are engineered for prototype verification rather than validated public-health alert thresholds.",
    ]
    (reports_dir / "limitations.md").write_text("\n".join(lim_lines) + "\n", encoding="utf-8")

    summary_out = {
        "clean_metrics": clean_metrics,
        "unk35_metrics": unk35_metrics,
        "test_comparison": test_comparison,
        "abstention_checks": abstention_rows,
    }
    with (reports_dir / "evaluation_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary_out, f, indent=2)
    return summary_out


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate GramCare AI models on held-out test set.")
    parser.add_argument("--prepared-dir", type=Path, default=DEFAULT_PREPARED_DIR)
    parser.add_argument("--models-dir", type=Path, default=MODELS_DIR)
    parser.add_argument("--reports-dir", type=Path, default=REPORTS_DIR)
    args = parser.parse_args()

    out = evaluate_all(prepared_dir=args.prepared_dir, models_dir=args.models_dir, reports_dir=args.reports_dir)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
