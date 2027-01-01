/**
 * End-to-end HTTP integration tests for GramCare backend sync, analytics,
 * WHO surveillance context, and medical officer alert review endpoints.
 */

import assert from "node:assert/strict";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import { createApp } from "../src/app.js";
import { seedDemoData } from "../src/seed.js";
import { SqliteStore } from "../src/store.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..", "..");

async function startTestServer({ apiToken = "" } = {}) {
  const store = new SqliteStore(":memory:");
  await seedDemoData(store, REPO_ROOT);
  const app = createApp({ store, repoRoot: REPO_ROOT, apiToken });

  const server = await new Promise((resolve) => {
    const s = app.listen(0, "127.0.0.1", () => resolve(s));
  });
  const { port } = server.address();
  const baseUrl = `http://127.0.0.1:${port}`;
  return {
    baseUrl,
    store,
    close: async () => {
      await new Promise((resolve) => server.close(resolve));
      await store.close();
    },
  };
}

test("GET /api/health and /api/contracts expose active model metadata", async () => {
  const ctx = await startTestServer();
  try {
    const healthRes = await fetch(`${ctx.baseUrl}/api/health`);
    assert.equal(healthRes.status, 200);
    const health = await healthRes.json();
    assert.equal(health.status, "ok");
    assert.equal(health.storage_mode, "sqlite");
    assert.equal(health.model_version, "gramcare-symptoms-v1.2");

    const contractsRes = await fetch(`${ctx.baseUrl}/api/contracts`);
    assert.equal(contractsRes.status, 200);
    const contracts = await contractsRes.json();
    assert.equal(contracts.features.feature_count, 45);
    assert.equal(contracts.conditions.class_count, 5);
  } finally {
    await ctx.close();
  }
});

test("Seeded canonical demo reproduces 5->7->15 trend, village counts, and Village C alert", async () => {
  const ctx = await startTestServer();
  try {
    const res = await fetch(`${ctx.baseUrl}/api/analytics/overview?window_end=2026-12-07`);
    assert.equal(res.status, 200);
    const data = await res.json();

    assert.equal(data.data_label, "DEMO / SIMULATED DATA");
    const last3 = data.weekly_trend.slice(-3).map((w) => w.total_cases);
    assert.deepEqual(last3, [5, 7, 15]);
    assert.equal(data.village_summary.village_a.total_tracked_cases, 3);
    assert.equal(data.village_summary.village_b.total_tracked_cases, 4);
    assert.equal(data.village_summary.village_c.total_tracked_cases, 18);
    assert.equal(data.village_summary.village_d.total_tracked_cases, 2);
    assert.equal(data.alerts.length, 1);
    assert.equal(data.alerts[0].village_id, "village_c");
    assert.deepEqual(data.alerts[0].related_villages, ["village_d"]);
  } finally {
    await ctx.close();
  }
});

