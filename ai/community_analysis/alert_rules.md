# GramCare — Community Pattern Analysis & Potential Alert Rules

> **Notice:** All thresholds and parameters below are **explainable, demonstration-tuned parameters** for simulated prototype data (`DEMO / SIMULATED DATA`). They are **not** clinically or epidemiologically validated public-health thresholds. Alerts indicate **potential** patterns requiring human investigation by medical officers.

## 1. Input Record Contract (Synchronized Visits)

Each record ingested from PostgreSQL (`visits` / `health_records` joined with `villages`) provides:

| Field | Type | Required | Description |
|---|---|---|---|
| `visit_id` | `string` | Yes | Unique encounter identifier |
| `patient_id` | `string` | Yes | Pseudonymous patient identifier |
| `visit_date` | `string` (`YYYY-MM-DD`) | Yes | Encounter / onset date |
| `synced_at` | `string` (ISO-8601) | No | Synchronization timestamp (used for deterministic last-write-wins on `corrected` records and late-sync reporting) |
| `village_id` | `string` | Yes | Village identifier |
| `lat`, `lng` | `number \| null` | No | Optional village coordinates in decimal degrees |
| `condition_id` | `string \| null` | No | Top predicted condition ID from Deliverable A (`"uncertain"` / `null` if abstained) |
| `syndrome_group` | `string \| null` | No | Syndrome family (`respiratory_infection`, `gastrointestinal_infection`, `vector_borne_febrile`, `urinary_infection`) |
| `dedup_status` | `string` | No | `"unique"` (default), `"duplicate"`, `"corrected"`, or `"deleted"` |

## 2. Deterministic Deduplication & Data Hygiene Rules

1. **Duplicate Sync Filtering:**
   - Exclude any record where `dedup_status == "duplicate"`.
   - Group remaining records by `visit_id`: if the same `visit_id` was uploaded multiple times, retain only the latest entry ordered by `(synced_at, visit_date)`.
2. **Corrected / Deleted Visits:**
   - After resolving the latest state per `visit_id`, exclude any record whose resolved `dedup_status == "deleted"`.
3. **Repeat Patient Visits (`count_mode`):**
   - Default `count_mode = "unique_episodes"`: if the same `patient_id` has multiple visits for the **same `syndrome_group`** within `repeat_visit_window_days = 7`, only the earliest visit in that 7-day episode is counted toward epidemiological totals (preventing follow-up visits from inflating outbreak counts).
   - Alternative `count_mode = "all_visits"` counts every deduplicated visit separately.
4. **Missing Coordinates:**
   - Visits with `lat = null` or `lng = null` remain fully counted in **time trends**, **village counts**, and **single-village alerts**. They simply cannot participate in inter-village Haversine distance clustering.
5. **Late Sync:**
   - Records are bucketed by `visit_date` (not `synced_at`), ensuring delayed offline uploads update historical windows deterministically without distorting current-week trends.

## 3. Three-Dimension Analysis Pipeline

### 3.1 Time Trends
- Aggregate active cases by week (`7-day` buckets ending at `window_end`, or `baseline_weeks = 3` prior 7-day buckets).
- Compute per-village and community-wide moving baseline:
  $$\text{baseline\_count} = \frac{1}{W} \sum_{w=1}^{W} \text{cases}_{w}$$
  with a small-count denominator floor `min_baseline_floor = 2.0` so noisy `0 -> 2` fluctuations do not trigger false alarms.

### 3.2 Location Concentration & Symptom Similarity
- Within the active window `[window_start, window_end]` (`7` days inclusive), group cases by `(village_id, syndrome_group)`.
- Cases with `syndrome_group` in `{null, "uncertain", "insufficient_information", "unknown"}` are excluded from same-syndrome cluster formation (so unclassifiable encounters do not create spurious mixed clusters).
- **Village alert trigger** fires for `(village_id, syndrome_group)` when **all** hold:
  1. `case_count >= min_alert_cases` (`6` cases in the 7-day window),
  2. `case_count >= max(baseline_count, min_baseline_floor) * baseline_multiplier` (`2.0x`),
  3. `village_share >= min_village_syndrome_purity` or homogeneous `syndrome_group` (`>= 6` matching cases).

### 3.3 Similar-Case Spatio-Temporal Clustering (Adjacent Villages)
- Villages sharing the same `syndrome_group` in `[window_start, window_end]` whose coordinates are within `max_cluster_distance_km = 10.0` km (Haversine distance) are linked into a candidate cluster.
- When an alert village has at least one adjacent village with `>= min_adjacent_cases` (`2`) matching cases within `10.0` km, `"adjacent_village_cluster"` is added to `reason_codes` and `related_villages` lists the neighboring villages.
- Even if two adjacent villages individually sit below `min_alert_cases` (e.g., `5` + `4` = `9` cases within `10 km`), if their combined cluster total `>= min_cluster_cases` (`8`) and exceeds their combined moving baseline by `>= 2.0x`, an adjacent-cluster alert is emitted on the primary village.

## 4. Node.js / PostgreSQL Porting Notes

This logic translates directly to two lightweight PostgreSQL CTEs + a small Node.js aggregator:
- **CTE 1 (`deduped_visits`)**: `SELECT DISTINCT ON (visit_id) ... ORDER BY visit_id, synced_at DESC` filtered by `dedup_status NOT IN ('duplicate', 'deleted')`.
- **CTE 2 (`episodes`)**: `LAG(visit_date) OVER (PARTITION BY patient_id, syndrome_group ORDER BY visit_date)` to collapse repeat visits within 7 days.
- **Aggregation**: `GROUP BY village_id, syndrome_group` across `visit_date BETWEEN window_start AND window_end` vs prior 3-week moving average, followed by Haversine distance check across village centroids (`villages` table) in Node.js.
