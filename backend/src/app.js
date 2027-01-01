/**
 * GramCare Node.js + Express API application.
 * Serves offline visit synchronization, community outbreak pattern analytics,
 * medical officer alert review, WHO surveillance context, and ML contracts.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import cors from "cors";
import express from "express";

import { analyzeCommunityPatterns } from "../../ai/community_analysis/reference_implementation.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
export const REPO_ROOT = path.resolve(__dirname, "..", "..");

const ALLOWED_REVIEW_STATUSES = new Set(["under_review", "acknowledged", "closed"]);

function readJson(filePath) {
  return JSON.parse(fs.readFileSync(filePath, "utf-8"));
}

function resolveWindowEnd(reqWindowEnd, visits, fallbackWindowEnd) {
  if (reqWindowEnd && /^\d{4}-\d{2}-\d{2}$/.test(String(reqWindowEnd))) {
    return String(reqWindowEnd);
  }
  if (visits.length > 0) {
    let maxDate = String(visits[0].visit_date).slice(0, 10);
    for (const v of visits) {
      const d = String(v.visit_date).slice(0, 10);
      if (d > maxDate) maxDate = d;
    }
    return maxDate;
  }
  return fallbackWindowEnd || new Date().toISOString().slice(0, 10);
}

function validateVisitRecord(v, idx) {
  if (!v || typeof v !== "object") {
    return `visits[${idx}] must be an object`;
  }
  for (const field of ["visit_id", "patient_id", "village_id", "visit_date"]) {
    if (!v[field] || String(v[field]).trim() === "") {
      return `visits[${idx}].${field} is required`;
    }
  }
  if (!/^\d{4}-\d{2}-\d{2}/.test(String(v.visit_date))) {
    return `visits[${idx}].visit_date must be ISO YYYY-MM-DD`;
  }
  return null;
}

export function createApp({
  store,
  repoRoot = REPO_ROOT,
  apiToken = process.env.GRAMCARE_API_TOKEN || "",
  defaultWindowEnd = "2026-12-07",
} = {}) {
  const app = express();
  app.use(cors());
  app.use(express.json({ limit: "2mb" }));

  const contractsDir = path.join(repoRoot, "ai", "contracts");
  const whoDir = path.join(repoRoot, "data", "who_surveillance");

  function requireAuth(req, res, next) {
    if (!apiToken) return next();
    const header = req.headers.authorization || "";
    if (header !== `Bearer ${apiToken}`) {
      return res.status(401).json({ error: "Unauthorized: valid Bearer token required" });
    }
    return next();
  }

  async function computeLiveAnalysis(reqWindowEnd) {
    const visits = await store.listVisitsForAnalysis();
    const villagesList = await store.listVillages();
    const villagesMeta = Object.fromEntries(villagesList.map((v) => [v.village_id, v]));
    const windowEnd = resolveWindowEnd(reqWindowEnd, visits, defaultWindowEnd);
    const analysis = analyzeCommunityPatterns({
      visits,
      windowEnd,
      villagesMeta,
    });
    return { analysis, villagesList, windowEnd };
  }

  // Health & contracts
  app.get("/api/health", (_req, res) => {
    const manifest = readJson(path.join(contractsDir, "model_manifest.json"));
    res.json({
      status: "ok",
      storage_mode: store.mode,
      schema_version: manifest.schema_version,
      model_version: manifest.model_version,
      notice: "Decision support prototype; not a medical diagnosis system.",
    });
  });

  app.get("/api/contracts", (_req, res) => {
    res.json({
      features: readJson(path.join(contractsDir, "features.json")),
      conditions: readJson(path.join(contractsDir, "conditions.json")),
      model_manifest: readJson(path.join(contractsDir, "model_manifest.json")),
    });
  });

  // Mobile offline synchronization (FR-HW-06, NFR-02, NFR-03)
  app.post("/api/sync/visits", requireAuth, async (req, res, next) => {
    try {
      const { device_id = "mobile-device", visits } = req.body || {};
      if (!Array.isArray(visits) || visits.length === 0) {
        return res.status(400).json({ error: "'visits' must be a non-empty array" });
      }
      for (let i = 0; i < visits.length; i += 1) {
        const errMsg = validateVisitRecord(visits[i], i);
        if (errMsg) return res.status(400).json({ error: errMsg });
      }

      const results = await store.upsertVisitBatch(visits, String(device_id));
      const { analysis } = await computeLiveAnalysis(req.body.window_end);
      await store.syncGeneratedAlerts(analysis.alerts);
      const alerts = await store.listAlerts();

      return res.status(200).json({
        status: "ok",
        synced_count: results.length,
        results,
        active_alerts_count: alerts.filter((a) => a.status !== "closed").length,
        overall_pattern_status: analysis.overall_status,
      });
    } catch (err) {
      return next(err);
    }
  });

  app.get("/api/sync/logs", async (req, res, next) => {
    try {
      const limit = Math.min(200, Math.max(1, Number(req.query.limit || 50)));
      const logs = await store.listSyncLogs(limit);
      res.json({ count: logs.length, logs });
    } catch (err) {
      next(err);
    }
  });

  // Dashboard & community pattern analytics (FR-CA-01..06, FR-DB-01..06)
  app.get("/api/analytics/overview", async (req, res, next) => {
    try {
      const { analysis, villagesList } = await computeLiveAnalysis(req.query.window_end);
      const alerts = await store.listAlerts();
      const hotspotIds = new Set(analysis.alerts.map((a) => a.village_id));
      res.json({
        data_label: "DEMO / SIMULATED DATA",
        overall_status: analysis.overall_status,
        window_start: analysis.window_start,
        window_end: analysis.window_end,
        totals: {
          active_cases: analysis.dedup_stats.active_cases,
          active_window_cases: analysis.weekly_trend[analysis.weekly_trend.length - 1]?.total_cases || 0,
          villages_monitored: villagesList.length,
          hotspot_villages: hotspotIds.size,
          active_alerts: alerts.filter((a) => a.status !== "closed").length,
        },
        dedup_stats: analysis.dedup_stats,
        weekly_trend: analysis.weekly_trend,
        village_summary: analysis.village_summary,
        clusters: analysis.clusters,
        alerts,
      });
    } catch (err) {
      next(err);
    }
  });

  app.get("/api/analytics/trends", async (req, res, next) => {
    try {
      const { analysis } = await computeLiveAnalysis(req.query.window_end);
      res.json({
        data_label: "DEMO / SIMULATED DATA",
        window_start: analysis.window_start,
        window_end: analysis.window_end,
        weekly_trend: analysis.weekly_trend,
      });
    } catch (err) {
      next(err);
    }
  });

  app.get("/api/analytics/villages", async (req, res, next) => {
    try {
      const { analysis, villagesList } = await computeLiveAnalysis(req.query.window_end);
      const hotspotIds = new Set(analysis.alerts.map((a) => a.village_id));
      const villages = villagesList.map((v) => ({
        ...v,
        ...(analysis.village_summary[v.village_id] || {
          active_window_cases: 0,
          total_tracked_cases: 0,
          baseline_avg_cases: 0,
        }),
        is_potential_hotspot: hotspotIds.has(v.village_id),
      }));
      res.json({
        data_label: "DEMO / SIMULATED DATA",
        window_start: analysis.window_start,
        window_end: analysis.window_end,
        villages,
      });
    } catch (err) {
      next(err);
    }
  });

  app.get("/api/analytics/clusters", async (req, res, next) => {
    try {
      const { analysis } = await computeLiveAnalysis(req.query.window_end);
      res.json({
        data_label: "DEMO / SIMULATED DATA",
        window_start: analysis.window_start,
        window_end: analysis.window_end,
        clusters: analysis.clusters,
      });
    } catch (err) {
      next(err);
    }
  });

  // Official WHO GHO & FluNet surveillance context (strictly separated from local demo data)
  app.get("/api/analytics/who-context", async (req, res, next) => {
    try {
      const country = req.query.country ? String(req.query.country) : null;
      const condition = req.query.condition ? String(req.query.condition) : null;
      const reportedOrEstimated = req.query.reported_or_estimated
        ? String(req.query.reported_or_estimated)
        : null;

      const rows = await store.listReferenceSurveillance({
        country,
        condition,
        reportedOrEstimated,
      });

      const grouped = new Map();
      for (const r of rows) {
        const key = `${r.source}::${r.indicator}::${r.reported_or_estimated}`;
        if (!grouped.has(key)) {
          grouped.set(key, {
            source: r.source,
            indicator: r.indicator,
            condition: r.condition,
            reported_or_estimated: r.reported_or_estimated,
            unit: r.unit,
            countries: new Set(),
            records_count: 0,
            latest_period_end: r.period_end,
            latest_records: [],
          });
        }
        const g = grouped.get(key);
        g.countries.add(r.country_code);
        g.records_count += 1;
        if (r.period_end > g.latest_period_end) g.latest_period_end = r.period_end;
        if (g.latest_records.length < 4) {
          g.latest_records.push({
            country_code: r.country_code,
            period_start: r.period_start,
            period_end: r.period_end,
            value: r.value,
            unit: r.unit,
          });
        }
      }

      const indicators = Array.from(grouped.values()).map((g) => ({
        ...g,
        countries: Array.from(g.countries).sort(),
      }));

      return res.json({
        source: "World Health Organization GHO & FluNet (normalized reference_surveillance table)",
        notice:
          "Country-level surveillance context (reported vs estimated figures strictly separated); cannot validate village alerts or diagnose individual patients.",
        total_records: rows.length,
        reported_records: rows.filter((r) => r.reported_or_estimated === "reported").length,
        estimated_records: rows.filter((r) => r.reported_or_estimated === "estimated").length,
        indicators,
      });
    } catch (err) {
      return next(err);
    }
  });

  // Medical officer alert review & reports (FR-AU-01..05, FR-DB-06)
  app.get("/api/alerts", async (req, res, next) => {
    try {
      const statusFilter = req.query.status ? String(req.query.status) : null;
      const alerts = await store.listAlerts(statusFilter);
      res.json({
        data_label: "DEMO / SIMULATED DATA",
        count: alerts.length,
        alerts,
      });
    } catch (err) {
      next(err);
    }
  });

  app.patch("/api/alerts/:alertId/review", requireAuth, async (req, res, next) => {
    try {
      const role = req.headers["x-gramcare-role"];
      if (role && role !== "medical_officer") {
        return res.status(403).json({ error: "Forbidden: medical_officer role required" });
      }
      const { status, reviewed_by, review_note = null } = req.body || {};
      if (!ALLOWED_REVIEW_STATUSES.has(String(status))) {
        return res.status(400).json({
          error: "status must be one of: under_review, acknowledged, closed",
        });
      }
      if (!reviewed_by || String(reviewed_by).trim() === "") {
        return res.status(400).json({ error: "reviewed_by is required" });
      }
      const updated = await store.reviewAlert(req.params.alertId, {
        status: String(status),
        reviewed_by: String(reviewed_by).trim(),
        review_note: review_note ? String(review_note) : null,
      });
      if (!updated) {
        return res.status(404).json({ error: "Alert not found" });
      }
      return res.json({ status: "ok", alert: updated });
    } catch (err) {
      return next(err);
    }
  });

  app.get("/api/reports/summary", async (req, res, next) => {
    try {
      const { analysis } = await computeLiveAnalysis(req.query.window_end);
      const alerts = await store.listAlerts();
      res.json({
        report_id: `rep-${analysis.window_end}`,
        data_label: "DEMO / SIMULATED DATA",
        generated_at: new Date().toISOString(),
        period_start: analysis.weekly_trend[0]?.window_start || analysis.window_start,
        period_end: analysis.window_end,
        total_active_cases: analysis.dedup_stats.active_cases,
        weekly_trend: analysis.weekly_trend,
        village_summary: analysis.village_summary,
        alerts_summary: alerts.map((a) => ({
          alert_id: a.alert_id,
          village_id: a.village_id,
          condition_group: a.condition_group,
          case_count: a.case_count,
          status: a.status,
          reviewed_by: a.reviewed_by,
        })),
        notice: "Simulated summary report for decision support only; not a clinical or confirmed outbreak declaration.",
      });
    } catch (err) {
      next(err);
    }
  });

  app.use((err, _req, res, _next) => {
    console.error("[GramCare API Error]", err);
    res.status(500).json({ error: "Internal server error" });
  });

  return app;
}
