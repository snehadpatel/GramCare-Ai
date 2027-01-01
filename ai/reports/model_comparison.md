# GramCare AI — Model Comparison & Selection Rationale

## 1. Validation & 5-Fold CV Generalization Comparison (All Candidates)

| Candidate | Family | CV5 Train F1 | CV5 Val F1 | CV5 F1 Gap | Val Clean Macro-F1 | Val 35%-Unk F1 | m2cgen Dart? | Dart Size (KB) |
|---|---|---:|---:|---:|---:|---:|:---:|---:|
| `BernoulliNB_baseline` | NaiveBayes | 0.7436 | 0.6423 | 0.1013 | 0.5900 | 0.2152 | No | — |
| `LogisticRegression_C02_balanced` | Linear | 0.7635 | 0.7003 | 0.0632 | 0.6593 | 0.4434 | Yes | 7.60 |
| `DecisionTree_d5_leaf12_balanced` | DecisionTree | 0.7624 | 0.7041 | 0.0582 | 0.6462 | 0.5520 | Yes | 3.99 |
| `DecisionTree_d6_leaf10_balanced` | DecisionTree | 0.7769 | 0.6961 | 0.0807 | 0.5808 | 0.4457 | Yes | 6.62 |
| `RandomForest_20_d5_leaf12_balanced` | RandomForest | 0.7799 | 0.7197 | 0.0602 | 0.6496 | 0.4841 | Yes | 69.69 |
| `RandomForest_20_d6_leaf10_balanced` | RandomForest | 0.7924 | 0.7372 | 0.0552 | 0.6552 | 0.5442 | Yes | 106.69 |
| `RandomForest_20_d6_leaf12_balanced` | RandomForest | 0.7860 | 0.7314 | 0.0546 | 0.6427 | 0.5182 | Yes | 99.86 |
| `RandomForest_25_d6_leaf10_ccp003` | RandomForest | 0.7844 | 0.7334 | 0.0510 | 0.6489 | 0.5413 | Yes | 71.59 |

## 2. Final Held-Out Test Comparison (Selected vs Baselines)

| Model | Test Clean Acc | Test Clean Macro-F1 | Test Top-3 Acc | Test 35%-Unknown Acc | Test 35%-Unknown Macro-F1 |
|---|---:|---:|---:|---:|---:|
| `RandomForest_20_d6_leaf10_balanced` | 0.8217 | 0.7376 | 0.9690 | 0.6589 | 0.6220 |
| `DecisionTree_d5_leaf12_balanced` | 0.7597 | 0.6495 | 0.9147 | 0.5736 | 0.4796 |
| `BernoulliNB_baseline` | 0.8372 | 0.7574 | 0.9690 | 0.3798 | 0.3192 |

## 3. Selection Rationale

- **Selected Model:** `RandomForest_20_d6_leaf10_balanced` (`RandomForestClassifier`).
- **Why not `BernoulliNB_baseline`?** `BernoulliNB` cannot be transpiled by `m2cgen` to Dart and degrades sharply when unknown/null features (`0.5`) are present.
- **Why not a single Decision Tree?** While ultra-compact (`7–19 KB`), a single tree has higher variance on small real clinical datasets (`n=415` train encounters).
- **Why `RandomForest_20_d6_leaf10_balanced` wins:** Combines class-balanced weighting for minority conditions (`malaria`, `urinary_tract_infection`), strong top-3 differential coverage, zero-dependency `m2cgen` Dart export (`106.69 KB` `< 1 MB`), and faithful leave-one-symptom-out explanations.
