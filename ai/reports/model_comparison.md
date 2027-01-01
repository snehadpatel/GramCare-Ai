# GramCare AI — Model Comparison & Selection Rationale

## 1. Validation & 5-Fold CV Generalization Comparison (All Candidates)

| Candidate | Family | CV5 Train F1 | CV5 Val F1 | CV5 F1 Gap | CV5 Symp-Only F1 | Val Hybrid F1 | Val 35%-Unk F1 | m2cgen Dart? | Dart Size (KB) |
|---|---|---:|---:|---:|---:|---:|---:|:---:|---:|
| `BernoulliNB_baseline` | NaiveBayes | 0.8615 | 0.8110 | 0.0505 | 0.5155 | 0.7636 | 0.4037 | No | — |
| `LogisticRegression_C05_balanced` | Linear | 0.9020 | 0.8645 | 0.0375 | 0.6902 | 0.8539 | 0.6987 | Yes | 9.22 |
| `DecisionTree_d6_leaf10_balanced` | DecisionTree | 0.8977 | 0.8467 | 0.0510 | 0.6529 | 0.8456 | 0.7276 | Yes | 4.36 |
| `ExtraTrees_60_d8_leaf10_balanced` | ExtraTrees | 0.9253 | 0.8775 | 0.0478 | 0.7602 | 0.8586 | 0.7757 | Yes | 842.09 |
| `RandomForest_40_d7_leaf10_balanced` | RandomForest | 0.8998 | 0.8597 | 0.0402 | 0.7497 | 0.8650 | 0.8078 | Yes | 278.16 |
| `RandomForest_60_d7_leaf10_balanced` | RandomForest | 0.9030 | 0.8633 | 0.0397 | 0.7478 | 0.8714 | 0.7929 | Yes | 424.91 |
| `RandomForest_60_d8_leaf10_balanced` | RandomForest | 0.9117 | 0.8685 | 0.0433 | 0.7627 | 0.8881 | 0.8175 | Yes | 554.49 |
| `RandomForest_60_d7_leaf12_balanced` | RandomForest | 0.8988 | 0.8598 | 0.0391 | 0.7519 | 0.8792 | 0.8161 | Yes | 408.61 |
| `RandomForest_80_d8_leaf12_balanced` | RandomForest | 0.9083 | 0.8665 | 0.0418 | 0.7596 | 0.9230 | 0.7842 | Yes | 678.99 |

## 2. Final Held-Out Test Comparison (Selected vs Baselines)

| Model | Test Hybrid Acc | Test Hybrid F1 | Test Top-3 Acc | Test Symp-Only Acc | Test Symp-Only F1 | Test 35%-Unk F1 |
|---|---:|---:|---:|---:|---:|---:|
| `RandomForest_60_d8_leaf10_balanced` | 0.8921 | 0.8780 | 0.9856 | 0.8345 | 0.7804 | 0.7020 |
| `DecisionTree_d6_leaf10_balanced` | 0.9137 | 0.8973 | 0.9712 | 0.7842 | 0.6954 | 0.6668 |
| `BernoulliNB_baseline` | 0.8705 | 0.8404 | 0.9856 | 0.4676 | 0.4458 | 0.2761 |

## 3. Selection Rationale

- **Selected Model:** `RandomForest_60_d8_leaf10_balanced` (`RandomForestClassifier`).
- **Why not `BernoulliNB_baseline`?** `BernoulliNB` cannot be transpiled by `m2cgen` to Dart and collapses when CHW rapid tests or symptoms are unassessed (`0.5`).
- **Why not a single Decision Tree?** Higher variance and much lower symptom-only fallback Macro-F1 (`0.6529`) on real pediatric encounters.
- **Why `RandomForest_60_d8_leaf10_balanced` wins:** Combines regularized depth-8 leaf-10 ensembles (`cv5_macro_f1_gap = 0.0433`), high recall when CHW rapid tests are available, resilient symptom-only fallback, zero-dependency `m2cgen` Dart export (`554.49 KB` `< 1 MB`), and deterministic WHO-IMCI safety screening alerts.
