# Model Card — `gramcare-symptoms-v2.0`

## 1. Model Details
- **Model ID:** `gramcare-symptoms-v2.0`
- **Architecture:** Regularized Hybrid `RandomForestClassifier` (`n_estimators=60`, `max_depth=8`, `min_samples_leaf=10`, `class_weight="balanced"`, `random_state=42`)
- **Training Stack:** Python `3.13` + `scikit-learn==1.7.2`
- **On-Device Export:** `m2cgen==0.10.0` → zero-dependency native Dart (`554.49 KB` model + `15.58 KB` wrapper = `570.07 KB` total, `< 1 MB`)
- **Schema Version:** `1.0` (`55` structured clinical & optional CHW point-of-care features, `5` primary-care conditions)

## 2. Intended Use & Hard Boundaries
- **Intended Use:** Offline dual-mode point-of-care decision support inside the GramCare mobile app for rural health workers (`hybrid_with_poc_tests` when CHW rapid tests are available, or `symptom_only` fallback when rapid tests are omitted/`null`), surfacing up to **3 ranked possible conditions**, contributing symptoms, WHO-IMCI danger-sign alerts, and screening prompts.
- **Out-of-Scope / Prohibited Uses:** Not a clinical diagnostic device; must never confirm diseases, recommend medications/prescriptions, replace clinicians, or operate autonomously without human judgement.

## 3. Training, Regularization & Generalization
- **Source:** Swiss TPH / WHO-IMCI Tanzania Outpatient Fever Cohort (`10.5281/zenodo.166713`, CC BY 4.0, *NEJM* 2014).
- **Split Integrity:** `746` scoped clinical encounters deduplicated to `690` unique rows across 5 target classes (`gastroenteritis`, `malaria`, `pneumonia_lrti`, `upper_respiratory_infection`, `urinary_tract_infection`), split by exact `feat_key` group into `448` train / `103` validation / `139` untouched held-out test (`0` cross-split feature leakage).
- **Dual-Mode & Overfitting Mitigation (`v2.0`):** Every fold trains across full-hybrid views, symptom-only masked views (4 POC columns = `0.5`), and missingness-masked views with `min_samples_leaf=10` and `max_depth=8`, keeping 5-fold CV macro-F1 train-vs-val gap at **`0.0433`** (`cv5_train_f1=0.9117` vs `cv5_val_f1=0.8685`, `cv5_train_acc=0.9260` vs `cv5_val_acc=0.8893`).

## 4. Quantitative Held-Out Performance (`n=139`)
| Condition | Accuracy | Macro-F1 | Weighted-F1 | Top-3 Accuracy |
|---|---:|---:|---:|---:|
| CHW Hybrid POC (`test_clean.csv`: symptoms + RDT/dipstick) | `0.8921` | `0.8780` | `0.8949` | `0.9856` |
| Symptom-Only Fallback (`test_symptom_only.csv`: POC=`0.5`) | `0.8345` | `0.7804` | `0.8318` | `0.9712` |
| Partial assessment — 35% unknown (`test_unknown35.csv`) | `0.7482` | `0.7020` | `0.7471` | `0.9568` |

## 5. Caveats & Limitations
- **Pediatric Fever Population:** Source patients are aged `2.1`–`131.0` months and `99.6%` febrile; adult or afebrile accuracy is unverified (general adult/pediatric ILI behavior is cross-checked separately in `ai/sanity_benchmarks.py` on `thai_influenza_plos.csv`).
- **Symptom-Only Screening Prompts:** Without optional Malaria RDT or urine dipstick inputs, overlapping febrile syndromes trigger explicit `recommended_field_checks` and WHO-IMCI `danger_sign_alert` flags rather than relying on Top-1 guessing alone.
- **Uncalibrated Scores:** Output scores (`score_type: "uncalibrated_model_score"`) reflect relative ensemble vote fractions, not calibrated clinical probabilities.
