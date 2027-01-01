# GramCare AI — Authentic Dataset Inventory & Provenance

Per project requirements, synthetic/augmented Hugging Face data is **not** used. All data sources below come directly from **World Health Organization (WHO) public APIs** and **peer-reviewed, open-licensed clinical study repositories**.

## 1. Deliverable A — Primary Clinical Training & Evaluation Dataset

| Field | Value |
|---|---|
| **Dataset Name** | Fever Study Database — Outpatient Tanzanian Children (WHO-IMCI Clinical Cohort) |
| **Source URL** | https://zenodo.org/records/166713 |
| **DOI** | `10.5281/zenodo.166713` |
| **Direct File URL** | https://zenodo.org/api/records/166713/files/feverstudyanalnew.dta/content |
| **Local Path** | `data/who_clinical/feverstudyanalnew.dta` (`5.0 MB`) |
| **Owner / Institution** | Valérie D'Acremont et al., **Swiss Tropical and Public Health Institute (Swiss TPH)** & Ifakara Health Institute (published in *New England Journal of Medicine*, 2014, *Beyond Malaria — Causes of Fever in Outpatient Tanzanian Children*) |
| **Date Accessed** | `2027-01-01` |
| **License / Permissions** | **CC BY 4.0** (Creative Commons Attribution 4.0 International; open access) |
| **Data Origin** | Real, de-identified prospective outpatient clinical encounters (`1,005` patients, `749` recorded clinical/lab variables) collected under WHO IMCI clinical protocols. |
| **Scoped Subset** | `746` encounters spanning 5 primary-care condition categories (`641` unique rows after exact deduplication on `(target + 42 features)`): `upper_respiratory_infection` (`259`), `pneumonia_lrti` (`152`), `malaria` (`101`), `gastroenteritis` (`80`), `urinary_tract_infection` (`49`). |
| **Why Not Directly From who.int?** | WHO publishes country-level aggregate surveillance indicators and clinical guidelines (IMCI/ICD-11), not individual patient-level multi-disease symptom CSVs due to patient privacy regulations. This peer-reviewed Swiss TPH cohort is explicitly aligned to **WHO IMCI** clinical criteria (including WHO age-specific fast-breathing cutoffs). |

### Known Limitations of the Primary Clinical Dataset

1. **Pediatric Population Scope:** Patients are children aged `2.1` to `131.0` months (`~0.2–10.9` years). Adult presentations may differ.
2. **All-Febrile Cohort:** Nearly all patients presented with fever (`99.6%` positive), meaning the model separates conditions *among febrile outpatients* rather than afebrile visits.
3. **Symptom-Only Diagnostic Ceiling:** Laboratory tests (`rdtmalaria`, `bsmalaria`, `bloodcult`, `urinecult`, `xray`) are deliberately excluded so the mobile classifier relies solely on field-assessable symptoms, WHO IMCI signs, and basic demographics. Overlapping clinical syndromes (`malaria` vs `urinary_tract_infection` in young children) cannot be definitively resolved without point-of-care diagnostics — which is why the model outputs up to 3 *possible* conditions and abstains when uncertain.
4. **Excluded Low-Support Categories:** `typhoiddoc` (`33` cases), `otitis` (`25`), `skin` (`15`), `meningitis` (`2`), and `unknown` (`152`) were excluded from the 5 target classes due to small counts or absence of specific etiology.

---

## 2. Supplementary Peer-Reviewed Clinical Reference (Held in `data/who_clinical/`)

| Field | Value |
|---|---|
| **Dataset Name** | Clinical and Laboratory Predictors of Influenza Infection (Thai Outpatient ILI Cohort, 2009–2014) |
| **Source URL** | https://zenodo.org/records/4938859 |
| **DOI** | `10.5281/zenodo.4938859` |
| **Local Path** | `data/who_clinical/thai_influenza_plos.csv` (`506 KB`, `4,568` rows) |
| **License** | **CC0 1.0 Public Domain** |
| **Origin** | De-identified outpatient Influenza-Like Illness (ILI) clinical data published via PLOS ONE. Stored as a supplementary clinical reference (binary Flu PCR positive/negative rather than multi-disease). |

---

## 3. Official WHO Surveillance Reference (Deliverable B Context, `data/who_surveillance/`)

| Dataset | Official WHO Endpoint | License / Terms | Local File | Records |
|---|---|---|---|---|
| **WHO GHO Malaria Estimated Cases** (`MALARIA_EST_CASES`, `IND` & `TZA`) | `https://ghoapi.azureedge.net/api/MALARIA_EST_CASES` | WHO Open Data / CC BY-NC-SA 3.0 IGO (academic reference) | `data/who_surveillance/who_gho_malaria_cases.json` | `26` country-year records |
| **WHO GHO Measles Reported Cases** (`WHS3_62`, `IND` & `TZA`) | `https://ghoapi.azureedge.net/api/WHS3_62` | WHO Open Data / CC BY-NC-SA 3.0 IGO (academic reference) | `data/who_surveillance/who_gho_measles_cases.json` | `104` country-year records |

## 4. Paper 2 & Paper 3 Sanity Benchmarks (`data/uci_ckd/`, `data/italian_covid_ts/`)

To cross-check both modeling and anomaly-detection methods against the verified literature datasets named in `Documentation/DATASET_STRATEGY.md` §4 (`ai/sanity_benchmarks.py`, `ai/reports/external_benchmarks.md`):

- **UCI Chronic Kidney Disease** (`data/uci_ckd/Chronic_Kidney_Disease/chronic_kidney_disease.arff`, CC BY 4.0, `399` valid parsed clinical rows from Tamil Nadu, India): Paper 2 classifier sanity-check.
- **Italian Civil Protection COVID-19 Regional Time-Series** (`data/italian_covid_ts/dpc-covid19-ita-regioni.csv`, CC BY 4.0, `37,401` rows across `21` regions): Paper 3 spatio-temporal onset sanity-check.

---

## 5. Segregated Demo / Community Pattern Data

All demonstration records for Deliverable B (`data/demo/`, `ai/community_analysis/test_scenarios.json`, and `ai/community_analysis/expected_alerts.json`) are **100% synthetic DEMO / SIMULATED DATA**, generated independently and strictly segregated from Deliverable A training and held-out evaluation splits.
