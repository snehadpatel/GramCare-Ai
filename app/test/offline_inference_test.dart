import 'dart:convert';
import 'dart:io';

import '../lib/ai/gramcare_symptom_classifier.dart';

void _assert(bool cond, String message) {
  if (!cond) {
    throw StateError('Assertion failed: $message');
  }
}

void main() {
  // 1. Offline respiratory / WHO-IMCI pneumonia profile
  final pneu = analyzeSymptoms({
    'schema_version': '1.0',
    'symptoms': {
      'fever': 1,
      'high_fever_38_5c': 1,
      'cough': 1,
      'breathing_difficulty': 1,
      'fast_breathing_who_imci': 1,
      'chest_indrawing': 1,
      'diarrhea': 0,
    },
  });
  _assert(pneu['status'] == 'ok', 'Expected status=ok for pneumonia profile');
  _assert(pneu['model_version'] == 'gramcare-symptoms-v2.0', 'Expected model_version');
  _assert(pneu['assessment_mode'] == 'symptom_only', 'Expected symptom_only mode');
  _assert(pneu['danger_sign_alert'] == true, 'Expected danger_sign_alert for chest_indrawing');
  _assert(
    (pneu['possible_conditions'] as List).first['condition_id'] == 'pneumonia_lrti',
    'Expected pneumonia_lrti ranked #1',
  );
  _assert(
    (pneu['contributing_symptoms'] as List).contains('fast_breathing_who_imci'),
    'Expected fast_breathing_who_imci in contributing_symptoms',
  );
  _assert(
    (pneu['notice'] as String).toLowerCase().contains('not a medical diagnosis'),
    'Expected non-diagnostic notice',
  );

  // 1b. Hybrid CHW Malaria RDT + physical exam indicators
  final malaria = analyzeSymptoms({
    'schema_version': '1.0',
    'symptoms': {
      'fever': 1,
      'high_fever_38_5c': 1,
      'malaria_rdt_positive': 1,
      'spleen_enlarged': 1,
      'liver_enlarged': 1,
      'recent_travel': 1,
      'palm_pallor': 1,
      'runny_nose': 0,
      'cough': 0,
      'fast_breathing_who_imci': 0,
      'diarrhea': 0,
    },
  });
  _assert(
    malaria['assessment_mode'] == 'hybrid_with_poc_tests',
    'Expected hybrid_with_poc_tests mode when RDT entered',
  );
  _assert(
    (malaria['possible_conditions'] as List).first['condition_id'] == 'malaria',
    'Expected malaria ranked #1 with RDT + splenomegaly + travel + pallor',
  );

  // 2. Abstention on insufficient symptoms
  final insufficient = analyzeSymptoms({
    'schema_version': '1.0',
    'symptoms': {'fever': 1, 'cough': 1},
  });
  _assert(
    insufficient['status'] == 'insufficient_information',
    'Expected insufficient_information when < 3 assessed',
  );
  _assert(
    (insufficient['possible_conditions'] as List).isEmpty,
    'Expected empty conditions list on insufficient_information',
  );

  // 3. Uncertain status on low-information single symptom
  final uncertain = analyzeSymptoms({
    'schema_version': '1.0',
    'symptoms': {'fever': 1, 'cough': 0, 'diarrhea': 0, 'skin_rash': 0},
  });
  _assert(uncertain['status'] == 'uncertain', 'Expected uncertain status');

  // 4. Reject invalid input safely
  bool rejected = false;
  try {
    analyzeSymptoms({'schema_version': '1.0', 'symptoms': {'unknown_key': 1}});
  } on ArgumentError {
    rejected = true;
  }
  _assert(rejected, 'Expected ArgumentError for unknown symptom key');

  // 5. Verify embedded contracts JSON matches wrapper constants
  final manifest = jsonDecode(
    File('lib/ai/contracts/model_manifest.json').readAsStringSync(),
  ) as Map<String, dynamic>;
  _assert(
    manifest['model_version'] == GramCareSymptomClassifier.modelVersion,
    'Manifest model_version mismatch',
  );

  // 6. Measure offline warm latency (500 calls)
  final sw = Stopwatch()..start();
  for (int i = 0; i < 500; i++) {
    analyzeSymptoms({
      'schema_version': '1.0',
      'symptoms': {'fever': 1, 'vomiting': 1, 'diarrhea': 1, 'dehydration_signs': 1, 'cough': 0},
    });
  }
  sw.stop();
  final avgMs = (sw.elapsedMicroseconds / 1000.0) / 500.0;
  _assert(avgMs < 50.0, 'Expected <50ms warm latency, got $avgMs');

  stdout.writeln(
    jsonEncode({
      'status': 'all_passed',
      'checks': 6,
      'warm_avg_ms': avgMs,
    }),
  );
}
