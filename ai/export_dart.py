"""Export the selected GramCare scikit-learn classifier to native Dart via m2cgen."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import m2cgen as m2c
import pandas as pd

from inference import analyze_symptoms, load_model_bundle
from preprocessing import DEFAULT_PREPARED_DIR

AI_DIR = Path(__file__).resolve().parent
DART_DIR = AI_DIR / "dart"
TESTS_DIR = AI_DIR / "tests"


def _dart_string(val: str) -> str:
    """Escape a Python string for safe single-quoted Dart literal."""
    escaped = val.replace("\\", "\\\\").replace("'", "\\'").replace("$", "\\$")
    return f"'{escaped}'"


def _build_dart_wrapper(
    features_contract: dict[str, Any],
    conditions_contract: dict[str, Any],
    manifest: dict[str, Any],
) -> str:
    """Generate the null-safe Dart wrapper around m2cgen's score() function."""
    features = features_contract["features"]
    conditions = sorted(conditions_contract["conditions"], key=lambda c: c["class_index"])
    policy = features_contract["abstention_policy"]

    feature_ids_dart = ",\n    ".join(_dart_string(f["feature_id"]) for f in features)
    feature_labels_dart = ",\n    ".join(_dart_string(f["display_label"]) for f in features)
    poc_ids = features_contract.get("optional_poc_feature_ids", [])
    danger_ids = features_contract.get("danger_sign_feature_ids", [])
    poc_ids_dart = ",\n    ".join(_dart_string(fid) for fid in poc_ids)
    danger_ids_dart = ",\n    ".join(_dart_string(fid) for fid in danger_ids)
    cond_entries_dart = ",\n    ".join(
        "{'condition_id': "
        + _dart_string(c["condition_id"])
        + ", 'label': "
        + _dart_string(c["label"])
        + ", 'syndrome_group': "
        + _dart_string(c["syndrome_group"])
        + "}"
        for c in conditions
    )

    return f"""// GENERATED / MAINTAINED BY ai/export_dart.py — DO NOT EDIT MANUALLY.
// Offline, zero-dependency Dart inference wrapper for GramCare symptom classification.

import 'gramcare_model_generated.dart';

class GramCareSymptomClassifier {{
  static const String schemaVersion = {_dart_string(features_contract["schema_version"])};
  static const String modelVersion = {_dart_string(manifest["model_version"])};
  static const int featureCount = {len(features)};
  static const int minAssessedSymptoms = {int(policy["min_assessed_symptoms"])};
  static const int minPresentSymptoms = {int(policy["min_present_symptoms"])};
  static const double minTopScore = {float(policy["min_top_score"])};
  static const double lowScoreCeiling = {float(policy["low_score_ceiling"])};
  static const double minMarginWhenLowScore = {float(policy["min_margin_when_low_score"])};
  static const int maxReturnedConditions = {int(manifest.get("max_returned_conditions", 3))};
  static const double minReturnedScore = {float(manifest.get("min_returned_score", 0.05))};

  static const String noticeOk =
      'AI-assisted possible conditions only; not a medical diagnosis.';
  static const String noticeAbstain =
      'AI-assisted possible conditions only; not a medical diagnosis. Human assessment required due to insufficient or uncertain symptom information.';

  static const List<String> featureIds = <String>[
    {feature_ids_dart},
  ];

  static const List<String> featureLabels = <String>[
    {feature_labels_dart},
  ];

  static const List<String> optionalPocFeatureIds = <String>[
    {poc_ids_dart},
  ];

  static const List<String> dangerSignFeatureIds = <String>[
    {danger_ids_dart},
  ];

  static final Map<String, int> _featureIndexMap = <String, int>{{
    for (int i = 0; i < featureIds.length; i++) featureIds[i]: i,
  }};

  static const List<Map<String, String>> conditions = <Map<String, String>>[
    {cond_entries_dart},
  ];

  static double _normalizeValue(dynamic val, String featureId) {{
    if (val == null) return 0.5;
    if (val is bool) return val ? 1.0 : 0.0;
    if (val is num) {{
      final d = val.toDouble();
      if (d == 0.0) return 0.0;
      if (d == 1.0) return 1.0;
    }}
    throw ArgumentError(
      "Unsupported value '$val' for symptom '$featureId'. Expected 0, 1, bool, or null.",
    );
  }}

  static double _round6(double x) =>
      double.parse(x.toStringAsFixed(6));

  static int _compareDescTieBreak(double aScore, int aIdx, double bScore, int bIdx) {{
    final aRounded = double.parse(aScore.toStringAsFixed(12));
    final bRounded = double.parse(bScore.toStringAsFixed(12));
    if (bRounded != aRounded) {{
      return bRounded.compareTo(aRounded);
    }}
    return aIdx.compareTo(bIdx);
  }}

  static Map<String, dynamic> analyzeSymptoms(Map<String, dynamic> payload) {{
    final incomingSchema = payload['schema_version'];
    if (incomingSchema != schemaVersion) {{
      throw ArgumentError(
        "Unsupported or missing schema_version: '$incomingSchema' (expected '$schemaVersion').",
      );
    }}
    if (!payload.containsKey('symptoms')) {{
      throw ArgumentError("Missing required 'symptoms' field.");
    }}

    final dynamic rawSymptoms = payload['symptoms'];
    final List<double> encoded = List<double>.filled(featureCount, 0.5);
    final List<String> presentIds = <String>[];
    int assessedCount = 0;

    if (rawSymptoms is Map) {{
      for (final dynamic k in rawSymptoms.keys) {{
        if (k is! String || !_featureIndexMap.containsKey(k)) {{
          throw ArgumentError("Unsupported symptom key(s): ['$k']");
        }}
      }}
      for (int i = 0; i < featureCount; i++) {{
        final String fid = featureIds[i];
        final double val = _normalizeValue(rawSymptoms[fid], fid);
        encoded[i] = val;
        if (val != 0.5) assessedCount++;
        if (val == 1.0) presentIds.add(fid);
      }}
    }} else if (rawSymptoms is List) {{
      if (rawSymptoms.length != featureCount) {{
        throw ArgumentError(
          'Expected symptom vector of length $featureCount, got ${{rawSymptoms.length}}.',
        );
      }}
      for (int i = 0; i < featureCount; i++) {{
        final String fid = featureIds[i];
        final double val = _normalizeValue(rawSymptoms[i], fid);
        encoded[i] = val;
        if (val != 0.5) assessedCount++;
        if (val == 1.0) presentIds.add(fid);
      }}
    }} else {{
      throw ArgumentError(
        "'symptoms' must be either a key-value Map or a fixed-order List.",
      );
    }}

    final int presentCount = presentIds.length;
    if (assessedCount < minAssessedSymptoms || presentCount < minPresentSymptoms) {{
      final Map<String, dynamic> safety = _buildSafetyAssessment(encoded, null);
      return <String, dynamic>{{
        'schema_version': schemaVersion,
        'model_version': modelVersion,
        'status': 'insufficient_information',
        'possible_conditions': <Map<String, dynamic>>[],
        'contributing_symptoms': presentIds,
        'contributing_symptom_details': <Map<String, dynamic>>[],
        'score_type': 'uncalibrated_model_score',
        'assessed_symptom_count': assessedCount,
        'present_symptom_count': presentCount,
        'assessment_mode': safety['assessment_mode'],
        'danger_sign_alert': safety['danger_sign_alert'],
        'danger_signs_detected': safety['danger_signs_detected'],
        'recommended_field_checks': safety['recommended_field_checks'],
        'notice': noticeAbstain,
      }};
    }}

    final List<double> probs = score(encoded);
    final List<int> rankedIndices = List<int>.generate(probs.length, (i) => i);
    rankedIndices.sort((a, b) => _compareDescTieBreak(probs[a], a, probs[b], b));

    final int topIdx = rankedIndices[0];
    final double topScore = probs[topIdx];
    final double secondScore = rankedIndices.length > 1 ? probs[rankedIndices[1]] : 0.0;
    final double margin = topScore - secondScore;

    final bool isUncertain = topScore < minTopScore ||
        (topScore < lowScoreCeiling && margin < minMarginWhenLowScore);
    final String status = isUncertain ? 'uncertain' : 'ok';

    List<int> selectedIndices = rankedIndices
        .where((idx) => probs[idx] >= minReturnedScore)
        .take(maxReturnedConditions)
        .toList();
    if (selectedIndices.isEmpty) {{
      selectedIndices = <int>[topIdx];
    }}

    final List<Map<String, dynamic>> possibleConditions = selectedIndices.map((idx) {{
      final cond = conditions[idx];
      return <String, dynamic>{{
        'condition_id': cond['condition_id'],
        'label': cond['label'],
        'syndrome_group': cond['syndrome_group'],
        'score': _round6(probs[idx]),
      }};
    }}).toList();

    final List<Map<String, dynamic>> contribDetails = _computeContributingSymptoms(
      encoded: encoded,
      topClassIndex: topIdx,
      topProb: topScore,
    );
    final Map<String, dynamic> safety = _buildSafetyAssessment(encoded, probs);

    return <String, dynamic>{{
      'schema_version': schemaVersion,
      'model_version': modelVersion,
      'status': status,
      'possible_conditions': possibleConditions,
      'contributing_symptoms':
          contribDetails.map((c) => c['feature_id'] as String).toList(),
      'contributing_symptom_details': contribDetails,
      'score_type': 'uncalibrated_model_score',
      'assessed_symptom_count': assessedCount,
      'present_symptom_count': presentCount,
      'assessment_mode': safety['assessment_mode'],
      'danger_sign_alert': safety['danger_sign_alert'],
      'danger_signs_detected': safety['danger_signs_detected'],
      'recommended_field_checks': safety['recommended_field_checks'],
      'notice': isUncertain ? noticeAbstain : noticeOk,
    }};
  }}

  static double _valAt(List<double> encoded, String fid) {{
    final int? idx = _featureIndexMap[fid];
    return idx != null ? encoded[idx] : 0.5;
  }}

  static Map<String, dynamic> _buildSafetyAssessment(
    List<double> encoded,
    List<double>? probs,
  ) {{
    final bool hasPoc = optionalPocFeatureIds.any(
      (fid) => _featureIndexMap.containsKey(fid) && encoded[_featureIndexMap[fid]!] != 0.5,
    );
    final String assessmentMode = hasPoc ? 'hybrid_with_poc_tests' : 'symptom_only';

    final List<String> dangerSignsDetected = dangerSignFeatureIds
        .where((fid) => _featureIndexMap.containsKey(fid) && encoded[_featureIndexMap[fid]!] == 1.0)
        .toList();
    final bool dangerSignAlert = dangerSignsDetected.isNotEmpty;

    final List<String> checks = <String>[];
    if (dangerSignAlert) {{
      checks.add(
        'URGENT: WHO-IMCI danger sign detected — prioritize immediate PHC or hospital referral.',
      );
    }}

    if (probs == null) {{
      checks.add(
        'Assess at least 3 clinical symptoms/signs before automated triage scoring.',
      );
    }} else {{
      final Map<String, double> condScores = <String, double>{{
        for (int i = 0; i < conditions.length; i++)
          conditions[i]['condition_id']!: probs[i],
      }};

      if (_valAt(encoded, 'malaria_rdt_positive') == 0.5 &&
          ((condScores['malaria'] ?? 0.0) >= 0.18 ||
              (_valAt(encoded, 'fever') == 1.0 &&
                  _valAt(encoded, 'cough') != 1.0 &&
                  _valAt(encoded, 'runny_nose') != 1.0))) {{
        checks.add(
          'Perform Malaria Rapid Diagnostic Test (RDT) — symptoms alone cannot safely rule out malaria.',
        );
      }}
      if (_valAt(encoded, 'urine_dipstick_leukocytes') == 0.5 &&
          _valAt(encoded, 'urine_dipstick_nitrites') == 0.5 &&
          ((condScores['urinary_tract_infection'] ?? 0.0) >= 0.18 ||
              _valAt(encoded, 'painful_urination') == 1.0 ||
              _valAt(encoded, 'frequent_urination') == 1.0 ||
              _valAt(encoded, 'back_pain') == 1.0)) {{
        checks.add(
          'Perform Urine Dipstick (leukocyte esterase / nitrites) or refer for urinalysis.',
        );
      }}
      if (_valAt(encoded, 'cough') == 1.0 &&
          (_valAt(encoded, 'fast_breathing_who_imci') == 0.5 ||
              (condScores['pneumonia_lrti'] ?? 0.0) >= 0.20)) {{
        checks.add(
          'Count 60-second respiratory rate per WHO-IMCI age threshold and inspect for chest indrawing.',
        );
      }}
      if (_valAt(encoded, 'diarrhea') == 1.0 ||
          _valAt(encoded, 'vomiting') == 1.0 ||
          _valAt(encoded, 'dehydration_signs') == 1.0) {{
        checks.add(
          'Assess hydration status (skin pinch, sunken eyes, fluid intake) and initiate ORS if appropriate.',
        );
      }}
    }}

    return <String, dynamic>{{
      'assessment_mode': assessmentMode,
      'danger_sign_alert': dangerSignAlert,
      'danger_signs_detected': dangerSignsDetected,
      'recommended_field_checks': checks,
    }};
  }}

  static List<Map<String, dynamic>> _computeContributingSymptoms({{
    required List<double> encoded,
    required int topClassIndex,
    required double topProb,
    int maxItems = 5,
  }}) {{
    final List<int> presentIndices = <int>[];
    for (int i = 0; i < encoded.length; i++) {{
      if (encoded[i] == 1.0) presentIndices.add(i);
    }}
    if (presentIndices.isEmpty) return <Map<String, dynamic>>[];

    List<MapEntry<int, double>> measure(double maskValue) {{
      final List<MapEntry<int, double>> out = <MapEntry<int, double>>[];
      for (final int featIdx in presentIndices) {{
        final List<double> perturbed = List<double>.from(encoded);
        perturbed[featIdx] = maskValue;
        final double pertProb = score(perturbed)[topClassIndex];
        out.add(MapEntry<int, double>(featIdx, topProb - pertProb));
      }}
      return out;
    }}

    List<MapEntry<int, double>> positive =
        measure(0.5).where((e) => e.value > 0.001).toList();
    if (positive.isEmpty) {{
      positive = measure(0.0).where((e) => e.value > 0.001).toList();
    }}

    List<MapEntry<int, double>> chosen;
    if (positive.isNotEmpty) {{
      positive.sort((a, b) => _compareDescTieBreak(a.value, a.key, b.value, b.key));
      chosen = positive.take(maxItems).toList();
    }} else {{
      chosen = presentIndices
          .take(maxItems)
          .map((idx) => MapEntry<int, double>(idx, 0.0))
          .toList();
    }}

    return chosen
        .map((e) => <String, dynamic>{{
              'feature_id': featureIds[e.key],
              'label': featureLabels[e.key],
              'marginal_score_delta': _round6(e.value),
            }})
        .toList();
  }}
}}

/// Top-level convenience entrypoint matching integration contract.
Map<String, dynamic> analyzeSymptoms(Map<String, dynamic> input) =>
    GramCareSymptomClassifier.analyzeSymptoms(input);
"""


