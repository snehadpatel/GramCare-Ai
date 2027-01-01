// GENERATED / MAINTAINED BY ai/export_dart.py — DO NOT EDIT MANUALLY.
// Offline, zero-dependency Dart inference wrapper for GramCare symptom classification.

import 'gramcare_model_generated.dart';

class GramCareSymptomClassifier {
  static const String schemaVersion = '1.0';
  static const String modelVersion = 'gramcare-symptoms-v1.2';
  static const int featureCount = 45;
  static const int minAssessedSymptoms = 3;
  static const int minPresentSymptoms = 1;
  static const double minTopScore = 0.38;
  static const double lowScoreCeiling = 0.45;
  static const double minMarginWhenLowScore = 0.05;
  static const int maxReturnedConditions = 3;
  static const double minReturnedScore = 0.05;

  static const String noticeOk =
      'AI-assisted possible conditions only; not a medical diagnosis.';
  static const String noticeAbstain =
      'AI-assisted possible conditions only; not a medical diagnosis. Human assessment required due to insufficient or uncertain symptom information.';

  static const List<String> featureIds = <String>[
    'fever',
    'fever_gt_3_days',
    'high_fever_38_5c',
    'very_high_fever_39_5c',
    'difficulty_drinking',
    'difficulty_eating',
    'convulsions',
    'headache',
    'runny_nose',
    'cough',
    'cough_gt_3_days',
    'sore_throat',
    'chest_pain',
    'breathing_difficulty',
    'fast_breathing_who_imci',
    'vomiting',
    'diarrhea',
    'abdominal_pain',
    'back_pain',
    'painful_urination',
    'frequent_urination',
    'skin_problem',
    'ear_pain',
    'ear_discharge',
    'body_limb_ache',
    'dehydration_signs',
    'yellow_eyes',
    'jaundice',
    'palm_pallor',
    'pale_nails',
    'red_pharynx',
    'enlarged_tonsils',
    'skin_rash',
    'chest_indrawing',
    'nasal_flaring',
    'grunting',
    'wheezing',
    'tachycardia',
    'low_weight_sign',
    'is_male',
    'age_infant_under_1yr',
    'age_child_1_to_3yr',
    'spleen_enlarged',
    'liver_enlarged',
    'recent_travel',
  ];

  static const List<String> featureLabels = <String>[
    'Fever',
    'Fever > 3 Days',
    'High Fever (>= 38.5°C)',
    'Very High Fever (>= 39.5°C)',
    'Difficulty Drinking',
    'Difficulty Eating / Loss of Appetite',
    'Convulsions / Seizures',
    'Headache',
    'Runny Nose / Coryza',
    'Cough',
    'Cough > 3 Days',
    'Sore Throat',
    'Chest Pain',
    'Breathing Difficulty',
    'Fast Breathing (WHO IMCI)',
    'Vomiting',
    'Diarrhea',
    'Abdominal Pain',
    'Back / Flank Pain',
    'Painful Urination',
    'Frequent Urination',
    'Skin Problem / Lesion',
    'Ear Pain',
    'Ear Discharge',
    'Body / Limb Ache',
    'Signs of Dehydration',
    'Yellow Eyes (Conjunctiva)',
    'Jaundice',
    'Palmar Pallor (Anemia Sign)',
    'Pale Nail Beds',
    'Red / Inflamed Throat',
    'Swollen Tonsils',
    'Skin Rash',
    'Lower Chest Wall Indrawing',
    'Nasal Flaring',
    'Grunting',
    'Wheezing',
    'Elevated Heart Rate (Tachycardia)',
    'Low Weight / Underweight',
    'Sex: Male',
    'Age: Infant (< 1 Year)',
    'Age: Young Child (1–3 Years)',
    'Enlarged Spleen (Splenomegaly)',
    'Enlarged Liver (Hepatomegaly)',
    'Recent Travel History',
  ];

  static final Map<String, int> _featureIndexMap = <String, int>{
    for (int i = 0; i < featureIds.length; i++) featureIds[i]: i,
  };

  static const List<Map<String, String>> conditions = <Map<String, String>>[
    {'condition_id': 'gastroenteritis', 'label': 'Acute Gastroenteritis', 'syndrome_group': 'gastrointestinal_infection'},
    {'condition_id': 'malaria', 'label': 'Malaria (Suspected Febrile Illness)', 'syndrome_group': 'vector_borne_febrile'},
    {'condition_id': 'pneumonia_lrti', 'label': 'Pneumonia / Lower Respiratory Infection', 'syndrome_group': 'respiratory_infection'},
    {'condition_id': 'upper_respiratory_infection', 'label': 'Upper Respiratory Tract Infection (URTI)', 'syndrome_group': 'respiratory_infection'},
    {'condition_id': 'urinary_tract_infection', 'label': 'Urinary Tract Infection (UTI)', 'syndrome_group': 'urinary_infection'},
  ];

  static double _normalizeValue(dynamic val, String featureId) {
    if (val == null) return 0.5;
    if (val is bool) return val ? 1.0 : 0.0;
    if (val is num) {
      final d = val.toDouble();
      if (d == 0.0) return 0.0;
      if (d == 1.0) return 1.0;
    }
    throw ArgumentError(
      "Unsupported value '$val' for symptom '$featureId'. Expected 0, 1, bool, or null.",
    );
  }

  static double _round6(double x) =>
      double.parse(x.toStringAsFixed(6));

