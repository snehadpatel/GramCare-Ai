# GramCare AI — Dataset Audit Report

- **Dataset:** `data/who_clinical/feverstudyanalnew.dta` (DOI: `10.5281/zenodo.166713`, License: `CC BY 4.0`)
- **Raw Dimensions:** `1005` patient rows × `749` clinical/lab columns (`17` distinct `finaldiagcat1` labels)
- **Scoped Subset (5 Target Conditions):** `746` rows before dedup → `690` unique rows (`56` exact duplicates removed before splitting)
- **Cross-Class Label Collisions:** `5` identical 55-feature vectors appear under multiple conditions (grouped strictly by `feat_key` before splitting so zero collisions leak across train/val/test)
- **Within-Class 1-Feature Near-Duplicate Pairs:** `232` pairs
- **Age Range:** `2.14` to `131.02` months (pediatric outpatient cohort)

## Scoped Class Distribution (After Deduplication)

| Condition ID | Total | Train | Val | Held-Out Test |
|---|---:|---:|---:|---:|
| `gastroenteritis` | 82 | 54 | 12 | 16 |
| `malaria` | 103 | 67 | 15 | 21 |
| `pneumonia_lrti` | 158 | 102 | 24 | 32 |
| `upper_respiratory_infection` | 294 | 190 | 44 | 60 |
| `urinary_tract_infection` | 53 | 35 | 8 | 10 |

## Feature Missingness & Prevalence (Scoped Subset)

| Feature ID | Missing | Present Count | Present (%) |
|---|---:|---:|---:|
| `fever` | 0 | 743 | 99.60% |
| `fever_gt_3_days` | 0 | 73 | 9.79% |
| `high_fever_38_5c` | 0 | 331 | 44.37% |
| `very_high_fever_39_5c` | 0 | 83 | 11.13% |
| `difficulty_drinking` | 0 | 11 | 1.47% |
| `difficulty_eating` | 0 | 28 | 3.75% |
| `convulsions` | 0 | 13 | 1.74% |
| `headache` | 0 | 44 | 5.90% |
| `runny_nose` | 0 | 440 | 58.98% |
| `cough` | 0 | 434 | 58.18% |
| `cough_gt_3_days` | 0 | 122 | 16.35% |
| `sore_throat` | 0 | 4 | 0.54% |
| `chest_pain` | 0 | 2 | 0.27% |
| `breathing_difficulty` | 0 | 16 | 2.14% |
| `fast_breathing_who_imci` | 0 | 235 | 31.50% |
| `vomiting` | 0 | 199 | 26.68% |
| `diarrhea` | 0 | 91 | 12.20% |
| `abdominal_pain` | 0 | 130 | 17.43% |
| `back_pain` | 0 | 3 | 0.40% |
| `painful_urination` | 0 | 19 | 2.55% |
| `frequent_urination` | 0 | 24 | 3.22% |
| `skin_problem` | 0 | 47 | 6.30% |
| `ear_pain` | 0 | 12 | 1.61% |
| `ear_discharge` | 0 | 7 | 0.94% |
| `body_limb_ache` | 0 | 5 | 0.67% |
| `dehydration_signs` | 0 | 69 | 9.25% |
| `yellow_eyes` | 0 | 39 | 5.23% |
| `jaundice` | 0 | 28 | 3.75% |
| `palm_pallor` | 0 | 425 | 56.97% |
| `pale_nails` | 0 | 20 | 2.68% |
| `red_pharynx` | 0 | 8 | 1.07% |
| `enlarged_tonsils` | 0 | 12 | 1.61% |
| `skin_rash` | 0 | 50 | 6.70% |
| `chest_indrawing` | 0 | 25 | 3.35% |
| `nasal_flaring` | 0 | 20 | 2.68% |
| `grunting` | 0 | 5 | 0.67% |
| `wheezing` | 0 | 6 | 0.80% |
| `tachycardia` | 11 | 89 | 11.93% |
| `low_weight_sign` | 6 | 24 | 3.22% |
| `is_male` | 0 | 371 | 49.73% |
| `age_infant_under_1yr` | 0 | 247 | 33.11% |
| `age_child_1_to_3yr` | 0 | 345 | 46.25% |
| `spleen_enlarged` | 0 | 31 | 4.16% |
| `liver_enlarged` | 0 | 32 | 4.29% |
| `recent_travel` | 2 | 36 | 4.83% |
| `age_child_3_to_5yr` | 0 | 114 | 15.28% |
| `age_5plus_yr` | 0 | 40 | 5.36% |
| `fever_gt_5_days` | 12 | 11 | 1.47% |
| `very_fast_breathing` | 0 | 60 | 8.04% |
| `neck_lymph_nodes` | 0 | 21 | 2.82% |
| `vomiting_gt_1_day` | 4 | 57 | 7.64% |
| `chest_auscultation_abnormal` | 0 | 100 | 13.40% |
| `malaria_rdt_positive` | 0 | 105 | 14.08% |
| `urine_dipstick_leukocytes` | 283 | 101 | 13.54% |
| `urine_dipstick_nitrites` | 283 | 32 | 4.29% |
