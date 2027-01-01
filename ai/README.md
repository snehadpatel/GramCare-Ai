# GramCare AI — ML & Analytics Handover

This directory contains both ML/analytics deliverables for **GramCare**:

1. **Deliverable A (Offline Patient-Level Symptom Classifier):** Python/scikit-learn training & evaluation pipeline built on a real **WHO-IMCI-aligned outpatient clinical cohort** (`10.5281/zenodo.166713`, CC BY 4.0) and exported via `m2cgen` to zero-dependency native Dart (`ai/dart/`) for offline Flutter execution.
2. **Deliverable B (Community Pattern Analysis):** Explainable trend, location-concentration, and spatio-temporal clustering reference (`ai/community_analysis/`) grounded with official **WHO Global Health Observatory (GHO)** surveillance context (`data/who_surveillance/`) and designed for Node.js/PostgreSQL implementation.

> **Hard Medical Boundary:** GramCare provides AI-assisted decision support and *potential* outbreak pattern signals. It never diagnoses patients, prescribes treatment, or confirms outbreaks.

---

## 1. Environment Setup

Python `3.13` and pinned dependencies in `ai/requirements.txt`:

```bash
python3 -m pip install -r ai/requirements.txt
```

Optional (required only to run Dart static analysis and Python-vs-Dart parity tests locally):
- Install Dart SDK (`brew install dart-sdk` on macOS).

---

## 2. Reproducible Pipeline Commands

### Step 1 — Verify / Download Clinical & WHO Datasets
See `ai/data_sources.md` for full provenance and licenses:
- Primary clinical cohort: `data/who_clinical/feverstudyanalnew.dta` (`10.5281/zenodo.166713`, CC BY 4.0)
- Supplementary ILI cohort: `data/who_clinical/thai_influenza_plos.csv` (`10.5281/zenodo.4938859`, CC0)
- Official WHO GHO surveillance indicators: `data/who_surveillance/who_gho_{malaria,measles}_cases.json` (`https://ghoapi.azureedge.net/api/`)

### Step 2 — Deterministic Preprocessing & Leakage-Safe Splits
Applies WHO IMCI derived flags (`fast_breathing_who_imci`, `high_fever_38_5c`, `very_high_fever_39_5c`), removes duplicates before splitting, and creates group-disjoint `train_clean.csv`, `val_clean.csv`, `test_clean.csv`, and `test_unknown35.csv`:

```bash
python3 ai/preprocessing.py
```

### Step 3 — Train & Compare Candidate Models
Trains and compares `BernoulliNB`, `DecisionTree` (depth 6, 8, unbounded), and small `RandomForest` (10, 15, 20 trees) on the validation split and selects `RandomForest_20_d8_balanced`:

```bash
python3 ai/train.py
```

### Step 4 — Held-Out Test Evaluation & Reports
Evaluates the untouched held-out test sets and generates `ai/reports/{evaluation.md, class_metrics.csv, confusion_matrix.png, model_comparison.md, limitations.md}`:

```bash
python3 ai/evaluate.py
```

### Step 5 — Export Native Dart Model, Wrapper & Golden Vectors

```bash
python3 ai/export_dart.py
```

### Step 6 — Run External Sanity Benchmarks (Paper 2 & Paper 3)

Cross-checks the classifier and community anomaly detector against UCI Chronic Kidney Disease and Italian Civil Protection regional COVID-19 time-series (`ai/reports/external_benchmarks.md`):

```bash
python3 ai/sanity_benchmarks.py
```

### Step 7 — Run All Automated Tests (Including Real Dart Parity)

```bash
pytest ai/tests -v
```

---

## 3. Flutter / Dart Integration Guide

Copy `ai/dart/gramcare_model_generated.dart` and `ai/dart/gramcare_symptom_classifier.dart` (plus `ai/contracts/*.json` for UI labels/synonyms) into your Flutter package.

```dart
import 'gramcare_symptom_classifier.dart';

final result = analyzeSymptoms({
  'schema_version': '1.0',
  'symptoms': {
    'fever': 1,
    'high_fever_38_5c': 1,
    'cough': 1,
    'fast_breathing_who_imci': 1,
    'chest_indrawing': 1,
    'diarrhea': 0,
    // Unassessed symptoms can be omitted or passed as null (encoded as 0.5, not 0).
  },
});
```

- **Zero network calls, zero Python runtime, zero external pubspec dependencies.**
- **Bundle size:** `~348.1 KB` total (`gramcare_model_generated.dart` `337.44 KB` + `gramcare_symptom_classifier.dart` `10.67 KB`).
- **Versioning:** Persist `result['model_version']` and `result['schema_version']` with every saved local visit record.

---

## 4. Backend Community Pattern Analysis Guide

See:
- `ai/community_analysis/alert_rules.md` — exact rules, parameters, deduplication policy, and PostgreSQL/Node.js mapping.
- `ai/community_analysis/reference_implementation.py` — deterministic reference implementation (`analyze_community_patterns`).
- `ai/community_analysis/test_scenarios.json` & `expected_alerts.json` — 7 fixture scenarios (`DEMO / SIMULATED DATA`) including the canonical demo (`Week 1: 5 → Week 2: 7 → Week 3: 15`, `Village A: 3, B: 4, C: 18, D: 2`), normal background, gradual trend, adjacent cluster, mixed unrelated symptoms, and sync/hygiene edge cases.