def _build_golden_vectors(
    model: Any,
    features_contract: dict[str, Any],
    conditions_contract: dict[str, Any],
    manifest: dict[str, Any],
    prepared_dir: Path,
) -> list[dict[str, Any]]:
    """Build deterministic golden test vectors across all 8 conditions + edge/abstention cases."""
    feature_ids = [f["feature_id"] for f in features_contract["features"]]
    test_clean_df = pd.read_csv(prepared_dir / "test_clean.csv")
    test_unk_df = pd.read_csv(prepared_dir / "test_unknown35.csv")

    vectors: list[dict[str, Any]] = []

    # 3 held-out clean samples per condition (24 vectors)
    for cond in sorted(conditions_contract["conditions"], key=lambda c: c["class_index"]):
        c_rows = test_clean_df[test_clean_df["class_index"] == cond["class_index"]].head(3)
        for offset, (_, row) in enumerate(c_rows.iterrows()):
            syms = {fid: int(row[fid]) for fid in feature_ids}
            payload = {"schema_version": "1.0", "symptoms": syms}
            expected = analyze_symptoms(payload, model, features_contract, conditions_contract, manifest)
            vectors.append(
                {
                    "vector_id": f"clean_{cond['condition_id']}_{offset + 1}",
                    "description": f"Held-out clean sample for {cond['label']}",
                    "input": payload,
                    "expected_valid": True,
                    "expected_output": expected,
                }
            )

    # 8 partially-assessed vectors (with null/unknown values) from test_unknown35.csv
    for idx in range(min(8, len(test_unk_df))):
        row = test_unk_df.iloc[idx]
        syms_unk = {}
        for fid in feature_ids:
            v = float(row[fid])
            syms_unk[fid] = None if v == 0.5 else int(v)
        payload = {"schema_version": "1.0", "symptoms": syms_unk}
        expected = analyze_symptoms(payload, model, features_contract, conditions_contract, manifest)
        vectors.append(
            {
                "vector_id": f"partial_unknown_{idx + 1}",
                "description": "Held-out partially assessed encounter (contains null/unknown symptoms)",
                "input": payload,
                "expected_valid": True,
                "expected_output": expected,
            }
        )

    # Sparse/map-based mobile UI style inputs, abstention, and uncertainty cases
    edge_cases = [
        (
            "sparse_map_gastroenteritis",
            "Minimal mobile form entry for gastroenteritis",
            {
                "schema_version": "1.0",
                "symptoms": {
                    "fever": 1,
                    "vomiting": 1,
                    "diarrhea": 1,
                    "dehydration_signs": 1,
                    "abdominal_pain": 1,
                    "cough": 0,
                    "fast_breathing_who_imci": 0,
                },
            },
        ),
        (
            "sparse_map_pneumonia",
            "Minimal mobile form entry for WHO-IMCI pneumonia",
            {
                "schema_version": "1.0",
                "symptoms": {
                    "fever": 1,
                    "cough": 1,
                    "breathing_difficulty": 1,
                    "fast_breathing_who_imci": 1,
                    "chest_indrawing": 1,
                    "diarrhea": 0,
                },
            },
        ),
        (
            "sparse_map_uti",
            "Minimal urinary encounter",
            {
                "schema_version": "1.0",
                "symptoms": {
                    "fever": 1,
                    "painful_urination": 1,
                    "frequent_urination": 1,
                    "back_pain": 1,
                    "cough": 0,
                    "diarrhea": 0,
                },
            },
        ),
        (
            "sparse_hybrid_malaria_rdt",
            "CHW hybrid assessment with positive Malaria RDT",
            {
                "schema_version": "1.0",
                "symptoms": {
                    "fever": 1,
                    "high_fever_38_5c": 1,
                    "malaria_rdt_positive": 1,
                    "cough": 0,
                    "runny_nose": 0,
                },
            },
        ),
        (
            "sparse_hybrid_uti_dipstick",
            "CHW hybrid assessment with positive urine leukocytes & nitrites",
            {
                "schema_version": "1.0",
                "symptoms": {
                    "fever": 1,
                    "urine_dipstick_leukocytes": 1,
                    "urine_dipstick_nitrites": 1,
                    "malaria_rdt_positive": 0,
                    "cough": 0,
                },
            },
        ),
        (
            "abstain_insufficient_two_symptoms",
            "Only 2 symptoms assessed -> insufficient_information",
            {"schema_version": "1.0", "symptoms": {"fever": 1, "cough": 1}},
        ),
        (
            "abstain_all_absent",
            "All symptoms explicitly 0 -> insufficient_information",
            {"schema_version": "1.0", "symptoms": [0] * len(feature_ids)},
        ),
        (
            "uncertain_single_nonspecific_fever",
            "Single non-specific fever with minimal info -> uncertain",
            {
                "schema_version": "1.0",
                "symptoms": {
                    "fever": 1,
                    "cough": 0,
                    "diarrhea": 0,
                    "skin_rash": 0,
                },
            },
        ),
    ]
    for vid, desc, payload in edge_cases:
        expected = analyze_symptoms(payload, model, features_contract, conditions_contract, manifest)
        vectors.append(
            {
                "vector_id": vid,
                "description": desc,
                "input": payload,
                "expected_valid": True,
                "expected_output": expected,
            }
        )

    # Invalid inputs (must raise ArgumentError / ValueError in both Dart and Python)
    invalid_cases = [
        ("invalid_missing_schema", "Missing schema_version", {"symptoms": {"fever": 1}}),
        ("invalid_unknown_symptom", "Unknown symptom key", {"schema_version": "1.0", "symptoms": {"made_up_symptom": 1}}),
        ("invalid_wrong_list_len", "Wrong fixed vector length", {"schema_version": "1.0", "symptoms": [1, 0, 1]}),
        ("invalid_bad_value", "Unsupported symptom value 2", {"schema_version": "1.0", "symptoms": {"fever": 2}}),
    ]
    for vid, desc, payload in invalid_cases:
        vectors.append(
            {
                "vector_id": vid,
                "description": desc,
                "input": payload,
                "expected_valid": False,
                "expected_output": None,
            }
        )

    return vectors


