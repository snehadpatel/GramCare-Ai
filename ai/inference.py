"""Shared Python inference, abstention, and faithful explanation engine for GramCare AI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from preprocessing import (
    ABSENT_VALUE,
    CONTRACTS_DIR,
    UNKNOWN_VALUE,
    load_contracts,
    validate_and_encode_input,
)

AI_DIR = Path(__file__).resolve().parent
DEFAULT_MODEL_PATH = AI_DIR / "models" / "gramcare_symptom_model.joblib"
DEFAULT_MANIFEST_PATH = CONTRACTS_DIR / "model_manifest.json"

NOTICE_OK = "AI-assisted possible conditions only; not a medical diagnosis."
NOTICE_ABSTAIN = (
    "AI-assisted possible conditions only; not a medical diagnosis. "
    "Human assessment required due to insufficient or uncertain symptom information."
)


def load_model_bundle(
    model_path: Path = DEFAULT_MODEL_PATH,
    manifest_path: Path = DEFAULT_MANIFEST_PATH,
) -> tuple[Any, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Load trained classifier, contracts, and model manifest."""
    features_contract, conditions_contract = load_contracts()
    model = joblib.load(model_path)
    if manifest_path.exists():
        with manifest_path.open("r", encoding="utf-8") as f:
            manifest = json.load(f)
    else:
        manifest = {
            "schema_version": features_contract["schema_version"],
            "model_version": "gramcare-symptoms-v1",
            "max_returned_conditions": 3,
            "min_returned_score": 0.05,
        }
    return model, features_contract, conditions_contract, manifest


def _compute_contributing_symptoms(
    model: Any,
    encoded: np.ndarray,
    top_class_index: int,
    top_prob: float,
    features_meta: list[dict[str, Any]],
    max_items: int = 5,
) -> list[dict[str, Any]]:
    """Compute faithful leave-one-symptom-out marginal contributions on the deployed model.

    For each present symptom (value == 1.0), measures how much the top condition's score
    drops when that symptom is masked to unknown (0.5). If redundant symptoms yield zero
    drop under 0.5 masking, falls back to testing 0.0 (absent) masking.
    """
    present_indices = [i for i, v in enumerate(encoded) if v == 1.0]
    if not present_indices:
        return []

    def _measure(mask_val: float) -> list[tuple[int, float]]:
        batch = np.repeat(encoded.reshape(1, -1), len(present_indices), axis=0)
        for row_idx, feat_idx in enumerate(present_indices):
            batch[row_idx, feat_idx] = mask_val
        pert_probs = model.predict_proba(batch)[:, top_class_index]
        deltas = [(feat_idx, float(top_prob - p)) for feat_idx, p in zip(present_indices, pert_probs)]
        return deltas

    deltas = _measure(UNKNOWN_VALUE)
    positive = [(idx, d) for idx, d in deltas if d > 0.001]

    if not positive:
        deltas_abs = _measure(ABSENT_VALUE)
        positive = [(idx, d) for idx, d in deltas_abs if d > 0.001]

    if positive:
        positive.sort(key=lambda item: (-round(item[1], 12), item[0]))
        chosen = positive[:max_items]
    else:
        chosen = [(idx, 0.0) for idx in present_indices[:max_items]]

    return [
        {
            "feature_id": features_meta[idx]["feature_id"],
            "label": features_meta[idx]["display_label"],
            "marginal_score_delta": round(delta, 6),
        }
        for idx, delta in chosen
    ]


def _build_safety_assessment(
    encoded: np.ndarray,
    features_contract: dict[str, Any],
    conditions_by_idx: dict[int, dict[str, Any]],
    probs: np.ndarray | None = None,
) -> dict[str, Any]:
    """Build deterministic WHO-IMCI danger-sign flags and CHW point-of-care test prompts."""
    feature_ids = [f["feature_id"] for f in features_contract["features"]]
    idx_map = {fid: i for i, fid in enumerate(feature_ids)}

    poc_ids = features_contract.get("optional_poc_feature_ids", [])
    has_poc = any(
        fid in idx_map and encoded[idx_map[fid]] != UNKNOWN_VALUE
        for fid in poc_ids
    )
    assessment_mode = "hybrid_with_poc_tests" if has_poc else "symptom_only"

    danger_ids = features_contract.get("danger_sign_feature_ids", [])
    danger_signs_detected = [
        fid for fid in danger_ids if fid in idx_map and encoded[idx_map[fid]] == 1.0
    ]
    danger_sign_alert = len(danger_signs_detected) > 0

    checks: list[str] = []
    if danger_sign_alert:
        checks.append(
            "URGENT: WHO-IMCI danger sign detected — prioritize immediate PHC or hospital referral."
        )

    def _val(fid: str) -> float:
        i = idx_map.get(fid)
        return float(encoded[i]) if i is not None else UNKNOWN_VALUE

    if probs is None:
        checks.append(
            "Assess at least 3 clinical symptoms/signs before automated triage scoring."
        )
    else:
        cond_scores = {
            c["condition_id"]: float(probs[idx]) for idx, c in conditions_by_idx.items()
        }
        if _val("malaria_rdt_positive") == UNKNOWN_VALUE and (
            cond_scores.get("malaria", 0.0) >= 0.18
            or (_val("fever") == 1.0 and _val("cough") != 1.0 and _val("runny_nose") != 1.0)
        ):
            checks.append(
                "Perform Malaria Rapid Diagnostic Test (RDT) — symptoms alone cannot safely rule out malaria."
            )
        if (
            _val("urine_dipstick_leukocytes") == UNKNOWN_VALUE
            and _val("urine_dipstick_nitrites") == UNKNOWN_VALUE
            and (
                cond_scores.get("urinary_tract_infection", 0.0) >= 0.18
                or _val("painful_urination") == 1.0
                or _val("frequent_urination") == 1.0
                or _val("back_pain") == 1.0
            )
        ):
            checks.append(
                "Perform Urine Dipstick (leukocyte esterase / nitrites) or refer for urinalysis."
            )
        if _val("cough") == 1.0 and (
            _val("fast_breathing_who_imci") == UNKNOWN_VALUE
            or cond_scores.get("pneumonia_lrti", 0.0) >= 0.20
        ):
            checks.append(
                "Count 60-second respiratory rate per WHO-IMCI age threshold and inspect for chest indrawing."
            )
        if (
            _val("diarrhea") == 1.0
            or _val("vomiting") == 1.0
            or _val("dehydration_signs") == 1.0
        ):
            checks.append(
                "Assess hydration status (skin pinch, sunken eyes, fluid intake) and initiate ORS if appropriate."
            )

    return {
        "assessment_mode": assessment_mode,
        "danger_sign_alert": danger_sign_alert,
        "danger_signs_detected": danger_signs_detected,
        "recommended_field_checks": checks,
    }


