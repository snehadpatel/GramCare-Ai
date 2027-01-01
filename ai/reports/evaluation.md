# GramCare AI — Held-Out Evaluation Report

**Model Version:** `gramcare-symptoms-v1.2`  
**Selected Estimator:** `RandomForest_20_d6_leaf10_balanced` (`RandomForestClassifier`)  
**Source Clinical Dataset:** Swiss TPH / WHO-IMCI Tanzania Fever Cohort (`10.5281/zenodo.166713`, CC BY 4.0)  
**Held-Out Test Split Size:** `129` deduplicated clinical encounters (group-split by `feat_key`; zero overlap with train/val)

> **Evaluation Integrity Note:** Metrics below are measured on real de-identified outpatient pediatric encounters (`feverstudyanalnew.dta`) using only field-assessable symptoms, WHO-IMCI signs, and basic age/sex attributes (all lab tests and X-rays excluded). Outputs are decision support only.

## 1. Aggregate Held-Out Metrics

| Evaluation Condition | Accuracy | Macro-F1 | Weighted-F1 | Top-3 Accuracy |
|---|---:|---:|---:|---:|
| Clean complete symptoms (`test_clean.csv`) | 0.8217 | 0.7376 | 0.8138 | 0.9690 |
| Partial assessment — 35% unknown/null (`test_unknown35.csv`) | 0.6589 | 0.6220 | 0.6884 | 0.9302 |

## 2. Per-Class Metrics (Held-Out Clean Test)

| Class | Precision | Recall | F1-Score | Support |
|---|---:|---:|---:|---:|
| `gastroenteritis` (Acute Gastroenteritis) | 1.0000 | 0.8750 | 0.9333 | 16 |
| `malaria` (Malaria (Suspected Febrile Illness)) | 0.8333 | 0.5000 | 0.6250 | 20 |
| `pneumonia_lrti` (Pneumonia / Lower Respiratory Infection) | 0.8857 | 1.0000 | 0.9394 | 31 |
| `upper_respiratory_infection` (Upper Respiratory Tract Infection (URTI)) | 0.8136 | 0.9057 | 0.8571 | 53 |
| `urinary_tract_infection` (Urinary Tract Infection (UTI)) | 0.3333 | 0.3333 | 0.3333 | 9 |

## 3. Class Imbalance & Error Analysis

- **Class Support Range (Held-Out Test):** `urinary_tract_infection` (`9`) to `upper_respiratory_infection` (`53`).
- **Cross-Class Feature Collisions:** `16` unique 45-feature combinations appear under more than one clinical diagnosis without lab tests.
- **Top Confusion Pairs (True → Predicted, Count):**
  - `malaria` → `upper_respiratory_infection`: `6`
  - `urinary_tract_infection` → `upper_respiratory_infection`: `4`
  - `upper_respiratory_infection` → `urinary_tract_infection`: `3`
  - `malaria` → `pneumonia_lrti`: `2`
  - `malaria` → `urinary_tract_infection`: `2`
  - `gastroenteritis` → `upper_respiratory_infection`: `1`
  - `gastroenteritis` → `urinary_tract_infection`: `1`
  - `upper_respiratory_infection` → `malaria`: `1`

Confusion matrix visualization: `ai/reports/confusion_matrix.png`.

## 4. Abstention & Unknown-Input Verification

| Test Case | Status | Top Condition | Top Score | Assessed | Present |
|---|---|---|---:|---:|---:|
| `all_unknown` | `insufficient_information` | — | — | 0 | 0 |
| `all_absent` | `insufficient_information` | — | — | 45 | 0 |
| `only_two_assessed` | `insufficient_information` | — | — | 2 | 2 |
| `only_absent_few_assessed` | `insufficient_information` | — | — | 4 | 0 |
| `single_nonspecific_fever` | `uncertain` | `urinary_tract_infection` | 0.3565 | 4 | 1 |
| `conflicting_multi_system` | `ok` | `gastroenteritis` | 0.4634 | 5 | 5 |
