import 'dart:convert';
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
