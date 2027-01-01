"""Normalize WHO GHO JSONs and WHO FluNet weekly CSV into a strict reference schema.

Follows GramCare_Hybrid_Dataset_Integration_Plan.docx Section 4:
- Keeps reported vs estimated figures strictly separated (`reported_or_estimated`).
- Preserves source, indicator, condition, country_code, period_start, period_end,
  value, unit, and retrieved_at for PostgreSQL / SQLite ingestion.
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import date, timedelta
from pathlib import Path
from typing import Any

AI_DIR = Path(__file__).resolve().parent
REPO_ROOT = AI_DIR.parent
DEFAULT_WHO_DIR = REPO_ROOT / "data" / "who_surveillance"
DEFAULT_OUTPUT = DEFAULT_WHO_DIR / "who_normalized_reference.json"

GHO_METADATA: dict[str, dict[str, str]] = {
    "MALARIA_EST_CASES": {
        "condition": "malaria",
        "reported_or_estimated": "estimated",
        "unit": "cases",
    },
    "MALARIA_CONF_CASES": {
        "condition": "malaria",
        "reported_or_estimated": "reported",
        "unit": "cases",
    },
    "MALARIA_EST_INCIDENCE": {
        "condition": "malaria",
        "reported_or_estimated": "estimated",
        "unit": "cases_per_1000_at_risk",
    },
    "WHS3_62": {
        "condition": "measles",
        "reported_or_estimated": "reported",
        "unit": "cases",
    },
    "MDG_0000000020": {
        "condition": "tuberculosis",
        "reported_or_estimated": "estimated",
        "unit": "cases_per_100k",
    },
    "WHS3_41": {
        "condition": "diphtheria",
        "reported_or_estimated": "reported",
        "unit": "cases",
    },
    "WHS3_45": {
        "condition": "leprosy",
        "reported_or_estimated": "reported",
        "unit": "cases",
    },
    "WHS3_49": {
        "condition": "poliomyelitis",
        "reported_or_estimated": "reported",
        "unit": "cases",
    },
}


def normalize_who_sources(who_dir: Path = DEFAULT_WHO_DIR, retrieved_at: str = "2027-01-01T00:00:00Z") -> list[dict[str, Any]]:
    """Parse and validate all WHO GHO JSON files and WHO FluNet CSV into normalized records."""
    records: list[dict[str, Any]] = []

    for json_path in sorted(who_dir.glob("who_gho_*.json")):
        payload = json.loads(json_path.read_text(encoding="utf-8"))
        for row in payload.get("value", []):
            code = str(row.get("IndicatorCode") or "").strip()
            country = str(row.get("SpatialDim") or "").strip()
            year = row.get("TimeDim")
            num_val = row.get("NumericValue")
            if not code or not country or year is None or num_val is None:
                continue
            meta = GHO_METADATA.get(code)
            if not meta:
                continue
            y_int = int(year)
            records.append(
                {
                    "ref_id": f"WHO_GHO::{code}::{country}::{y_int}",
                    "source": "WHO_GHO",
                    "indicator": code,
                    "condition": meta["condition"],
                    "country_code": country,
                    "period_start": f"{y_int}-01-01",
                    "period_end": f"{y_int}-12-31",
                    "reported_or_estimated": meta["reported_or_estimated"],
                    "value": float(num_val),
                    "unit": meta["unit"],
                    "retrieved_at": retrieved_at,
                }
            )

    flunet_path = who_dir / "who_flunet_weekly_ind_tza.csv"
    if flunet_path.exists():
        # Deduplicate/aggregate by (COUNTRY_CODE, ISO_YEAR, ISO_WEEK) across ORIGIN_SOURCE if needed
        by_week: dict[tuple[str, str, str], dict[str, Any]] = {}
        with flunet_path.open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                country = (row.get("COUNTRY_CODE") or "").strip()
                week_start_str = (row.get("ISO_WEEKSTARTDATE") or "").strip()
                inf_all_raw = (row.get("INF_ALL") or "").strip()
                if not country or not week_start_str or inf_all_raw == "":
                    continue
                try:
                    ws = date.fromisoformat(week_start_str[:10])
                    val = float(inf_all_raw)
                except ValueError:
                    continue
                we = ws + timedelta(days=6)
                origin = (row.get("ORIGIN_SOURCE") or "UNSPECIFIED").strip()
                key = (country, ws.isoformat(), origin)
                by_week[key] = {
                    "ref_id": f"WHO_FLUNET::INF_ALL::{country}::{ws.isoformat()}::{origin}",
                    "source": "WHO_FLUNET",
                    "indicator": f"INF_ALL ({origin})",
                    "condition": "influenza_lab_detections",
                    "country_code": country,
                    "period_start": ws.isoformat(),
                    "period_end": we.isoformat(),
                    "reported_or_estimated": "reported",
                    "value": val,
                    "unit": "lab_detections",
                    "retrieved_at": retrieved_at,
                }
        records.extend(by_week.values())

    records.sort(key=lambda r: (r["source"], r["indicator"], r["country_code"], r["period_start"]))
    return records


def main() -> None:
    parser = argparse.ArgumentParser(description="Normalize WHO GHO and FluNet surveillance data.")
    parser.add_argument("--who-dir", type=Path, default=DEFAULT_WHO_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    records = normalize_who_sources(args.who_dir)
    bundle = {
        "source_notice": "World Health Organization GHO & FluNet public surveillance reference; strictly separate from village demo visits.",
        "record_count": len(records),
        "reported_count": sum(1 for r in records if r["reported_or_estimated"] == "reported"),
        "estimated_count": sum(1 for r in records if r["reported_or_estimated"] == "estimated"),
        "records": records,
    }
    args.output.write_text(json.dumps(bundle, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {
                "output": str(args.output),
                "record_count": bundle["record_count"],
                "reported_count": bundle["reported_count"],
                "estimated_count": bundle["estimated_count"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