def export_all(
    prepared_dir: Path = DEFAULT_PREPARED_DIR,
    dart_dir: Path = DART_DIR,
    tests_dir: Path = TESTS_DIR,
) -> dict[str, Any]:
    """Export Dart model, wrapper, parity/benchmark runners, and golden test vectors."""
    dart_dir.mkdir(parents=True, exist_ok=True)
    tests_dir.mkdir(parents=True, exist_ok=True)

    model, features_contract, conditions_contract, manifest = load_model_bundle()

    # Export m2cgen Dart model
    generated_dart = m2c.export_to_dart(model)
    gen_path = dart_dir / "gramcare_model_generated.dart"
    gen_path.write_text(generated_dart, encoding="utf-8")

    wrapper_dart = _build_dart_wrapper(features_contract, conditions_contract, manifest)
    wrapper_path = dart_dir / "gramcare_symptom_classifier.dart"
    wrapper_path.write_text(wrapper_dart, encoding="utf-8")

    # Golden test vectors
    vectors = _build_golden_vectors(model, features_contract, conditions_contract, manifest, prepared_dir)
    golden_path = tests_dir / "golden_test_vectors.json"
    golden_path.write_text(json.dumps(vectors, indent=2), encoding="utf-8")

    # CLI parity & latency runner in Dart (uses dart:io and dart:convert, zero external packages)
    parity_runner = """import 'dart:convert';
import 'dart:io';
import 'gramcare_symptom_classifier.dart';

void main(List<String> args) {
  final String vectorsPath = args.isNotEmpty ? args[0] : '../tests/golden_test_vectors.json';
  final List<dynamic> vectors = jsonDecode(File(vectorsPath).readAsStringSync()) as List<dynamic>;

  final List<Map<String, dynamic>> results = <Map<String, dynamic>>[];
  final Stopwatch sw = Stopwatch()..start();
  int validRuns = 0;

  for (final dynamic item in vectors) {
    final Map<String, dynamic> vec = item as Map<String, dynamic>;
    final String id = vec['vector_id'] as String;
    final Map<String, dynamic> input = vec['input'] as Map<String, dynamic>;
    try {
      final Map<String, dynamic> out = analyzeSymptoms(input);
      validRuns++;
      results.add(<String, dynamic>{
        'vector_id': id,
        'ok': true,
        'output': out,
      });
    } catch (e) {
      results.add(<String, dynamic>{
        'vector_id': id,
        'ok': false,
        'error': e.toString(),
      });
    }
  }
  sw.stop();

  // Warm latency benchmark (1000 iterations on first valid vector)
  final Map<String, dynamic> firstValidInput =
      (vectors.first as Map<String, dynamic>)['input'] as Map<String, dynamic>;
  final Stopwatch warmSw = Stopwatch()..start();
  const int benchIters = 1000;
  for (int i = 0; i < benchIters; i++) {
    analyzeSymptoms(firstValidInput);
  }
  warmSw.stop();

  final Map<String, dynamic> payload = <String, dynamic>{
    'total_vectors': vectors.length,
    'valid_runs': validRuns,
    'total_golden_ms': sw.elapsedMicroseconds / 1000.0,
    'warm_avg_ms_per_inference': (warmSw.elapsedMicroseconds / 1000.0) / benchIters,
    'results': results,
  };
  stdout.writeln(jsonEncode(payload));
}
"""
    (dart_dir / "parity_runner.dart").write_text(parity_runner, encoding="utf-8")

    return {
        "generated_model_path": str(gen_path),
        "generated_model_kb": round(gen_path.stat().st_size / 1024.0, 2),
        "wrapper_path": str(wrapper_path),
        "wrapper_kb": round(wrapper_path.stat().st_size / 1024.0, 2),
        "golden_vectors_count": len(vectors),
        "golden_vectors_path": str(golden_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Export GramCare model to Dart and generate golden vectors.")
    parser.add_argument("--prepared-dir", type=Path, default=DEFAULT_PREPARED_DIR)
    parser.add_argument("--dart-dir", type=Path, default=DART_DIR)
    parser.add_argument("--tests-dir", type=Path, default=TESTS_DIR)
    args = parser.parse_args()

    out = export_all(prepared_dir=args.prepared_dir, dart_dir=args.dart_dir, tests_dir=args.tests_dir)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
