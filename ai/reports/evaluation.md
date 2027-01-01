# GramCare AI — Held-Out Evaluation Report

**Model Version:** `gramcare-symptoms-v2.0`  
**Selected Estimator:** `RandomForest_60_d8_leaf10_balanced` (`RandomForestClassifier`)  
**Source Clinical Dataset:** Swiss TPH / WHO-IMCI Tanzania Fever Cohort (`10.5281/zenodo.166713`, CC BY 4.0)  
**Held-Out Test Split Size:** `139` deduplicated clinical encounters (group-split by `feat_key`; zero overlap with train/val)

> **Evaluation Integrity Note:** Metrics below are measured on real de-identified outpatient pediatric encounters (`feverstudyanalnew.dta`) across both CHW hybrid mode (symptoms + optional Malaria RDT / urine dipstick / auscultation) and strict symptom-only fallback mode (optional rapid tests masked to `0.5`). Outputs are decision support only.

## 1. Aggregate Held-Out Metrics

| Evaluation Condition | Accuracy | Macro-F1 | Weighted-F1 | Top-3 Accuracy |
|---|---:|---:|---:|---:|
| CHW Hybrid POC (`test_clean.csv`: symptoms + RDT/dipstick) | 0.8921 | 0.8780 | 0.8949 | 0.9856 |
| Symptom-Only Fallback (`test_symptom_only.csv`: POC=0.5) | 0.8345 | 0.7804 | 0.8318 | 0.9712 |
| Partial assessment — 35% unknown/null (`test_unknown35.csv`) | 0.7482 | 0.7020 | 0.7471 | 0.9568 |

## 2. Per-Class Metrics (Held-Out Hybrid POC vs Symptom-Only)

| Class | Precision (Hybrid) | Recall (Hybrid) | F1 (Hybrid) | Recall (Symp-Only) | F1 (Symp-Only) | Support |
|---|---:|---:|---:|---:|---:|---:|
| `gastroenteritis` (Acute Gastroenteritis) | 0.9333 | 0.8750 | 0.9032 | 0.8750 | 0.9032 | 16 |
| `malaria` (Malaria (Suspected Febrile Illness)) | 1.0000 | 0.9048 | 0.9500 | 0.6667 | 0.6829 | 21 |
| `pneumonia_lrti` (Pneumonia / Lower Respiratory Infection) | 0.8333 | 0.9375 | 0.8824 | 0.9375 | 0.8696 | 32 |
| `upper_respiratory_infection` (Upper Respiratory Tract Infection (URTI)) | 0.9455 | 0.8667 | 0.9043 | 0.8833 | 0.8908 | 60 |
| `urinary_tract_infection` (Urinary Tract Infection (UTI)) | 0.6429 | 0.9000 | 0.7500 | 0.5000 | 0.5556 | 10 |

## 3. Class Imbalance & Error Analysis

- **Class Support Range (Held-Out Test):** `urinary_tract_infection` (`10`) to `upper_respiratory_infection` (`60`).
- **Cross-Class Feature Collisions:** `5` unique 55-feature combinations appear under more than one clinical diagnosis without lab tests.
- **Top Confusion Pairs (True → Predicted, Count):**
  - `upper_respiratory_infection` → `urinary_tract_infection`: `5`
  - `malaria` → `pneumonia_lrti`: `2`
  - `pneumonia_lrti` → `upper_respiratory_infection`: `2`
  - `upper_respiratory_infection` → `pneumonia_lrti`: `2`
  - `gastroenteritis` → `pneumonia_lrti`: `1`
  - `gastroenteritis` → `upper_respiratory_infection`: `1`
  - `upper_respiratory_infection` → `gastroenteritis`: `1`
  - `urinary_tract_infection` → `pneumonia_lrti`: `1`

Confusion matrix visualization: `ai/reports/confusion_matrix.png`.

## 4. Abstention & Unknown-Input Verification

| Test Case | Status | Top Condition | Top Score | Assessed | Present |
|---|---|---|---:|---:|---:|
| `all_unknown` | `insufficient_information` | — | — | 0 | 0 |
| `all_absent` | `insufficient_information` | — | — | 55 | 0 |
| `only_two_assessed` | `insufficient_information` | — | — | 2 | 2 |
| `only_absent_few_assessed` | `insufficient_information` | — | — | 4 | 0 |
| `single_nonspecific_fever` | `uncertain` | `upper_respiratory_infection` | 0.2984 | 4 | 1 |
| `conflicting_multi_system` | `ok` | `pneumonia_lrti` | 0.4500 | 5 | 5 |