def analyze_symptoms(
    payload: dict[str, Any],
    model: Any | None = None,
    features_contract: dict[str, Any] | None = None,
    conditions_contract: dict[str, Any] | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run validated offline symptom analysis matching the cross-team JSON contract."""
    if model is None or features_contract is None or conditions_contract is None or manifest is None:
        loaded_model, loaded_feat, loaded_cond, loaded_man = load_model_bundle()
        model = model if model is not None else loaded_model
        features_contract = features_contract or loaded_feat
        conditions_contract = conditions_contract or loaded_cond
        manifest = manifest or loaded_man

    encoded, meta = validate_and_encode_input(payload, features_contract)
    policy = features_contract["abstention_policy"]
    model_version = manifest.get("model_version", "gramcare-symptoms-v1")
    schema_version = features_contract["schema_version"]
    conditions_by_idx = {c["class_index"]: c for c in conditions_contract["conditions"]}

    # Check information sufficiency before scoring
    if (
        meta["assessed_count"] < policy["min_assessed_symptoms"]
        or meta["present_count"] < policy["min_present_symptoms"]
    ):
        safety = _build_safety_assessment(encoded, features_contract, conditions_by_idx, probs=None)
        return {
            "schema_version": schema_version,
            "model_version": model_version,
            "status": "insufficient_information",
            "possible_conditions": [],
            "contributing_symptoms": meta["present_symptom_ids"],
            "contributing_symptom_details": [],
            "score_type": "uncalibrated_model_score",
            "assessed_symptom_count": meta["assessed_count"],
            "present_symptom_count": meta["present_count"],
            "assessment_mode": safety["assessment_mode"],
            "danger_sign_alert": safety["danger_sign_alert"],
            "danger_signs_detected": safety["danger_signs_detected"],
            "recommended_field_checks": safety["recommended_field_checks"],
            "notice": NOTICE_ABSTAIN,
        }

    probs = model.predict_proba(encoded.reshape(1, -1))[0]

    ranked = sorted(
        [(idx, float(score)) for idx, score in enumerate(probs)],
        key=lambda item: (-round(item[1], 12), item[0]),
    )

    top_idx, top_score = ranked[0]
    second_score = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = top_score - second_score

    is_uncertain = (
        top_score < policy["min_top_score"]
        or (top_score < policy["low_score_ceiling"] and margin < policy["min_margin_when_low_score"])
    )
    status = "uncertain" if is_uncertain else "ok"

    max_k = int(manifest.get("max_returned_conditions", 3))
    min_score = float(manifest.get("min_returned_score", 0.05))
    filtered = [(idx, s) for idx, s in ranked if s >= min_score][:max_k]
    if not filtered:
        filtered = [ranked[0]]

    possible_conditions = [
        {
            "condition_id": conditions_by_idx[idx]["condition_id"],
            "label": conditions_by_idx[idx]["label"],
            "syndrome_group": conditions_by_idx[idx]["syndrome_group"],
            "score": round(score, 6),
        }
        for idx, score in filtered
    ]

    contrib_details = _compute_contributing_symptoms(
        model=model,
        encoded=encoded,
        top_class_index=top_idx,
        top_prob=top_score,
        features_meta=features_contract["features"],
    )
    safety = _build_safety_assessment(encoded, features_contract, conditions_by_idx, probs=probs)

    return {
        "schema_version": schema_version,
        "model_version": model_version,
        "status": status,
        "possible_conditions": possible_conditions,
        "contributing_symptoms": [c["feature_id"] for c in contrib_details],
        "contributing_symptom_details": contrib_details,
        "score_type": "uncalibrated_model_score",
        "assessed_symptom_count": meta["assessed_count"],
        "present_symptom_count": meta["present_count"],
        "assessment_mode": safety["assessment_mode"],
        "danger_sign_alert": safety["danger_sign_alert"],
        "danger_signs_detected": safety["danger_signs_detected"],
        "recommended_field_checks": safety["recommended_field_checks"],
        "notice": NOTICE_ABSTAIN if is_uncertain else NOTICE_OK,
    }
