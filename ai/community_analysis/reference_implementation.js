/**
 * Explainable community-level trend, clustering, and potential outbreak pattern analysis.
 * Direct Node.js ES module port of ai/community_analysis/reference_implementation.py.
 */

import fs from "node:fs";

export const DEFAULT_CONFIG = Object.freeze({
  window_days: 7,
  baseline_windows: 3,
  repeat_visit_window_days: 7,
  count_mode: "unique_episodes", // or "all_visits"
  min_baseline_floor: 2.0,
  baseline_multiplier: 2.0,
  min_alert_cases: 6,
  min_adjacent_cases: 2,
  min_combined_cluster_cases: 8,
  max_cluster_distance_km: 10.0,
  notice: "Simulated potential pattern; human investigation required",
});

const EXCLUDED_SYNDROME_GROUPS = new Set([
  "",
  "uncertain",
  "insufficient_information",
  "unknown",
  null,
  undefined,
]);

function roundTo(val, decimals) {
  const factor = 10 ** decimals;
  return Math.round((val + Number.EPSILON) * factor) / factor;
}

function parseIsoDateUtc(val) {
  const datePart = String(val).slice(0, 10);
  const [y, m, d] = datePart.split("-").map(Number);
  return Date.UTC(y, m - 1, d);
}

function formatUtcDate(ms) {
  return new Date(ms).toISOString().slice(0, 10);
}

function addDaysUtc(ms, days) {
  return ms + days * 86400000;
}

export function haversineKm(lat1, lng1, lat2, lng2) {
  const r = 6371.0;
  const toRad = (deg) => (deg * Math.PI) / 180.0;
  const phi1 = toRad(lat1);
  const phi2 = toRad(lat2);
  const dphi = toRad(lat2 - lat1);
  const dlambda = toRad(lng2 - lng1);
  const a =
    Math.sin(dphi / 2.0) ** 2 +
    Math.cos(phi1) * Math.cos(phi2) * Math.sin(dlambda / 2.0) ** 2;
  return 2.0 * r * Math.atan2(Math.sqrt(a), Math.sqrt(1.0 - a));
}

export function deduplicateVisits(
  visits,
  { countMode = "unique_episodes", repeatVisitWindowDays = 7 } = {}
) {
  if (countMode !== "unique_episodes" && countMode !== "all_visits") {
    throw new Error(`Unsupported count_mode: ${JSON.stringify(countMode)}`);
  }

  const stats = {
    raw_records: visits.length,
    skipped_duplicate_status: 0,
    collapsed_duplicate_visit_id: 0,
    excluded_deleted: 0,
    collapsed_repeat_patient_visits: 0,
    active_cases: 0,
  };

  const byVisitId = new Map();
  for (const rec of visits) {
    const status = String(rec.dedup_status || "unique").toLowerCase();
    if (status === "duplicate") {
      stats.skipped_duplicate_status += 1;
      continue;
    }
    const vid = String(rec.visit_id);
    const syncedKey = String(rec.synced_at || rec.visit_date || "");
    if (byVisitId.has(vid)) {
      stats.collapsed_duplicate_visit_id += 1;
      const prev = byVisitId.get(vid);
      const prevKey = String(prev.synced_at || prev.visit_date || "");
      if (syncedKey >= prevKey) {
        byVisitId.set(vid, { ...rec });
      }
    } else {
      byVisitId.set(vid, { ...rec });
    }
  }

  const active = [];
  for (const rec of byVisitId.values()) {
    if (String(rec.dedup_status || "unique").toLowerCase() === "deleted") {
      stats.excluded_deleted += 1;
      continue;
    }
    rec._parsedDateMs = parseIsoDateUtc(rec.visit_date);
    active.push(rec);
  }

  active.sort((a, b) => {
    if (a._parsedDateMs !== b._parsedDateMs) {
      return a._parsedDateMs - b._parsedDateMs;
    }
    return String(a.visit_id).localeCompare(String(b.visit_id));
  });

  if (countMode === "all_visits") {
    stats.active_cases = active.length;
    return { cases: active, stats };
  }

  const lastSeen = new Map();
  const episodes = [];
  for (const rec of active) {
    const pid = String(rec.patient_id);
    const sgroup = String(rec.syndrome_group || rec.condition_id || "unknown");
    const key = `${pid}::${sgroup}`;
    const vdateMs = rec._parsedDateMs;
    if (lastSeen.has(key)) {
      const diffDays = (vdateMs - lastSeen.get(key)) / 86400000;
      if (diffDays < repeatVisitWindowDays) {
        stats.collapsed_repeat_patient_visits += 1;
        continue;
      }
    }
    lastSeen.set(key, vdateMs);
    episodes.push(rec);
  }

  stats.active_cases = episodes.length;
  return { cases: episodes, stats };
}

