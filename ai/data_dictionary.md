# GramCare AI — Data Dictionary

Authoritative machine-readable contracts live in:
- `ai/contracts/features.json`
- `ai/contracts/conditions.json`
- `ai/contracts/model_manifest.json`

## 1. Feature Encoding & Unknown Policy

All 55 inputs follow the fixed index order `0..54` defined in `ai/contracts/features.json`:

| External Input Value (JSON / Dart) | Meaning | Internal Model Value | Notes |
|---|---|---|---|
| `0` / `false` | Confirmed absent | `0.0` | Health worker explicitly recorded symptom/sign as absent |
| `1` / `true` | Confirmed present | `1.0` | Health worker explicitly recorded symptom/sign as present |
| `null` / omitted | Not assessed / unknown | `0.5` | **Never silently treated as `0` (absent)** |

### WHO IMCI Derived Field Definitions
- `fast_breathing_who_imci` (index `14`): `1` if respiratory rate meets WHO IMCI fast-breathing cutoff (`>= 50` breaths/min for age `< 12` months; `>= 40` for `12–59` months; `>= 30` for `>= 60` months), else `0` (`null` if respiratory rate not measured).
- `high_fever_38_5c` (index `2`): `1` if measured axillary temperature `>= 38.5 °C`.
- `very_high_fever_39_5c` (index `3`): `1` if measured axillary temperature `>= 39.5 °C`.

### Abstention / Low-Information Policy
1. `insufficient_information`: Returned if `< 3` features were assessed (`!= null`) OR `0` features are marked present (`1`).
2. `uncertain`: Returned if the top model score is `< 0.38`, OR if top score `< 0.45` and `(top_1 - top_2) < 0.05`.
3. `ok`: Otherwise returns up to 3 ranked conditions with `score >= 0.05`, `score_type = "uncalibrated_model_score"`, and faithful `contributing_symptoms`.

## 2. Feature Manifest (Index `0..54`)

