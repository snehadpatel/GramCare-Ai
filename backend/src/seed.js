/**
 * Idempotent seeder loading data/demo/ (DEMO / SIMULATED DATA) into the GramCare store
 * and computing initial community pattern alerts.
 */

import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

import { analyzeCommunityPatterns } from "../../ai/community_analysis/reference_implementation.js";
import { createStore } from "./store.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
export const REPO_ROOT = path.resolve(__dirname, "..", "..");

export async function seedDemoData(store, repoRoot = REPO_ROOT) {
  const villagesFile = path.join(repoRoot, "data", "demo", "villages.json");
  const visitsFile = path.join(repoRoot, "data", "demo", "demo_visits.json");

  const villagesBundle = JSON.parse(fs.readFileSync(villagesFile, "utf-8"));
  const visitsBundle = JSON.parse(fs.readFileSync(visitsFile, "utf-8"));

  await store.upsertVillages(villagesBundle.villages);
  const syncResults = await store.upsertVisitBatch(visitsBundle.visits, "demo-seed-script");

  let whoRecordsIngested = 0;
  const whoNormFile = path.join(repoRoot, "data", "who_surveillance", "who_normalized_reference.json");
  if (fs.existsSync(whoNormFile)) {
    const whoBundle = JSON.parse(fs.readFileSync(whoNormFile, "utf-8"));
    await store.upsertReferenceSurveillance(whoBundle.records || []);
    whoRecordsIngested = (whoBundle.records || []).length;
  }

  const villagesList = await store.listVillages();
  const villagesMeta = Object.fromEntries(villagesList.map((v) => [v.village_id, v]));
  const allVisits = await store.listVisitsForAnalysis();
  const analysis = analyzeCommunityPatterns({
    visits: allVisits,
    windowEnd: visitsBundle.window_end,
    villagesMeta,
  });
  await store.syncGeneratedAlerts(analysis.alerts);

  return {
    villages_seeded: villagesBundle.villages.length,
    visits_seeded: syncResults.length,
    who_reference_records: whoRecordsIngested,
    window_end: visitsBundle.window_end,
    alerts_generated: analysis.alerts.length,
  };
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const sqlitePath =
    process.env.SQLITE_PATH || path.join(REPO_ROOT, "backend", "db", "gramcare_dev.sqlite");
  const store = await createStore({
    databaseUrl: process.env.DATABASE_URL,
    sqlitePath,
    schemaPath: path.join(REPO_ROOT, "backend", "db", "schema.sql"),
  });
  const summary = await seedDemoData(store);
  console.log(JSON.stringify(summary, null, 2));
  await store.close();
}
