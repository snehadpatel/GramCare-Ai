# GramCare AI — External Dataset Sanity Benchmarks (Paper 2, Paper 3 & Thai ILI)

These benchmarks cross-check GramCare's modeling and community-detection pipelines on verified literature datasets.

## 1. Deliverable A Methodology Check — UCI Chronic Kidney Disease (Paper 2)

- **Dataset:** `data/uci_ckd/Chronic_Kidney_Disease/chronic_kidney_disease.arff` (`399` clinical rows, `250` CKD positive, `80` held-out test rows).

| Model | Held-Out Accuracy | Held-Out Macro-F1 | Dart Size (KB) |
|---|---:|---:|---:|
| `DecisionTree_d6` | 0.9750 | 0.9737 | 1.33 |
| `RandomForest_15_d8` | 1.0000 | 1.0000 | 27.00 |

## 2. General Outpatient Influenza/ILI Clinical Check — Thai PLOS Cohort (All Ages)

- **Dataset:** `data/who_clinical/thai_influenza_plos.csv` (`4569` raw encounters → `2171` deduplicated symptom+demographic profiles, `724` PCR-confirmed Flu positive, `435` held-out test rows).

| Model | Held-Out Accuracy | Held-Out Macro-F1 | Dart Size (KB) |
|---|---:|---:|---:|
| `DecisionTree_d6_balanced` | 0.6207 | 0.6013 | 7.59 |
| `RandomForest_20_d8_balanced` | 0.5885 | 0.5709 | 414.88 |

## 3. Deliverable B Anomaly Check — Italian Civil Protection COVID-19 Time-Series (Paper 3)

- **Dataset:** `data/italian_covid_ts/dpc-covid19-ita-regioni.csv` (`2020-02-24 to 2020-03-22 (1:250 case scaling)`, `21` regions, `204` scaled case units).
- **4-Week Trend (`2020-02-24` → `2020-03-22`):** `[4, 18, 57, 125]`
- **Flagged Hotspot Regions:** `['Lombardia', 'Emilia-Romagna', 'Piemonte', 'Veneto', 'Marche', 'Toscana']`
- **Low-Activity Unflagged Regions (sample):** `['Abruzzo', 'Basilicata', 'Calabria', 'Campania', 'Molise', 'P.A. Bolzano']`