| Index | `feature_id` | Source Column / Derivation | Display Label | Category |
|---|---|---|---|---|
| 0 | `fever` | `fever` | Fever | systemic |
| 1 | `fever_gt_3_days` | `fevermore3d` | Fever > 3 Days | systemic |
| 2 | `high_fever_38_5c` | `tempa >= 38.5` | High Fever (>= 38.5°C) | systemic |
| 3 | `very_high_fever_39_5c` | `tempa >= 39.5` | Very High Fever (>= 39.5°C) | systemic |
| 4 | `difficulty_drinking` | `diffdrink` | Difficulty Drinking | danger_sign |
| 5 | `difficulty_eating` | `diffeat` | Difficulty Eating / Loss of Appetite | systemic |
| 6 | `convulsions` | `convul` | Convulsions / Seizures | danger_sign |
| 7 | `headache` | `headache` | Headache | systemic |
| 8 | `runny_nose` | `runnose` | Runny Nose / Coryza | respiratory |
| 9 | `cough` | `cough` | Cough | respiratory |
| 10 | `cough_gt_3_days` | `coughmore3d` | Cough > 3 Days | respiratory |
| 11 | `sore_throat` | `throatpai` | Sore Throat | respiratory |
| 12 | `chest_pain` | `chestpain` | Chest Pain | respiratory |
| 13 | `breathing_difficulty` | `breath` | Breathing Difficulty | respiratory |
| 14 | `fast_breathing_who_imci` | `resprate` + `age` (WHO IMCI) | Fast Breathing (WHO IMCI) | respiratory |
| 15 | `vomiting` | `vomiting` | Vomiting | gastrointestinal |
| 16 | `diarrhea` | `diarrhea` | Diarrhea | gastrointestinal |
| 17 | `abdominal_pain` | `abdopain` | Abdominal Pain | gastrointestinal |
| 18 | `back_pain` | `backpain` | Back / Flank Pain | urinary |
| 19 | `painful_urination` | `urinepain` | Painful Urination | urinary |
| 20 | `frequent_urination` | `urinefreq` | Frequent Urination | urinary |
| 21 | `skin_problem` | `skinprob` | Skin Problem / Lesion | dermatological |
| 22 | `ear_pain` | `earpain` | Ear Pain | ent |
| 23 | `ear_discharge` | `eardis` | Ear Discharge | ent |
| 24 | `body_limb_ache` | `limbpain` | Body / Limb Ache | systemic |
| 25 | `dehydration_signs` | `dehydrat` | Signs of Dehydration | gastrointestinal |
| 26 | `yellow_eyes` | `yellowconj` | Yellow Eyes (Conjunctiva) | systemic |
| 27 | `jaundice` | `jaundice` | Jaundice | systemic |
| 28 | `palm_pallor` | `palmpallor` | Palmar Pallor (Anemia Sign) | systemic |
| 29 | `pale_nails` | `palenails` | Pale Nail Beds | systemic |
| 30 | `red_pharynx` | `redpharynx` | Red / Inflamed Throat | respiratory |
| 31 | `enlarged_tonsils` | `tonsilsbig` | Swollen Tonsils | respiratory |
| 32 | `skin_rash` | `rashother` | Skin Rash | dermatological |
| 33 | `chest_indrawing` | `chestindra` | Lower Chest Wall Indrawing | danger_sign |
| 34 | `nasal_flaring` | `noseflap` | Nasal Flaring | danger_sign |
| 35 | `grunting` | `grunting` | Grunting | danger_sign |
| 36 | `wheezing` | `wheezing` | Wheezing | respiratory |
| 37 | `tachycardia` | `tachycardia` | Elevated Heart Rate (Tachycardia) | systemic |
| 38 | `low_weight_sign` | `weightlow` | Low Weight / Underweight | systemic |
| 39 | `is_male` | `sex == 'M'` | Sex: Male | demographics |
| 40 | `age_infant_under_1yr` | `age < 12 mo` | Age: Infant (< 1 Year) | demographics |
| 41 | `age_child_1_to_3yr` | `12 <= age < 36 mo` | Age: Young Child (1–3 Years) | demographics |
| 42 | `spleen_enlarged` | `spleenbig` | Enlarged Spleen (Splenomegaly) | physical_exam |
| 43 | `liver_enlarged` | `liverbig` | Enlarged Liver (Hepatomegaly) | physical_exam |
| 44 | `recent_travel` | `travel` | Recent Travel History | history |
| 45 | `age_child_3_to_5yr` | `36 <= age < 60 mo` | Age: Preschool Child (3–5 Years) | demographics |
| 46 | `age_5plus_yr` | `age >= 60 mo` | Age: Older Child (>= 5 Years) | demographics |
| 47 | `fever_gt_5_days` | `feverd > 5` | Prolonged Fever (> 5 Days) | systemic |
| 48 | `very_fast_breathing` | `veryfastbreath` | Very Fast Breathing (Severe Tachypnea) | danger_sign |
| 49 | `neck_lymph_nodes` | `lymphneck` | Swollen Neck Lymph Nodes | physical_exam |
| 50 | `vomiting_gt_1_day` | `vomitingd > 1` | Persistent Vomiting (> 1 Day) | gastrointestinal |
| 51 | `chest_auscultation_abnormal` | `chestausc01` | Abnormal Chest Auscultation (Crackles/Rhonchi) | point_of_care_exam |
| 52 | `malaria_rdt_positive` | `rdtmalaria == 'P'` | Malaria Rapid Diagnostic Test (RDT Positive) | point_of_care_test |
| 53 | `urine_dipstick_leukocytes` | `urineleuco == 'P'` | Urine Dipstick: Leukocyte Esterase Positive | point_of_care_test |
| 54 | `urine_dipstick_nitrites` | `urinenitri == 'P'` | Urine Dipstick: Nitrites Positive | point_of_care_test |

## 3. Target Condition Mapping (Class Index `0..4`)

| Class Index | `condition_id` | Display Label | Syndrome Group |
|---|---|---|---|
| 0 | `gastroenteritis` | Acute Gastroenteritis | `gastrointestinal_infection` |
| 1 | `malaria` | Malaria (Suspected Febrile Illness) | `vector_borne_febrile` |
| 2 | `pneumonia_lrti` | Pneumonia / Lower Respiratory Infection | `respiratory_infection` |
| 3 | `upper_respiratory_infection` | Upper Respiratory Tract Infection (URTI) | `respiratory_infection` |
| 4 | `urinary_tract_infection` | Urinary Tract Infection (UTI) | `urinary_infection` |