test("POST /api/sync/visits handles idempotent retries, corrected/deleted updates, and validation", async () => {
  const ctx = await startTestServer();
  try {
    const badRes = await fetch(`${ctx.baseUrl}/api/sync/visits`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ visits: [{ visit_id: "x" }] }),
    });
    assert.equal(badRes.status, 400);

    const newVisit = {
      visit_id: "sync-test-1",
      patient_id: "p-sync-1",
      worker_id: "hw-1",
      village_id: "village_a",
      visit_date: "2026-12-06",
      synced_at: "2026-12-06T12:00:00Z",
      symptoms: { fever: 1, diarrhea: 1, vomiting: 1 },
      condition_id: "gastroenteritis",
      syndrome_group: "gastrointestinal_infection",
      contributing_symptoms: ["diarrhea", "vomiting"],
      confidence: 0.72,
    };

    const r1 = await fetch(`${ctx.baseUrl}/api/sync/visits`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ device_id: "flutter-dev-1", visits: [newVisit] }),
    });
    assert.equal(r1.status, 200);
    const b1 = await r1.json();
    assert.equal(b1.synced_count, 1);
    assert.equal(b1.results[0].action, "inserted");

    // Retry same visit_id -> must reconcile without double-counting
    const r2 = await fetch(`${ctx.baseUrl}/api/sync/visits`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ device_id: "flutter-dev-1", visits: [newVisit] }),
    });
    assert.equal(r2.status, 200);
    const b2 = await r2.json();
    assert.equal(b2.results[0].action, "dedup_reconciled");

    const ov1 = await (await fetch(`${ctx.baseUrl}/api/analytics/overview?window_end=2026-12-07`)).json();
    assert.equal(ov1.village_summary.village_a.total_tracked_cases, 4);

    // Mark deleted -> excluded from active counts
    const r3 = await fetch(`${ctx.baseUrl}/api/sync/visits`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        device_id: "flutter-dev-1",
        visits: [{ ...newVisit, dedup_status: "deleted", synced_at: "2026-12-06T14:00:00Z" }],
      }),
    });
    assert.equal(r3.status, 200);
    const ov2 = await (await fetch(`${ctx.baseUrl}/api/analytics/overview?window_end=2026-12-07`)).json();
    assert.equal(ov2.village_summary.village_a.total_tracked_cases, 3);
  } finally {
    await ctx.close();
  }
});

test("Alert review workflow, bearer auth guard, WHO context, and summary report", async () => {
  const ctx = await startTestServer({ apiToken: "test-secret-token" });
  try {
    const alertsRes = await fetch(`${ctx.baseUrl}/api/alerts`);
    const alertsData = await alertsRes.json();
    const alertId = alertsData.alerts[0].alert_id;

    // Missing token -> 401
    const unauth = await fetch(`${ctx.baseUrl}/api/alerts/${encodeURIComponent(alertId)}/review`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: "acknowledged", reviewed_by: "dr_patel" }),
    });
    assert.equal(unauth.status, 401);

    // Wrong role -> 403
    const forbidden = await fetch(`${ctx.baseUrl}/api/alerts/${encodeURIComponent(alertId)}/review`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer test-secret-token",
        "x-gramcare-role": "health_worker",
      },
      body: JSON.stringify({ status: "acknowledged", reviewed_by: "hw_1" }),
    });
    assert.equal(forbidden.status, 403);

    // Valid medical_officer review -> 200
    const reviewed = await fetch(`${ctx.baseUrl}/api/alerts/${encodeURIComponent(alertId)}/review`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        Authorization: "Bearer test-secret-token",
        "x-gramcare-role": "medical_officer",
      },
      body: JSON.stringify({
        status: "acknowledged",
        reviewed_by: "dr_patel",
        review_note: "Field team dispatched to Village C & D",
      }),
    });
    assert.equal(reviewed.status, 200);
    const revJson = await reviewed.json();
    assert.equal(revJson.alert.status, "acknowledged");
    assert.equal(revJson.alert.reviewed_by, "dr_patel");

    // WHO context (GHO + FluNet, reported vs estimated separated) & summary report
    const whoRes = await fetch(`${ctx.baseUrl}/api/analytics/who-context`);
    assert.equal(whoRes.status, 200);
    const whoData = await whoRes.json();
    assert.equal(whoData.total_records, 1341);
    assert.equal(whoData.reported_records, 1263);
    assert.equal(whoData.estimated_records, 78);
    assert.ok(whoData.indicators.some((i) => i.source === "WHO_FLUNET"));

    const whoRepOnly = await fetch(
      `${ctx.baseUrl}/api/analytics/who-context?country=IND&reported_or_estimated=reported`
    );
    const whoRepData = await whoRepOnly.json();
    assert.equal(whoRepData.estimated_records, 0);
    assert.ok(whoRepData.reported_records > 0);

    const repRes = await fetch(`${ctx.baseUrl}/api/reports/summary?window_end=2026-12-07`);
    assert.equal(repRes.status, 200);
    const repData = await repRes.json();
    assert.equal(repData.alerts_summary[0].status, "acknowledged");
  } finally {
    await ctx.close();
  }
});
