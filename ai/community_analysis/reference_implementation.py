"""Explainable community-level trend, clustering, and potential outbreak pattern analysis."""

from __future__ import annotations

import json
import math
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

DEFAULT_CONFIG: dict[str, Any] = {
    "window_days": 7,
    "baseline_windows": 3,
    "repeat_visit_window_days": 7,
    "count_mode": "unique_episodes",  # or "all_visits"
    "min_baseline_floor": 2.0,
    "baseline_multiplier": 2.0,
    "min_alert_cases": 6,
    "min_adjacent_cases": 2,
    "min_combined_cluster_cases": 8,
    "max_cluster_distance_km": 10.0,
    "notice": "Simulated potential pattern; human investigation required",
}

EXCLUDED_SYNDROME_GROUPS = {"", "uncertain", "insufficient_information", "unknown", None}


def _parse_date(val: str) -> date:
    """Parse YYYY-MM-DD or ISO-8601 datetime string into a date."""
    if "T" in val:
        return datetime.fromisoformat(val.replace("Z", "+00:00")).date()
    return date.fromisoformat(val[:10])


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two WGS84 points."""
    r = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lng2 - lng1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def deduplicate_visits(
    visits: list[dict[str, Any]],
    count_mode: str = "unique_episodes",
    repeat_visit_window_days: int = 7,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Deduplicate synced visit records deterministically and optionally collapse repeat patient episodes."""
    if count_mode not in {"unique_episodes", "all_visits"}:
        raise ValueError(f"Unsupported count_mode: {count_mode!r}")

    stats = {
        "raw_records": len(visits),
        "skipped_duplicate_status": 0,
        "collapsed_duplicate_visit_id": 0,
        "excluded_deleted": 0,
        "collapsed_repeat_patient_visits": 0,
        "active_cases": 0,
    }

    by_visit_id: dict[str, dict[str, Any]] = {}
    for rec in visits:
        status = (rec.get("dedup_status") or "unique").lower()
        if status == "duplicate":
            stats["skipped_duplicate_status"] += 1
            continue
        vid = str(rec["visit_id"])
        synced_key = str(rec.get("synced_at") or rec.get("visit_date") or "")
        if vid in by_visit_id:
            stats["collapsed_duplicate_visit_id"] += 1
            prev_key = str(by_visit_id[vid].get("synced_at") or by_visit_id[vid].get("visit_date") or "")
            if synced_key >= prev_key:
                by_visit_id[vid] = dict(rec)
        else:
            by_visit_id[vid] = dict(rec)

    active: list[dict[str, Any]] = []
    for rec in by_visit_id.values():
        if (rec.get("dedup_status") or "unique").lower() == "deleted":
            stats["excluded_deleted"] += 1
            continue
        rec["_parsed_date"] = _parse_date(str(rec["visit_date"]))
        active.append(rec)

    # Sort deterministically for reproducible episode collapse & output ordering
    active.sort(key=lambda r: (r["_parsed_date"], str(r["visit_id"])))

    if count_mode == "all_visits":
        stats["active_cases"] = len(active)
        return active, stats

    # Collapse repeat visits by same patient_id + syndrome_group within repeat_visit_window_days
    last_seen: dict[tuple[str, str], date] = {}
    episodes: list[dict[str, Any]] = []
    for rec in active:
        pid = str(rec["patient_id"])
        sgroup = str(rec.get("syndrome_group") or rec.get("condition_id") or "unknown")
        key = (pid, sgroup)
        vdate: date = rec["_parsed_date"]
        if key in last_seen and (vdate - last_seen[key]).days < repeat_visit_window_days:
            stats["collapsed_repeat_patient_visits"] += 1
            continue
        last_seen[key] = vdate
        episodes.append(rec)

    stats["active_cases"] = len(episodes)
    return episodes, stats


