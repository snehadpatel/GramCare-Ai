-- Reference PostgreSQL CTEs mirroring ai/community_analysis/alert_rules.md
-- Parameters: $1 = window_end (DATE), $2 = window_days (INT, 7), $3 = baseline_windows (INT, 3)

WITH deduped_visits AS (
    SELECT DISTINCT ON (v.visit_id)
        v.visit_id,
        v.patient_id,
        v.village_id,
        v.visit_date,
        v.predicted_condition_id,
        COALESCE(v.syndrome_group, v.predicted_condition_id, 'unknown') AS syndrome_group,
        v.dedup_status,
        v.synced_at
    FROM visits v
    WHERE LOWER(v.dedup_status) NOT IN ('duplicate', 'deleted')
    ORDER BY v.visit_id, v.synced_at DESC
),
ordered_episodes AS (
    SELECT
        dv.*,
        LAG(dv.visit_date) OVER (
            PARTITION BY dv.patient_id, dv.syndrome_group
            ORDER BY dv.visit_date, dv.visit_id
        ) AS prev_episode_date
    FROM deduped_visits dv
),
unique_episodes AS (
    SELECT *
    FROM ordered_episodes
    WHERE prev_episode_date IS NULL
       OR (visit_date - prev_episode_date) >= 7
),
windowed AS (
    SELECT
        ue.*,
        CASE
            WHEN ue.visit_date BETWEEN ($1::date - ($2 - 1)) AND $1::date THEN 'active'
            WHEN ue.visit_date BETWEEN ($1::date - ($2 * ($3 + 1) - 1)) AND ($1::date - $2) THEN 'baseline'
            ELSE 'outside'
        END AS bucket
    FROM unique_episodes ue
)
SELECT
    village_id,
    syndrome_group,
    COUNT(*) FILTER (WHERE bucket = 'active') AS active_case_count,
    ROUND(COALESCE(COUNT(*) FILTER (WHERE bucket = 'baseline')::numeric / NULLIF($3, 0), 0), 2) AS baseline_avg_count
FROM windowed
WHERE bucket IN ('active', 'baseline')
  AND syndrome_group NOT IN ('', 'uncertain', 'insufficient_information', 'unknown')
GROUP BY village_id, syndrome_group
ORDER BY active_case_count DESC, village_id, syndrome_group;
