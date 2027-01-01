"""Unit tests for GramCare Python symptom inference, abstention, and faithful explainability."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

AI_DIR = Path(__file__).resolve().parents[1]
if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from inference import analyze_symptoms, load_model_bundle  # noqa: E402


@pytest.fixture(scope="module")
def bundle():
    return load_model_bundle()


def test_valid_respiratory_inference_contract(bundle) -> None:
    model, feat_c, cond_c, manifest = bundle
    with (AI_DIR / "contracts" / "example_input.json").open("r", encoding="utf-8") as f:
        payload = json.load(f)

    out = analyze_symptoms(payload, model, feat_c, cond_c, manifest)
    assert out["schema_version"] == "1.0"
    assert out["model_version"] == manifest["model_version"]
    assert out["status"] in {"ok", "uncertain"}
    assert 1 <= len(out["possible_conditions"]) <= 3
    assert out["score_type"] == "uncalibrated_model_score"
    assert "not a medical diagnosis" in out["notice"].lower()

    # Scores must be descending
    scores = [c["score"] for c in out["possible_conditions"]]
    assert scores == sorted(scores, reverse=True)

    # Contributing symptoms must be a subset of symptoms actually marked present
    present_in_input = {k for k, v in payload["symptoms"].items() if v == 1}
    assert set(out["contributing_symptoms"]).issubset(present_in_input)
    assert len(out["contributing_symptoms"]) >= 1


def test_abstention_on_insufficient_or_asymptomatic_inputs(bundle) -> None:
    model, feat_c, cond_c, manifest = bundle

    res_two = analyze_symptoms({"schema_version": "1.0", "symptoms": {"fever": 1, "cough": 1}}, model, feat_c, cond_c, manifest)
    assert res_two["status"] == "insufficient_information"
    assert res_two["possible_conditions"] == []

    res_zero = analyze_symptoms({"schema_version": "1.0", "symptoms": [0] * 55}, model, feat_c, cond_c, manifest)
    assert res_zero["status"] == "insufficient_information"
    assert res_zero["possible_conditions"] == []


def test_hybrid_poc_and_safety_alerts(bundle) -> None:
    model, feat_c, cond_c, manifest = bundle

    # 1. Symptom-only fever without RDT must emit Malaria RDT recommendation
    symp_only = analyze_symptoms(
        {
            "schema_version": "1.0",
            "symptoms": {"fever": 1, "high_fever_38_5c": 1, "cough": 0, "runny_nose": 0},
        },
        model,
        feat_c,
        cond_c,
        manifest,
    )
    assert symp_only["assessment_mode"] == "symptom_only"
    assert any("Malaria Rapid Diagnostic Test" in c for c in symp_only["recommended_field_checks"])

    # 2. Optional CHW Malaria RDT positive pushes malaria clearly #1 in hybrid mode
    hybrid_malaria = analyze_symptoms(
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
        model,
        feat_c,
        cond_c,
        manifest,
    )
    assert hybrid_malaria["assessment_mode"] == "hybrid_with_poc_tests"
    assert hybrid_malaria["possible_conditions"][0]["condition_id"] == "malaria"

    # 3. WHO-IMCI danger signs trigger immediate referral alert
    severe = analyze_symptoms(
        {
            "schema_version": "1.0",
            "symptoms": {
                "fever": 1,
                "cough": 1,
                "fast_breathing_who_imci": 1,
                "chest_indrawing": 1,
                "convulsions": 1,
            },
        },
        model,
        feat_c,
        cond_c,
        manifest,
    )
    assert severe["danger_sign_alert"] is True
    assert "convulsions" in severe["danger_signs_detected"]
    assert "chest_indrawing" in severe["danger_signs_detected"]
    assert any("URGENT" in c for c in severe["recommended_field_checks"])


def test_uncertain_status_on_low_information_input(bundle) -> None:
    model, feat_c, cond_c, manifest = bundle
    res = analyze_symptoms(
        {"schema_version": "1.0", "symptoms": {"fever": 1, "cough": 0, "diarrhea": 0, "skin_rash": 0}},
        model,
        feat_c,
        cond_c,
        manifest,
    )
    assert res["status"] == "uncertain"
    assert "human assessment required" in res["notice"].lower()


def test_domain_specific_symptom_profiles(bundle) -> None:
    model, feat_c, cond_c, manifest = bundle

    gi_res = analyze_symptoms(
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
        model,
        feat_c,
        cond_c,
        manifest,
    )
    assert gi_res["possible_conditions"][0]["condition_id"] == "gastroenteritis"

    pneu_res = analyze_symptoms(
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
        model,
        feat_c,
        cond_c,
        manifest,
    )
    assert pneu_res["possible_conditions"][0]["condition_id"] == "pneumonia_lrti"

    uti_sparse = analyze_symptoms(
        {
            "schema_version": "1.0",
            "symptoms": {
                "fever": 1,
                "painful_urination": 1,
                "frequent_urination": 1,
                "runny_nose": 0,
                "cough": 0,
                "fast_breathing_who_imci": 0,
                "diarrhea": 0,
                "vomiting": 0,
                "palm_pallor": 0,
                "is_male": 0,
            },
        },
        model,
        feat_c,
        cond_c,
        manifest,
    )
    assert "urinary_tract_infection" in [c["condition_id"] for c in uti_sparse["possible_conditions"]]

    # Verify real held-out UTI encounter ranks urinary_tract_infection #1
    import pandas as pd
    test_df = pd.read_csv(AI_DIR / "data_prepared" / "test_clean.csv")
    uti_row = test_df[test_df["condition_id"] == "urinary_tract_infection"].iloc[0]
    feat_ids = [f["feature_id"] for f in feat_c["features"]]
    uti_full = analyze_symptoms(
        {"schema_version": "1.0", "symptoms": {fid: int(uti_row[fid]) for fid in feat_ids}},
        model,
        feat_c,
        cond_c,
        manifest,
    )
    assert uti_full["possible_conditions"][0]["condition_id"] == "urinary_tract_infection"