export function analyzeCommunityPatterns({
  visits,
  windowEnd,
  villagesMeta = null,
  config = null,
}) {
  const cfg = { ...DEFAULT_CONFIG, ...(config || {}) };
  const endDateMs = parseIsoDateUtc(windowEnd);
  const winDays = Number(cfg.window_days);
  const nBase = Number(cfg.baseline_windows);
  const startDateMs = addDaysUtc(endDateMs, -(winDays - 1));

  const { cases, stats: dedupStats } = deduplicateVisits(visits, {
    countMode: String(cfg.count_mode),
    repeatVisitWindowDays: Number(cfg.repeat_visit_window_days),
  });

  const coords = new Map();
  if (villagesMeta) {
    for (const [vid, meta] of Object.entries(villagesMeta)) {
      if (meta && meta.lat != null && meta.lng != null) {
        coords.set(vid, [Number(meta.lat), Number(meta.lng)]);
      }
    }
  }
  for (const c of cases) {
    const vid = String(c.village_id);
    if (!coords.has(vid) && c.lat != null && c.lng != null) {
      coords.set(vid, [Number(c.lat), Number(c.lng)]);
    }
  }

  const windows = [];
  for (let k = nBase; k >= 0; k -= 1) {
    const wEnd = addDaysUtc(endDateMs, -k * winDays);
    const wStart = addDaysUtc(wEnd, -(winDays - 1));
    windows.push([wStart, wEnd]);
  }

  const weeklyTotals = [];
  const villageWindowSyndromeCounts = new Map();
  const villageWindowTotals = new Map();
  const activeCasesByVs = new Map();

  for (let wIdx = 0; wIdx < windows.length; wIdx += 1) {
    const [ws, we] = windows[wIdx];
    let wCount = 0;
    for (const c of cases) {
      const d = c._parsedDateMs;
      if (d >= ws && d <= we) {
        wCount += 1;
        const vid = String(c.village_id);
        const sgroup = c.syndrome_group || c.condition_id;
        const vtKey = `${wIdx}::${vid}`;
        villageWindowTotals.set(vtKey, (villageWindowTotals.get(vtKey) || 0) + 1);

        if (!EXCLUDED_SYNDROME_GROUPS.has(sgroup)) {
          const sgStr = String(sgroup);
          const vwsKey = `${wIdx}::${vid}::${sgStr}`;
          villageWindowSyndromeCounts.set(
            vwsKey,
            (villageWindowSyndromeCounts.get(vwsKey) || 0) + 1
          );
          if (wIdx === nBase) {
            const vsKey = `${vid}::${sgStr}`;
            if (!activeCasesByVs.has(vsKey)) activeCasesByVs.set(vsKey, []);
            activeCasesByVs.get(vsKey).push(c);
          }
        }
      }
    }
    weeklyTotals.push({
      window_index: wIdx + 1,
      window_start: formatUtcDate(ws),
      window_end: formatUtcDate(we),
      total_cases: wCount,
      is_active_window: wIdx === nBase,
    });
  }

  const allVillageSet = new Set([
    ...cases.map((c) => String(c.village_id)),
    ...Object.keys(villagesMeta || {}),
  ]);
  const allVillages = Array.from(allVillageSet).sort();

  const villageSummary = {};
  for (const vid of allVillages) {
    const activeCnt = villageWindowTotals.get(`${nBase}::${vid}`) || 0;
    let totalCnt = 0;
    for (let wi = 0; wi < windows.length; wi += 1) {
      totalCnt += villageWindowTotals.get(`${wi}::${vid}`) || 0;
    }
    let baseSum = 0;
    for (let wi = 0; wi < nBase; wi += 1) {
      baseSum += villageWindowTotals.get(`${wi}::${vid}`) || 0;
    }
    const baseAvg = baseSum / Math.max(nBase, 1);
    villageSummary[vid] = {
      active_window_cases: activeCnt,
      total_tracked_cases: totalCnt,
      baseline_avg_cases: roundTo(baseAvg, 2),
    };
  }

  const alerts = [];
  const clusters = [];
  const activeSyndromes = Array.from(
    new Set(Array.from(activeCasesByVs.keys()).map((k) => k.split("::")[1]))
  ).sort();

  for (const sg of activeSyndromes) {
    const villagesWithSg = Array.from(activeCasesByVs.keys())
      .filter((k) => k.endsWith(`::${sg}`))
      .map((k) => k.split("::")[0])
      .sort();

    // Spatial clusters
    const visited = new Set();
    for (const rootV of villagesWithSg) {
      if (visited.has(rootV)) continue;
      const component = [rootV];
      visited.add(rootV);
      const queue = [rootV];
      while (queue.length > 0) {
        const curr = queue.shift();
        if (!coords.has(curr)) continue;
        const [cLat, cLng] = coords.get(curr);
        for (const other of villagesWithSg) {
          if (visited.has(other) || !coords.has(other)) continue;
          const [oLat, oLng] = coords.get(other);
          if (haversineKm(cLat, cLng, oLat, oLng) <= Number(cfg.max_cluster_distance_km)) {
            visited.add(other);
            component.push(other);
            queue.push(other);
          }
        }
      }
      component.sort();
      const compCases = [];
      for (const v of component) {
        compCases.push(...(activeCasesByVs.get(`${v}::${sg}`) || []));
      }
      if (component.length > 1 || compCases.length >= Number(cfg.min_alert_cases)) {
        clusters.push({
          syndrome_group: sg,
          villages: component,
          case_count: compCases.length,
          supporting_case_ids: compCases.map((c) => String(c.visit_id)),
        });
      }
    }

    // Single-village & adjacent-village alerts
    const candidateRows = [];
    for (const vid of villagesWithSg) {
      const vCases = activeCasesByVs.get(`${vid}::${sg}`) || [];
      const caseCount = vCases.length;
      let baseSum = 0;
      for (let wi = 0; wi < nBase; wi += 1) {
        baseSum += villageWindowSyndromeCounts.get(`${wi}::${vid}::${sg}`) || 0;
      }
      const baselineAvg = baseSum / Math.max(nBase, 1);
      const effBaseline = Math.max(baselineAvg, Number(cfg.min_baseline_floor));
      const ratio = caseCount / effBaseline;

      const adjacentMatches = [];
      if (coords.has(vid)) {
        const [vLat, vLng] = coords.get(vid);
        for (const other of villagesWithSg) {
          if (other === vid || !coords.has(other)) continue;
          const [oLat, oLng] = coords.get(other);
          if (haversineKm(vLat, vLng, oLat, oLng) <= Number(cfg.max_cluster_distance_km)) {
            if ((activeCasesByVs.get(`${other}::${sg}`) || []).length >= Number(cfg.min_adjacent_cases)) {
              adjacentMatches.push(other);
            }
          }
        }
      }
      adjacentMatches.sort();

      let adjacentCasesCount = 0;
      let adjacentBaseSum = 0;
      for (const ov of adjacentMatches) {
        adjacentCasesCount += (activeCasesByVs.get(`${ov}::${sg}`) || []).length;
        let obSum = 0;
        for (let wi = 0; wi < nBase; wi += 1) {
          obSum += villageWindowSyndromeCounts.get(`${wi}::${ov}::${sg}`) || 0;
        }
        adjacentBaseSum += Math.max(obSum / Math.max(nBase, 1), Number(cfg.min_baseline_floor));
      }

      const combinedCount = caseCount + adjacentCasesCount;
      const combinedBase = effBaseline + adjacentBaseSum;

      const singleTrigger =
        caseCount >= Number(cfg.min_alert_cases) && ratio >= Number(cfg.baseline_multiplier);
      const adjacentTrigger =
        adjacentMatches.length > 0 &&
        caseCount >= Number(cfg.min_adjacent_cases) &&
        combinedCount >= Number(cfg.min_combined_cluster_cases) &&
        combinedCount / combinedBase >= Number(cfg.baseline_multiplier);

      candidateRows.push({
        vid,
        vCases,
        caseCount,
        baselineAvg,
        effBaseline,
        ratio,
        adjacentMatches,
        combinedCount,
        singleTrigger,
        adjacentTrigger,
      });
    }

    const singleTriggeredVids = new Set(
      candidateRows.filter((r) => r.singleTrigger).map((r) => r.vid)
    );
    const emittedClusterKeys = new Set();

    candidateRows.sort((a, b) => {
      if (b.caseCount !== a.caseCount) return b.caseCount - a.caseCount;
      return a.vid.localeCompare(b.vid);
    });

    for (const row of candidateRows) {
      if (!row.singleTrigger && !row.adjacentTrigger) continue;
      const clusterKey = [row.vid, ...row.adjacentMatches].sort().join("|");
      if (!row.singleTrigger) {
        if (row.adjacentMatches.some((ov) => singleTriggeredVids.has(ov))) continue;
        if (emittedClusterKeys.has(clusterKey)) continue;
        emittedClusterKeys.add(clusterKey);
      }

      const reasonCodes = ["above_baseline", "spatial_concentration", "similar_symptoms"];
      const supporting = [...row.vCases];
      if (row.adjacentMatches.length > 0) {
        reasonCodes.push("adjacent_village_cluster");
        for (const ov of row.adjacentMatches) {
          supporting.push(...(activeCasesByVs.get(`${ov}::${sg}`) || []));
        }
      }
      const supportingIds = Array.from(new Set(supporting.map((c) => String(c.visit_id)))).sort();
      alerts.push({
        status: "potential_outbreak_pattern",
        village_id: row.vid,
        related_villages: row.adjacentMatches,
        window_start: formatUtcDate(startDateMs),
        window_end: formatUtcDate(endDateMs),
        case_count: row.caseCount,
        cluster_total_count: row.adjacentMatches.length > 0 ? row.combinedCount : row.caseCount,
        baseline_count: roundTo(row.baselineAvg, 2),
        effective_baseline: roundTo(row.effBaseline, 2),
        baseline_ratio: roundTo(row.ratio, 2),
        condition_group: sg,
        reason_codes: reasonCodes,
        supporting_case_ids: supportingIds,
        notice: cfg.notice,
      });
    }
  }

  alerts.sort((a, b) => {
    if (b.case_count !== a.case_count) return b.case_count - a.case_count;
    if (a.village_id !== b.village_id) return a.village_id.localeCompare(b.village_id);
    return a.condition_group.localeCompare(b.condition_group);
  });

  return {
    data_label: "DEMO / SIMULATED DATA",
    overall_status: alerts.length > 0 ? "potential_outbreak_pattern" : "no_alert",
    window_start: formatUtcDate(startDateMs),
    window_end: formatUtcDate(endDateMs),
    dedup_stats: dedupStats,
    weekly_trend: weeklyTotals,
    village_summary: villageSummary,
    clusters,
    alerts,
  };
}

export function runScenariosFile(scenariosPath) {
  const bundle = JSON.parse(fs.readFileSync(scenariosPath, "utf-8"));
  const outputs = {};
  for (const sc of bundle.scenarios) {
    outputs[sc.scenario_id] = analyzeCommunityPatterns({
      visits: sc.visits,
      windowEnd: sc.window_end,
      villagesMeta: sc.villages || null,
      config: sc.config || null,
    });
  }
  return outputs;
}
