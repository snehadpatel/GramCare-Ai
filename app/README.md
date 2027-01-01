# GramCare Mobile AI Integration (`app/`)

This directory holds the Flutter-ready offline symptom analysis module synced from `ai/dart/` and `ai/contracts/`:

- `lib/ai/gramcare_model_generated.dart` — Zero-dependency `m2cgen` Decision/Random Forest Dart scoring function (`337.44 KB`).
- `lib/ai/gramcare_symptom_classifier.dart` — Versioned `analyzeSymptoms(input)` wrapper handling validation, tri-state unknown encoding (`0.5`), abstention (`insufficient_information` / `uncertain`), and faithful leave-one-symptom-out explanations.
- `lib/ai/contracts/{features.json, conditions.json, model_manifest.json}` — Authoritative UI labels, synonyms, condition IDs, and model metadata.
- `test/offline_inference_test.dart` — Standalone zero-dependency offline inference test suite verifying classification, abstention, validation, and latency.

## Run Offline Inference Tests

```bash
dart analyze app/
dart run app/test/offline_inference_test.dart
```