  static int _compareDescTieBreak(double aScore, int aIdx, double bScore, int bIdx) {
    final aRounded = double.parse(aScore.toStringAsFixed(12));
    final bRounded = double.parse(bScore.toStringAsFixed(12));
    if (bRounded != aRounded) {
      return bRounded.compareTo(aRounded);
    }
    return aIdx.compareTo(bIdx);
  }

  static Map<String, dynamic> analyzeSymptoms(Map<String, dynamic> payload) {
    final incomingSchema = payload['schema_version'];
    if (incomingSchema != schemaVersion) {
      throw ArgumentError(
        "Unsupported or missing schema_version: '$incomingSchema' (expected '$schemaVersion').",
      );
    }
    if (!payload.containsKey('symptoms')) {
      throw ArgumentError("Missing required 'symptoms' field.");
    }

    final dynamic rawSymptoms = payload['symptoms'];
    final List<double> encoded = List<double>.filled(featureCount, 0.5);
    final List<String> presentIds = <String>[];
    int assessedCount = 0;

    if (rawSymptoms is Map) {
      for (final dynamic k in rawSymptoms.keys) {
        if (k is! String || !_featureIndexMap.containsKey(k)) {
          throw ArgumentError("Unsupported symptom key(s): ['$k']");
        }
      }
      for (int i = 0; i < featureCount; i++) {
        final String fid = featureIds[i];
        final double val = _normalizeValue(rawSymptoms[fid], fid);
        encoded[i] = val;
        if (val != 0.5) assessedCount++;
        if (val == 1.0) presentIds.add(fid);
      }
    } else if (rawSymptoms is List) {
      if (rawSymptoms.length != featureCount) {
        throw ArgumentError(
          'Expected symptom vector of length $featureCount, got ${rawSymptoms.length}.',
        );
      }
      for (int i = 0; i < featureCount; i++) {
        final String fid = featureIds[i];
        final double val = _normalizeValue(rawSymptoms[i], fid);
        encoded[i] = val;
        if (val != 0.5) assessedCount++;
        if (val == 1.0) presentIds.add(fid);
      }
    } else {
      throw ArgumentError(
        "'symptoms' must be either a key-value Map or a fixed-order List.",
      );
    }

    final int presentCount = presentIds.length;
    if (assessedCount < minAssessedSymptoms || presentCount < minPresentSymptoms) {
      return <String, dynamic>{
        'schema_version': schemaVersion,
        'model_version': modelVersion,
        'status': 'insufficient_information',
        'possible_conditions': <Map<String, dynamic>>[],
        'contributing_symptoms': presentIds,
        'contributing_symptom_details': <Map<String, dynamic>>[],
        'score_type': 'uncalibrated_model_score',
        'assessed_symptom_count': assessedCount,
        'present_symptom_count': presentCount,
        'notice': noticeAbstain,
      };
    }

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
    if (selectedIndices.isEmpty) {
      selectedIndices = <int>[topIdx];
    }

    final List<Map<String, dynamic>> possibleConditions = selectedIndices.map((idx) {
      final cond = conditions[idx];
      return <String, dynamic>{
        'condition_id': cond['condition_id'],
        'label': cond['label'],
        'syndrome_group': cond['syndrome_group'],
        'score': _round6(probs[idx]),
      };
    }).toList();

    final List<Map<String, dynamic>> contribDetails = _computeContributingSymptoms(
      encoded: encoded,
      topClassIndex: topIdx,
      topProb: topScore,
    );

    return <String, dynamic>{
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
      'notice': isUncertain ? noticeAbstain : noticeOk,
    };
  }

  static List<Map<String, dynamic>> _computeContributingSymptoms({
    required List<double> encoded,
    required int topClassIndex,
    required double topProb,
    int maxItems = 5,
  }) {
    final List<int> presentIndices = <int>[];
    for (int i = 0; i < encoded.length; i++) {
      if (encoded[i] == 1.0) presentIndices.add(i);
    }
    if (presentIndices.isEmpty) return <Map<String, dynamic>>[];

    List<MapEntry<int, double>> measure(double maskValue) {
      final List<MapEntry<int, double>> out = <MapEntry<int, double>>[];
      for (final int featIdx in presentIndices) {
        final List<double> perturbed = List<double>.from(encoded);
        perturbed[featIdx] = maskValue;
        final double pertProb = score(perturbed)[topClassIndex];
        out.add(MapEntry<int, double>(featIdx, topProb - pertProb));
      }
      return out;
    }

    List<MapEntry<int, double>> positive =
        measure(0.5).where((e) => e.value > 0.001).toList();
    if (positive.isEmpty) {
      positive = measure(0.0).where((e) => e.value > 0.001).toList();
    }

    List<MapEntry<int, double>> chosen;
    if (positive.isNotEmpty) {
      positive.sort((a, b) => _compareDescTieBreak(a.value, a.key, b.value, b.key));
      chosen = positive.take(maxItems).toList();
    } else {
      chosen = presentIndices
          .take(maxItems)
          .map((idx) => MapEntry<int, double>(idx, 0.0))
          .toList();
    }

    return chosen
        .map((e) => <String, dynamic>{
              'feature_id': featureIds[e.key],
              'label': featureLabels[e.key],
              'marginal_score_delta': _round6(e.value),
            })
        .toList();
  }
}

/// Top-level convenience entrypoint matching integration contract.
Map<String, dynamic> analyzeSymptoms(Map<String, dynamic> input) =>
    GramCareSymptomClassifier.analyzeSymptoms(input);
