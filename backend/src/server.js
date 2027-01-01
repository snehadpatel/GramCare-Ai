/**
 * GramCare backend HTTP entrypoint.
 */

import path from "node:path";
import { fileURLToPath } from "node:url";

import { createApp } from "./app.js";
import { seedDemoData } from "./seed.js";
import { createStore } from "./store.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..", "..");

const PORT = Number(process.env.PORT || 4000);
const SQLITE_PATH =
  process.env.SQLITE_PATH || path.join(REPO_ROOT, "backend", "db", "gramcare_dev.sqlite");

const store = await createStore({
  databaseUrl: process.env.DATABASE_URL,
  sqlitePath: SQLITE_PATH,
  schemaPath: path.join(REPO_ROOT, "backend", "db", "schema.sql"),
});

if (process.env.AUTO_SEED_DEMO !== "false") {
  const existing = await store.listVisitsForAnalysis();
  if (existing.length === 0) {
    await seedDemoData(store, REPO_ROOT);
  }
}

const app = createApp({ store, repoRoot: REPO_ROOT });
app.listen(PORT, () => {
  console.log(`GramCare backend listening on http://localhost:${PORT} (storage=${store.mode})`);
});