def analyze_community_patterns(
    visits: list[dict[str, Any]],
    window_end: str,
    villages_meta: dict[str, dict[str, Any]] | None = None,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute time trends, village counts, similar-case clusters, and potential outbreak alerts."""
    cfg = {**DEFAULT_CONFIG, **(config or {})}
    end_date = _parse_date(window_end)
    win_days = int(cfg["window_days"])
    n_base = int(cfg["baseline_windows"])
    start_date = end_date - timedelta(days=win_days - 1)

    cases, dedup_stats = deduplicate_visits(
        visits,
        count_mode=str(cfg["count_mode"]),
        repeat_visit_window_days=int(cfg["repeat_visit_window_days"]),
    )

    # Resolve village coordinates from villages_meta or visit records
    coords: dict[str, tuple[float, float]] = {}
    if villages_meta:
        for vid, meta in villages_meta.items():
            if meta.get("lat") is not None and meta.get("lng") is not None:
                coords[vid] = (float(meta["lat"]), float(meta["lng"]))
    for c in cases:
        vid = str(c["village_id"])
        if vid not in coords and c.get("lat") is not None and c.get("lng") is not None:
            coords[vid] = (float(c["lat"]), float(c["lng"]))

    # Build time buckets: baseline windows W_1..W_n followed by active window
    # Bucket 0 is oldest baseline window, bucket n_base is the active window [start_date, end_date]
    windows: list[tuple[date, date]] = []
    for k in range(n_base, -1, -1):
        w_end = end_date - timedelta(days=k * win_days)
        w_start = w_end - timedelta(days=win_days - 1)
        windows.append((w_start, w_end))

    weekly_totals: list[dict[str, Any]] = []
    village_window_syndrome_counts: dict[tuple[int, str, str], int] = defaultdict(int)
    village_window_totals: dict[tuple[int, str], int] = defaultdict(int)
    active_cases_by_vs: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)

    for w_idx, (ws, we) in enumerate(windows):
        w_count = 0
        for c in cases:
            d = c["_parsed_date"]
            if ws <= d <= we:
                w_count += 1
                vid = str(c["village_id"])
                sgroup = c.get("syndrome_group") or c.get("condition_id")
                village_window_totals[(w_idx, vid)] += 1
                if sgroup not in EXCLUDED_SYNDROME_GROUPS:
                    village_window_syndrome_counts[(w_idx, vid, str(sgroup))] += 1
                    if w_idx == n_base:
                        active_cases_by_vs[(vid, str(sgroup))].append(c)
        weekly_totals.append(
            {
                "window_index": w_idx + 1,
                "window_start": ws.isoformat(),
                "window_end": we.isoformat(),
                "total_cases": w_count,
                "is_active_window": w_idx == n_base,
            }
        )

    # Village summary in active window + total across all tracked windows
    all_villages = sorted({str(c["village_id"]) for c in cases} | set((villages_meta or {}).keys()))
    village_summary: dict[str, Any] = {}
    for vid in all_villages:
        active_cnt = village_window_totals[(n_base, vid)]
        total_cnt = sum(village_window_totals[(wi, vid)] for wi in range(len(windows)))
        base_avg = sum(village_window_totals[(wi, vid)] for wi in range(n_base)) / max(n_base, 1)
        village_summary[vid] = {
            "active_window_cases": active_cnt,
            "total_tracked_cases": total_cnt,
            "baseline_avg_cases": round(base_avg, 2),
        }

    # Evaluate village-syndrome triggers & spatial clusters in active window
    alerts: list[dict[str, Any]] = []
    alerted_vs: set[tuple[str, str]] = set()
    clusters: list[dict[str, Any]] = []

    active_syndromes = sorted({sg for (_, sg) in active_cases_by_vs.keys()})
    for sg in active_syndromes:
        villages_with_sg = sorted([v for (v, s) in active_cases_by_vs.keys() if s == sg])

        # Build connected spatial clusters for this syndrome within max_cluster_distance_km
        visited: set[str] = set()
        for root_v in villages_with_sg:
            if root_v in visited:
                continue
            component = [root_v]
            visited.add(root_v)
            queue = [root_v]
            while queue:
                curr = queue.pop(0)
                if curr not in coords:
                    continue
                for other in villages_with_sg:
                    if other in visited or other not in coords:
                        continue
                    dist = haversine_km(*coords[curr], *coords[other])
                    if dist <= float(cfg["max_cluster_distance_km"]):
                        visited.add(other)
                        component.append(other)
                        queue.append(other)
            component.sort()
            comp_cases = []
            for v in component:
                comp_cases.extend(active_cases_by_vs[(v, sg)])
            if len(component) > 1 or len(comp_cases) >= int(cfg["min_alert_cases"]):
                clusters.append(
                    {
                        "syndrome_group": sg,
                        "villages": component,
                        "case_count": len(comp_cases),
                        "supporting_case_ids": [str(c["visit_id"]) for c in comp_cases],
                    }
                )

        # Single-village and adjacent-village alert evaluation
        # First pass: evaluate each village in the syndrome group
        candidate_rows: list[dict[str, Any]] = []
        for vid in villages_with_sg:
            v_cases = active_cases_by_vs[(vid, sg)]
            case_count = len(v_cases)
            base_sum = sum(village_window_syndrome_counts[(wi, vid, sg)] for wi in range(n_base))
            baseline_avg = base_sum / max(n_base, 1)
            eff_baseline = max(baseline_avg, float(cfg["min_baseline_floor"]))
            ratio = case_count / eff_baseline

            adjacent_matches: list[str] = []
            if vid in coords:
                for other in villages_with_sg:
                    if other == vid or other not in coords:
                        continue
                    if haversine_km(*coords[vid], *coords[other]) <= float(cfg["max_cluster_distance_km"]):
                        if len(active_cases_by_vs[(other, sg)]) >= int(cfg["min_adjacent_cases"]):
                            adjacent_matches.append(other)

            adjacent_cases_count = sum(len(active_cases_by_vs[(ov, sg)]) for ov in adjacent_matches)
            combined_count = case_count + adjacent_cases_count
            combined_base = eff_baseline + sum(
                max(
                    sum(village_window_syndrome_counts[(wi, ov, sg)] for wi in range(n_base)) / max(n_base, 1),
                    float(cfg["min_baseline_floor"]),
                )
                for ov in adjacent_matches
            )

            single_village_trigger = (
                case_count >= int(cfg["min_alert_cases"])
                and ratio >= float(cfg["baseline_multiplier"])
            )
            adjacent_cluster_trigger = (
                bool(adjacent_matches)
                and case_count >= int(cfg["min_adjacent_cases"])
                and combined_count >= int(cfg["min_combined_cluster_cases"])
                and (combined_count / combined_base) >= float(cfg["baseline_multiplier"])
            )

            candidate_rows.append(
                {
                    "vid": vid,
                    "v_cases": v_cases,
                    "case_count": case_count,
                    "baseline_avg": baseline_avg,
                    "eff_baseline": eff_baseline,
                    "ratio": ratio,
                    "adjacent_matches": sorted(adjacent_matches),
                    "combined_count": combined_count,
                    "single_trigger": single_village_trigger,
                    "adjacent_trigger": adjacent_cluster_trigger,
                }
            )

        single_triggered_vids = {r["vid"] for r in candidate_rows if r["single_trigger"]}
        emitted_cluster_groups: set[frozenset[str]] = set()

        # Sort highest-count village first so cluster alerts anchor on the primary hotspot
        candidate_rows.sort(key=lambda r: (-r["case_count"], r["vid"]))

        for row in candidate_rows:
            vid = row["vid"]
            if not (row["single_trigger"] or row["adjacent_trigger"]):
                continue

            # Do not emit a duplicate cluster alert for a satellite village when an adjacent
            # hotspot already fired a single-village alert or a cluster alert for this group.
            cluster_set = frozenset([vid, *row["adjacent_matches"]])
            if not row["single_trigger"]:
                if any(ov in single_triggered_vids for ov in row["adjacent_matches"]):
                    continue
                if cluster_set in emitted_cluster_groups:
                    continue
                emitted_cluster_groups.add(cluster_set)

            reason_codes = ["above_baseline", "spatial_concentration", "similar_symptoms"]
            supporting = list(row["v_cases"])
            if row["adjacent_matches"]:
                reason_codes.append("adjacent_village_cluster")
                for ov in row["adjacent_matches"]:
                    supporting.extend(active_cases_by_vs[(ov, sg)])
            supporting_ids = sorted({str(c["visit_id"]) for c in supporting})
            alerted_vs.add((vid, sg))
            alerts.append(
                {
                    "status": "potential_outbreak_pattern",
                    "village_id": vid,
                    "related_villages": row["adjacent_matches"],
                    "window_start": start_date.isoformat(),
                    "window_end": end_date.isoformat(),
                    "case_count": row["case_count"],
                    "cluster_total_count": row["combined_count"] if row["adjacent_matches"] else row["case_count"],
                    "baseline_count": round(row["baseline_avg"], 2),
                    "effective_baseline": round(row["eff_baseline"], 2),
                    "baseline_ratio": round(row["ratio"], 2),
                    "condition_group": sg,
                    "reason_codes": reason_codes,
                    "supporting_case_ids": supporting_ids,
                    "notice": cfg["notice"],
                }
            )

    alerts.sort(key=lambda a: (-a["case_count"], a["village_id"], a["condition_group"]))
    overall_status = "potential_outbreak_pattern" if alerts else "no_alert"

    return {
        "data_label": "DEMO / SIMULATED DATA",
        "overall_status": overall_status,
        "window_start": start_date.isoformat(),
        "window_end": end_date.isoformat(),
        "dedup_stats": dedup_stats,
        "weekly_trend": weekly_totals,
        "village_summary": village_summary,
        "clusters": clusters,
        "alerts": alerts,
    }


def run_scenarios_file(scenarios_path: Path) -> dict[str, Any]:
    """Run all scenarios in a JSON bundle and return outputs keyed by scenario_id."""
    with scenarios_path.open("r", encoding="utf-8") as f:
        bundle = json.load(f)
    outputs: dict[str, Any] = {}
    for sc in bundle["scenarios"]:
        outputs[sc["scenario_id"]] = analyze_community_patterns(
            visits=sc["visits"],
            window_end=sc["window_end"],
            villages_meta=sc.get("villages"),
            config=sc.get("config"),
        )
    return outputs
