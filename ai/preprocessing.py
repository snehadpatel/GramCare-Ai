"""Deterministic data preparation, leakage-safe splitting, and input encoding for GramCare AI."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedShuffleSplit

AI_DIR = Path(__file__).resolve().parent
REPO_ROOT = AI_DIR.parent
CONTRACTS_DIR = AI_DIR / "contracts"
DEFAULT_RAW_DTA = REPO_ROOT / "data" / "who_clinical" / "feverstudyanalnew.dta"
DEFAULT_PREPARED_DIR = AI_DIR / "data_prepared"

RANDOM_SEED = 42
ABSENT_VALUE = 0.0
UNKNOWN_VALUE = 0.5
PRESENT_VALUE = 1.0

DIAGNOSIS_MAP = {
    "urti": "upper_respiratory_infection",
    "pneumonianormxray": "pneumonia_lrti",
    "pneumoniadoc": "pneumonia_lrti",
    "bronchiolitis": "pneumonia_lrti",
    "malaria": "malaria",
    "gastrounknown": "gastroenteritis",
    "gastroviral": "gastroenteritis",
    "gastrobact": "gastroenteritis",
    "urineinfdoc": "urinary_tract_infection",
}


def load_contracts(contracts_dir: Path = CONTRACTS_DIR) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load the authoritative feature and condition contract manifests."""
    with (contracts_dir / "features.json").open("r", encoding="utf-8") as f:
        features_contract = json.load(f)
    with (contracts_dir / "conditions.json").open("r", encoding="utf-8") as f:
        conditions_contract = json.load(f)
    return features_contract, conditions_contract


def _normalize_symptom_value(val: Any, feature_id: str) -> float:
    """Convert external 0/1/bool/null symptom value into internal tri-state float."""
    if val is None:
        return UNKNOWN_VALUE
    if isinstance(val, bool):
        return PRESENT_VALUE if val else ABSENT_VALUE
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        if val == 0 or val == 0.0:
            return ABSENT_VALUE
        if val == 1 or val == 1.0:
            return PRESENT_VALUE
    raise ValueError(
        f"Unsupported value {val!r} for symptom '{feature_id}'. "
        "Expected 0 (absent), 1 (present), boolean, or null (not assessed)."
    )


