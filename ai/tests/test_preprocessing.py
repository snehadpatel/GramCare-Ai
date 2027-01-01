"""Unit tests for GramCare preprocessing, input validation, unknown encoding, and leakage-free splits."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest

AI_DIR = Path(__file__).resolve().parents[1]
if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from preprocessing import (  # noqa: E402
    ABSENT_VALUE,
    DEFAULT_PREPARED_DIR,
    PRESENT_VALUE,
    UNKNOWN_VALUE,
    load_contracts,
    validate_and_encode_input,
)


def test_contracts_structure() -> None:
    features_contract, conditions_contract = load_contracts()
    assert features_contract["schema_version"] == "1.0"
    assert len(features_contract["features"]) == 45
    assert len(conditions_contract["conditions"]) == 5
    indices = [f["index"] for f in features_contract["features"]]
    assert indices == list(range(45))


def test_unknown_not_treated_as_absent() -> None:
    features_contract, _ = load_contracts()
    encoded, meta = validate_and_encode_input(
        {"schema_version": "1.0", "symptoms": {"fever": 1, "cough": 0, "headache": None}},
        features_contract,
    )
    assert encoded[0] == PRESENT_VALUE
    assert encoded[9] == ABSENT_VALUE
    assert encoded[7] == UNKNOWN_VALUE
    # Omitted symptoms must also map to 0.5 (unknown), never 0.0 (absent)
    assert encoded[1] == UNKNOWN_VALUE
    assert meta["present_count"] == 1
    assert meta["absent_count"] == 1
    assert meta["assessed_count"] == 2
    assert meta["unknown_count"] == 43


def test_list_and_boolean_input_encoding() -> None:
    features_contract, _ = load_contracts()
    vec = [None] * 45
    vec[0] = True
    vec[9] = False
    vec[16] = 1
    encoded, meta = validate_and_encode_input(
        {"schema_version": "1.0", "symptoms": vec},
        features_contract,
    )
    assert encoded[0] == 1.0
    assert encoded[9] == 0.0
    assert encoded[16] == 1.0
    assert encoded[1] == 0.5
    assert meta["assessed_count"] == 3
    assert meta["present_count"] == 2


@pytest.mark.parametrize(
    "bad_payload",
    [
        "not_a_dict",
        {"symptoms": {"fever": 1}},
        {"schema_version": "2.0", "symptoms": {"fever": 1}},
        {"schema_version": "1.0"},
        {"schema_version": "1.0", "symptoms": {"nonexistent_symptom": 1}},
        {"schema_version": "1.0", "symptoms": [1, 0, 1]},
        {"schema_version": "1.0", "symptoms": {"fever": 2}},
        {"schema_version": "1.0", "symptoms": {"fever": -1}},
        {"schema_version": "1.0", "symptoms": {"fever": "yes"}},
    ],
)
def test_invalid_inputs_rejected(bad_payload: object) -> None:
    features_contract, _ = load_contracts()
    with pytest.raises(ValueError):
        validate_and_encode_input(bad_payload, features_contract)


def test_prepared_splits_leakage_free_and_deduplicated() -> None:
    train_df = pd.read_csv(DEFAULT_PREPARED_DIR / "train_clean.csv")
    val_df = pd.read_csv(DEFAULT_PREPARED_DIR / "val_clean.csv")
    test_df = pd.read_csv(DEFAULT_PREPARED_DIR / "test_clean.csv")

    train_keys = set(train_df["feat_key"])
    val_keys = set(val_df["feat_key"])
    test_keys = set(test_df["feat_key"])

    assert train_keys.isdisjoint(val_keys)
    assert train_keys.isdisjoint(test_keys)
    assert val_keys.isdisjoint(test_keys)

    # Confirm no exact duplicate rows within any split
    assert not train_df.duplicated().any()
    assert not val_df.duplicated().any()
    assert not test_df.duplicated().any()
    assert set(test_df["class_index"].unique()) == set(range(5))
