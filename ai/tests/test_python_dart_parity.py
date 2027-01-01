"""End-to-end Python vs native Dart parity, footprint, and latency verification."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

AI_DIR = Path(__file__).resolve().parents[1]
if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from inference import analyze_symptoms, load_model_bundle  # noqa: E402

DART_BIN = shutil.which("dart") or (
    "/opt/homebrew/bin/dart" if Path("/opt/homebrew/bin/dart").exists() else None
)
GOLDEN_PATH = AI_DIR / "tests" / "golden_test_vectors.json"
PARITY_RUNNER = AI_DIR / "dart" / "parity_runner.dart"
DART_MODEL = AI_DIR / "dart" / "gramcare_model_generated.dart"
DART_WRAPPER = AI_DIR / "dart" / "gramcare_symptom_classifier.dart"


def test_dart_bundle_footprint_under_1mb() -> None:
    total_bytes = DART_MODEL.stat().st_size + DART_WRAPPER.stat().st_size
    assert total_bytes < 1024 * 1024, f"Dart bundle exceeds 1 MB: {total_bytes} bytes"


@pytest.mark.skipif(DART_BIN is None, reason="Dart SDK not available in PATH")
def test_python_dart_golden_parity_and_latency() -> None:
    with GOLDEN_PATH.open("r", encoding="utf-8") as f:
        vectors = json.load(f)

    env = os.environ.copy()
    env["HOME"] = "/tmp"
    proc = subprocess.run(
        [DART_BIN, "--disable-analytics", "run", "parity_runner.dart", "../tests/golden_test_vectors.json"],
        cwd=str(AI_DIR / "dart"),
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    dart_report = json.loads(proc.stdout)
    assert dart_report["total_vectors"] == len(vectors)
    assert dart_report["warm_avg_ms_per_inference"] < 200.0

    dart_by_id = {r["vector_id"]: r for r in dart_report["results"]}
    model, feat_c, cond_c, manifest = load_model_bundle()

    for vec in vectors:
        vid = vec["vector_id"]
        dart_res = dart_by_id[vid]

        if not vec["expected_valid"]:
            assert not dart_res["ok"], f"{vid} should fail validation in Dart"
            with pytest.raises(ValueError):
                analyze_symptoms(vec["input"], model, feat_c, cond_c, manifest)
            continue

        assert dart_res["ok"], f"{vid} failed unexpectedly in Dart: {dart_res.get('error')}"
        py_out = analyze_symptoms(vec["input"], model, feat_c, cond_c, manifest)
        dart_out = dart_res["output"]

        assert dart_out["schema_version"] == py_out["schema_version"]
        assert dart_out["model_version"] == py_out["model_version"]
        assert dart_out["status"] == py_out["status"]
        assert dart_out["score_type"] == py_out["score_type"]
        assert dart_out["notice"] == py_out["notice"]
        assert dart_out["assessed_symptom_count"] == py_out["assessed_symptom_count"]
        assert dart_out["present_symptom_count"] == py_out["present_symptom_count"]
        assert dart_out["assessment_mode"] == py_out["assessment_mode"]
        assert dart_out["danger_sign_alert"] == py_out["danger_sign_alert"]
        assert dart_out["danger_signs_detected"] == py_out["danger_signs_detected"]
        assert dart_out["recommended_field_checks"] == py_out["recommended_field_checks"]
        assert dart_out["contributing_symptoms"] == py_out["contributing_symptoms"]

        py_conds = py_out["possible_conditions"]
        dart_conds = dart_out["possible_conditions"]
        assert [c["condition_id"] for c in dart_conds] == [c["condition_id"] for c in py_conds]
        for pc, dc in zip(py_conds, dart_conds):
            assert abs(pc["score"] - dc["score"]) <= 1e-6, (
                f"Score mismatch on {vid} ({pc['condition_id']}): py={pc['score']} dart={dc['score']}"
            )