def validate_and_encode_input(
    payload: Any,
    features_contract: dict[str, Any] | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Validate an inference request payload and return encoded vector + metadata."""
    if features_contract is None:
        features_contract, _ = load_contracts()

    if not isinstance(payload, dict):
        raise ValueError("Input payload must be a JSON object / dict.")

    expected_schema = features_contract["schema_version"]
    schema_version = payload.get("schema_version")
    if schema_version != expected_schema:
        raise ValueError(
            f"Unsupported or missing schema_version: {schema_version!r} (expected {expected_schema!r})."
        )

    if "symptoms" not in payload:
        raise ValueError("Missing required 'symptoms' field.")

    symptoms_raw = payload["symptoms"]
    features_meta = features_contract["features"]
    feature_ids = [f["feature_id"] for f in features_meta]
    expected_len = len(feature_ids)

    encoded = np.full(expected_len, UNKNOWN_VALUE, dtype=float)
    present_ids: list[str] = []
    absent_ids: list[str] = []
    unknown_ids: list[str] = []

    if isinstance(symptoms_raw, dict):
        unknown_keys = set(symptoms_raw.keys()) - set(feature_ids)
        if unknown_keys:
            raise ValueError(f"Unsupported symptom key(s): {sorted(unknown_keys)}")

        for idx, fid in enumerate(feature_ids):
            raw_val = symptoms_raw.get(fid, None)
            num_val = _normalize_symptom_value(raw_val, fid)
            encoded[idx] = num_val
            if num_val == PRESENT_VALUE:
                present_ids.append(fid)
            elif num_val == ABSENT_VALUE:
                absent_ids.append(fid)
            else:
                unknown_ids.append(fid)

    elif isinstance(symptoms_raw, list):
        if len(symptoms_raw) != expected_len:
            raise ValueError(
                f"Expected symptom vector of length {expected_len}, got {len(symptoms_raw)}."
            )
        for idx, (fid, raw_val) in enumerate(zip(feature_ids, symptoms_raw)):
            num_val = _normalize_symptom_value(raw_val, fid)
            encoded[idx] = num_val
            if num_val == PRESENT_VALUE:
                present_ids.append(fid)
            elif num_val == ABSENT_VALUE:
                absent_ids.append(fid)
            else:
                unknown_ids.append(fid)
    else:
        raise ValueError("'symptoms' must be either a key-value dict or a fixed-order list.")

    metadata = {
        "assessed_count": len(present_ids) + len(absent_ids),
        "present_count": len(present_ids),
        "absent_count": len(absent_ids),
        "unknown_count": len(unknown_ids),
        "present_symptom_ids": present_ids,
        "unknown_symptom_ids": unknown_ids,
    }
    return encoded, metadata


def build_unknown_augmented_dataset(
    X_clean: np.ndarray,
    y_clean: np.ndarray,
    seed: int = RANDOM_SEED,
    mask_rates: tuple[float, ...] = (0.20, 0.35),
    clean_copies: int = 2,
    poc_indices: tuple[int, ...] = (51, 52, 53, 54),
    symptom_only_copies: int = 2,
) -> tuple[np.ndarray, np.ndarray]:
    """Augment training data across full-hybrid, symptom-only (POC=0.5), and 0.5-masked views."""
    rng = np.random.RandomState(seed)
    X_parts = [X_clean.copy() for _ in range(clean_copies)]
    y_parts = [y_clean.copy() for _ in range(clean_copies)]

    valid_poc = [idx for idx in poc_indices if 0 <= idx < X_clean.shape[1]]
    if valid_poc and symptom_only_copies > 0:
        for _ in range(symptom_only_copies):
            X_symp = X_clean.copy()
            X_symp[:, valid_poc] = UNKNOWN_VALUE
            X_parts.append(X_symp)
            y_parts.append(y_clean.copy())

    for rate in mask_rates:
        X_masked = X_clean.copy()
        mask = rng.rand(*X_masked.shape) < rate
        for i in range(X_masked.shape[0]):
            candidate = X_masked[i].copy()
            candidate[mask[i]] = UNKNOWN_VALUE
            if np.any(X_masked[i] == PRESENT_VALUE) and not np.any(candidate == PRESENT_VALUE):
                present_indices = np.where(X_masked[i] == PRESENT_VALUE)[0]
                candidate[rng.choice(present_indices)] = PRESENT_VALUE
            X_masked[i] = candidate
        X_parts.append(X_masked)
        y_parts.append(y_clean.copy())

    return np.vstack(X_parts), np.concatenate(y_parts)


def make_unknown_test_set(
    X_clean: np.ndarray,
    mask_rate: float = 0.35,
    seed: int = RANDOM_SEED + 100,
) -> np.ndarray:
    """Create a deterministic partially-assessed test matrix with 0.5 unknowns."""
    rng = np.random.RandomState(seed)
    X_masked = X_clean.copy()
    mask = rng.rand(*X_masked.shape) < mask_rate
    for i in range(X_masked.shape[0]):
        candidate = X_masked[i].copy()
        candidate[mask[i]] = UNKNOWN_VALUE
        if np.any(X_masked[i] == PRESENT_VALUE) and not np.any(candidate == PRESENT_VALUE):
            present_indices = np.where(X_masked[i] == PRESENT_VALUE)[0]
            candidate[rng.choice(present_indices)] = PRESENT_VALUE
        X_masked[i] = candidate
    return X_masked


def _who_imci_fast_breathing(row: pd.Series) -> float:
    """Apply official WHO IMCI age-specific respiratory-rate thresholds."""
    rr = row["resprate"]
    age_m = row["age"]
    if pd.isna(rr) or pd.isna(age_m):
        return UNKNOWN_VALUE
    if age_m < 12.0:
        return PRESENT_VALUE if rr >= 50.0 else ABSENT_VALUE
    if age_m < 60.0:
        return PRESENT_VALUE if rr >= 40.0 else ABSENT_VALUE
    return PRESENT_VALUE if rr >= 30.0 else ABSENT_VALUE


def prepare_datasets(
    raw_dta: Path = DEFAULT_RAW_DTA,
    output_dir: Path = DEFAULT_PREPARED_DIR,
    seed: int = RANDOM_SEED,
) -> dict[str, Any]:
    """Load real WHO-IMCI clinical cohort, derive features, deduplicate, and group-split."""
    if not raw_dta.exists():
        raise FileNotFoundError(
            f"Clinical dataset not found at {raw_dta}. "
            "See ai/data_sources.md for reproducible download instructions (DOI: 10.5281/zenodo.166713)."
        )

    features_contract, conditions_contract = load_contracts()
    feature_ids = [f["feature_id"] for f in features_contract["features"]]
    source_cols = [f["source_column"] for f in features_contract["features"]]
    label_map = {c["condition_id"]: c["class_index"] for c in conditions_contract["conditions"]}

    df_num = pd.read_stata(raw_dta, convert_categoricals=False).copy()
    df_cat = pd.read_stata(raw_dta, convert_categoricals=True)
    raw_total_rows = int(len(df_num))

    df_num["condition_id"] = df_cat["finaldiagcat1"].astype(str).map(DIAGNOSIS_MAP)
    scoped = df_num[df_num["condition_id"].notna()].copy()
    scoped_before_dedup = int(len(scoped))

    # Derive WHO-IMCI vitals & basic patient attributes (preserving missingness as 0.5)
    scoped["high_fever_38_5"] = np.where(
        scoped["tempa"].isna(),
        UNKNOWN_VALUE,
        np.where(scoped["tempa"] >= 38.5, PRESENT_VALUE, ABSENT_VALUE),
    )
    scoped["very_high_fever_39_5"] = np.where(
        scoped["tempa"].isna(),
        UNKNOWN_VALUE,
        np.where(scoped["tempa"] >= 39.5, PRESENT_VALUE, ABSENT_VALUE),
    )
    scoped["fast_breathing_who_imci"] = scoped.apply(_who_imci_fast_breathing, axis=1)

    sex_series = df_cat.loc[scoped.index, "sex"].astype(str).str.upper()
    scoped["is_male"] = np.where(
        sex_series.isin(["M", "F"]),
        np.where(sex_series == "M", PRESENT_VALUE, ABSENT_VALUE),
        UNKNOWN_VALUE,
    )
    scoped["age_infant_under_1yr"] = np.where(
        scoped["age"].isna(),
        UNKNOWN_VALUE,
        np.where(scoped["age"] < 12.0, PRESENT_VALUE, ABSENT_VALUE),
    )
    scoped["age_child_1_to_3yr"] = np.where(
        scoped["age"].isna(),
        UNKNOWN_VALUE,
        np.where((scoped["age"] >= 12.0) & (scoped["age"] < 36.0), PRESENT_VALUE, ABSENT_VALUE),
    )
    scoped["age_child_3_to_5yr"] = np.where(
        scoped["age"].isna(),
        UNKNOWN_VALUE,
        np.where((scoped["age"] >= 36.0) & (scoped["age"] < 60.0), PRESENT_VALUE, ABSENT_VALUE),
    )
    scoped["age_5plus_yr"] = np.where(
        scoped["age"].isna(),
        UNKNOWN_VALUE,
        np.where(scoped["age"] >= 60.0, PRESENT_VALUE, ABSENT_VALUE),
    )
    scoped["fever_gt_5_days"] = np.where(
        scoped["feverd"].isna(),
        UNKNOWN_VALUE,
        np.where(scoped["feverd"] > 5.0, PRESENT_VALUE, ABSENT_VALUE),
    )
    scoped["vomiting_gt_1_day"] = np.where(
        scoped["vomitingd"].isna(),
        np.where(scoped["vomiting"] == 0, ABSENT_VALUE, UNKNOWN_VALUE),
        np.where(scoped["vomitingd"] > 1.0, PRESENT_VALUE, ABSENT_VALUE),
    )

    rdt_s = df_cat.loc[scoped.index, "rdtmalaria"].astype(str).str.upper()
    ul_s = df_cat.loc[scoped.index, "urineleuco"].astype(str).str.upper()
    un_s = df_cat.loc[scoped.index, "urinenitri"].astype(str).str.upper()
    scoped["malaria_rdt_positive"] = np.where(
        rdt_s == "P", PRESENT_VALUE, np.where(rdt_s == "N", ABSENT_VALUE, UNKNOWN_VALUE)
    )
    scoped["urine_dipstick_leukocytes"] = np.where(
        ul_s == "P", PRESENT_VALUE, np.where(ul_s == "N", ABSENT_VALUE, UNKNOWN_VALUE)
    )
    scoped["urine_dipstick_nitrites"] = np.where(
        un_s == "P", PRESENT_VALUE, np.where(un_s == "N", ABSENT_VALUE, UNKNOWN_VALUE)
    )

    for col in source_cols:
        if col not in scoped.columns:
            raise ValueError(f"Expected column {col!r} missing from clinical dataset.")
        scoped[col] = scoped[col].fillna(UNKNOWN_VALUE).astype(float)

    # Rename source columns to canonical feature_ids
    rename_map = dict(zip(source_cols, feature_ids))
    scoped = scoped[["condition_id", *source_cols]].rename(columns=rename_map)

    # Remove exact duplicates on (condition_id + 42 features) BEFORE splitting
    scoped = scoped.drop_duplicates().reset_index(drop=True)
    scoped_after_dedup = int(len(scoped))
    scoped["class_index"] = scoped["condition_id"].map(label_map).astype(int)

    # Deterministic exact-feature-vector group key so identical vectors never appear in both train and test
    scoped["feat_key"] = (
        scoped[feature_ids]
        .astype(str)
        .agg("|".join, axis=1)
        .map(lambda s: hashlib.sha1(s.encode("utf-8")).hexdigest()[:16])
    )

    key_counts = scoped.groupby("feat_key")["class_index"].nunique()
    cross_class_collisions = int((key_counts > 1).sum())

    group_df = (
        scoped.groupby("feat_key", as_index=False)["class_index"]
        .agg(lambda s: int(s.value_counts().index[0]))
        .sort_values("feat_key")
        .reset_index(drop=True)
    )

    # 80% train+val vs 20% untouched held-out test
    splitter_test = StratifiedShuffleSplit(n_splits=1, test_size=0.20, random_state=seed)
    trval_idx, test_idx = next(splitter_test.split(group_df["feat_key"], group_df["class_index"]))
    trval_groups = group_df.iloc[trval_idx].reset_index(drop=True)
    test_keys = set(group_df.iloc[test_idx]["feat_key"])

    # ~65% train / ~15% val of total (0.15 / 0.80 = 0.1875)
    splitter_val = StratifiedShuffleSplit(n_splits=1, test_size=0.1875, random_state=seed)
    train_idx, val_idx = next(splitter_val.split(trval_groups["feat_key"], trval_groups["class_index"]))
    train_keys = set(trval_groups.iloc[train_idx]["feat_key"])
    val_keys = set(trval_groups.iloc[val_idx]["feat_key"])

    assert train_keys.isdisjoint(val_keys)
    assert train_keys.isdisjoint(test_keys)
    assert val_keys.isdisjoint(test_keys)

    train_df = scoped[scoped["feat_key"].isin(train_keys)].reset_index(drop=True)
    val_df = scoped[scoped["feat_key"].isin(val_keys)].reset_index(drop=True)
    test_df = scoped[scoped["feat_key"].isin(test_keys)].reset_index(drop=True)

    output_dir.mkdir(parents=True, exist_ok=True)
    cols_to_save = ["condition_id", "class_index", "feat_key", *feature_ids]
    train_df[cols_to_save].to_csv(output_dir / "train_clean.csv", index=False)
    val_df[cols_to_save].to_csv(output_dir / "val_clean.csv", index=False)
    test_df[cols_to_save].to_csv(output_dir / "test_clean.csv", index=False)

    X_test_clean = test_df[feature_ids].to_numpy(dtype=float)
    X_test_unk35 = make_unknown_test_set(X_test_clean, mask_rate=0.35, seed=seed + 100)
    test_unk_df = test_df[["condition_id", "class_index", "feat_key"]].copy()
    for j, fid in enumerate(feature_ids):
        test_unk_df[fid] = X_test_unk35[:, j]
    test_unk_df.to_csv(output_dir / "test_unknown35.csv", index=False)

    # Strict symptom-only held-out evaluation matrix (masking optional CHW/PHC point-of-care tests to 0.5)
    poc_ids = features_contract.get("optional_poc_feature_ids", [])
    test_symp_df = test_df.copy()
    for fid in poc_ids:
        if fid in test_symp_df.columns:
            test_symp_df[fid] = UNKNOWN_VALUE
    test_symp_df.to_csv(output_dir / "test_symptom_only.csv", index=False)

    summary = {
        "seed": seed,
        "source_dataset": "Zenodo 10.5281/zenodo.166713 (feverstudyanalnew.dta)",
        "raw_total_rows": raw_total_rows,
        "scoped_rows_before_dedup": scoped_before_dedup,
        "scoped_rows_after_dedup": scoped_after_dedup,
        "unique_feature_vectors": int(len(group_df)),
        "cross_class_feature_collisions": cross_class_collisions,
        "splits": {
            "train_rows": int(len(train_df)),
            "val_rows": int(len(val_df)),
            "test_rows": int(len(test_df)),
            "train_class_counts": train_df["condition_id"].value_counts().to_dict(),
            "val_class_counts": val_df["condition_id"].value_counts().to_dict(),
            "test_class_counts": test_df["condition_id"].value_counts().to_dict(),
        },
    }
    with (output_dir / "prep_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare GramCare WHO-IMCI clinical splits.")
    parser.add_argument("--raw-dta", type=Path, default=DEFAULT_RAW_DTA)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_PREPARED_DIR)
    parser.add_argument("--seed", type=int, default=RANDOM_SEED)
    args = parser.parse_args()

    summary = prepare_datasets(raw_dta=args.raw_dta, output_dir=args.output_dir, seed=args.seed)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
