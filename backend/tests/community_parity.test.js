/**
 * Verifies 100% exact parity between Node.js reference_implementation.js
 * and Python expected_alerts.json across all 7 fixture scenarios.
 */

import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import {
  analyzeCommunityPatterns,
  runScenariosFile,
} from "../../ai/community_analysis/reference_implementation.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "..", "..");
const CA_DIR = path.join(REPO_ROOT, "ai", "community_analysis");

test("Node.js Deliverable B port matches Python expected_alerts.json across all scenarios", () => {
  const scenariosPath = path.join(CA_DIR, "test_scenarios.json");
  const expectedPath = path.join(CA_DIR, "expected_alerts.json");

  const actual = runScenariosFile(scenariosPath);
  const expected = JSON.parse(fs.readFileSync(expectedPath, "utf-8"));

  assert.deepStrictEqual(actual, expected);
});

test("Node.js Deliverable B is deterministic under reversed visit ordering", () => {
  const bundle = JSON.parse(
    fs.readFileSync(path.join(CA_DIR, "test_scenarios.json"), "utf-8")
  );
  const edge = bundle.scenarios.find(
    (s) => s.scenario_id === "sync_and_hygiene_edge_cases"
  );

  const forward = analyzeCommunityPatterns({
    visits: edge.visits,
    windowEnd: edge.window_end,
    villagesMeta: edge.villages,
  });
  const reversed = analyzeCommunityPatterns({
    visits: [...edge.visits].reverse(),
    windowEnd: edge.window_end,
    villagesMeta: edge.villages,
  });

  assert.deepStrictEqual(forward, reversed);
});
