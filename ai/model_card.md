# Model Card — `gramcare-symptoms-v1.2`

## 1. Model Details
- **Model ID:** `gramcare-symptoms-v1.2`
- **Architecture:** Regularized `RandomForestClassifier` (`n_estimators=20`, `max_depth=6`, `min_samples_leaf=10`, `class_weight="balanced"`, `random_state=42`)
- **Training Stack:** Python `3.13` + `scikit-learn==1.7.2`
- **On-Device Export:** `m2cgen==0.10.0` → zero-dependency native Dart (`106.69 KB` model + `10.84 KB` wrapper = `117.53 KB` total)
- **Schema Version:** `1.0` (`45` structured clinical & WHO-IMCI features, `5` primary-care conditions)

## 2. Intended Use & Hard Boundaries
- **Intended Use:** Offline point-of-care decision support inside the GramCare mobile app for rural health workers, surfacing up to **3 ranked possible conditions** alongside contributing symptoms (`status`: `ok`, `uncertain`, or `insufficient_information`).
- **Out-of-Scope / Prohibited Uses:** Not a clinical diagnostic device; must never confirm diseases, recommend medications/prescriptions, replace clinicians, or operate autonomously without human judgement.

## 3. Training, Regularization & Generalization
- **Source:** Swiss TPH / WHO-IMCI Tanzania Outpatient Fever Cohort (`10.5281/zenodo.166713`, CC BY 4.0, *NEJM* 2014).
- **Split Integrity:** `746` scoped clinical encounters deduplicated to `649` unique rows across 5 target classes (`gastroenteritis`, `malaria`, `pneumonia_lrti`, `upper_respiratory_infection`, `urinary_tract_infection`), split by exact `feat_key` group into `422` train / `98` validation / `129` untouched held-out test (`0` cross-split feature leakage).
- **Overfitting Mitigation (`v1.2`):** Increasing `min_samples_leaf` to `10` (ensuring ~2+ distinct patients per leaf across the 6x-augmented training set) and bounding `max_depth=6` reduced 5-fold CV macro-F1 train-vs-val gap from `0.160` (`v1.1`) down to **`0.0552`** (`cv5_train_f1=0.7924` vs `cv5_val_f1=0.7372`, `cv5_train_acc=0.8389` vs `cv5_val_acc=0.7962`), while shrinking Dart code size nearly 3x.

## 4. Quantitative Held-Out Performance (`n=129`)
| Condition | Accuracy | Macro-F1 | Weighted-F1 | Top-3 Accuracy |
|---|---:|---:|---:|---:|
| Complete clinical symptoms (`test_clean.csv`) | `0.8217` | `0.7376` | `0.8138` | `0.9690` |
| Partial assessment — 35% unknown (`test_unknown35.csv`) | `0.6589` | `0.6220` | `0.6884` | `0.9302` |

## 5. Caveats & Limitations
- **Pediatric Fever Population:** Source patients are aged `2.1`–`131.0` months and `99.6%` febrile; adult or afebrile accuracy is unverified (general adult/pediatric ILI behavior is cross-checked separately in `ai/sanity_benchmarks.py` on `thai_influenza_plos.csv`).
- **No Lab Inputs:** Lab/imaging tests (`rdtmalaria`, `bsmalaria`, `urinecult`, `xray`) were excluded to match offline field constraints; overlapping febrile syndromes (`malaria` vs `urinary_tract_infection`) require RDT/clinical follow-up.
- **Uncalibrated Scores:** Output scores (`score_type: "uncalibrated_model_score"`) reflect relative ensemble vote fractions, not calibrated clinical probabilities.
