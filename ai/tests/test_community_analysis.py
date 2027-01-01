"""Fixture-driven tests for GramCare Deliverable B community pattern analysis."""

from __future__ import annotations

import json
import sys
from pathlib import Path

AI_DIR = Path(__file__).resolve().parents[1]
CA_DIR = AI_DIR / "community_analysis"
if str(CA_DIR) not in sys.path:
    sys.path.insert(0, str(CA_DIR))

from reference_implementation import analyze_community_patterns, run_scenarios_file  # noqa: E402


def test_all_community_scenarios_match_expected() -> None:
    scenarios_path = CA_DIR / "test_scenarios.json"
    expected_path = CA_DIR / "expected_alerts.json"

    actual = run_scenarios_file(scenarios_path)
    with expected_path.open("r", encoding="utf-8") as f:
        expected = json.load(f)

    assert actual == expected


def test_canonical_demo_scenario_oracle() -> None:
    with (CA_DIR / "test_scenarios.json").open("r", encoding="utf-8") as f:
        bundle = json.load(f)
    demo = next(s for s in bundle["scenarios"] if s["scenario_id"] == "canonical_demo_scenario")

    res = analyze_community_patterns(demo["visits"], demo["window_end"], demo["villages"])
    weekly_counts = [w["total_cases"] for w in res["weekly_trend"][-3:]]
    assert weekly_counts == [5, 7, 15]

    vs = res["village_summary"]
    assert vs["village_a"]["total_tracked_cases"] == 3
    assert vs["village_b"]["total_tracked_cases"] == 4
    assert vs["village_c"]["total_tracked_cases"] == 18
    assert vs["village_d"]["total_tracked_cases"] == 2

    assert res["overall_status"] == "potential_outbreak_pattern"
    assert len(res["alerts"]) == 1
    alert = res["alerts"][0]
    assert alert["village_id"] == "village_c"
    assert alert["related_villages"] == ["village_d"]
    assert "adjacent_village_cluster" in alert["reason_codes"]
    assert "simulated potential pattern" in alert["notice"].lower()


def test_order_invariance_and_repeat_visit_modes() -> None:
    with (CA_DIR / "test_scenarios.json").open("r", encoding="utf-8") as f:
        bundle = json.load(f)
    edge = next(s for s in bundle["scenarios"] if s["scenario_id"] == "sync_and_hygiene_edge_cases")

    forward = analyze_community_patterns(edge["visits"], edge["window_end"], edge["villages"])
    reversed_res = analyze_community_patterns(list(reversed(edge["visits"])), edge["window_end"], edge["villages"])
    assert forward == reversed_res

    all_visits_res = analyze_community_patterns(
        edge["visits"],
        edge["window_end"],
        edge["villages"],
        config={"count_mode": "all_visits"},
    )
    assert all_visits_res["dedup_stats"]["active_cases"] == forward["dedup_stats"]["active_cases"] + 1
