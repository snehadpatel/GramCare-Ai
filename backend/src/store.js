/**
 * Dual-mode storage layer for GramCare backend:
 * - PostgresStore (pg.Pool) when DATABASE_URL is configured (AWS RDS PostgreSQL)
 * - SqliteStore (built-in node:sqlite) for zero-dependency local dev & automated tests
 */

import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { DatabaseSync } from "node:sqlite";
import pg from "pg";

const { Pool } = pg;

function makeAlertId(alert) {
  return [
    alert.village_id,
    alert.window_start,
    alert.window_end,
    alert.condition_group,
  ].join("::");
}

function parseJsonField(val, fallback) {
  if (val == null) return fallback;
  if (typeof val === "string") {
    try {
      return JSON.parse(val);
    } catch {
      return fallback;
    }
  }
  return val;
}

export class SqliteStore {
  constructor(dbPath = ":memory:") {
    this.mode = "sqlite";
    if (dbPath !== ":memory:") {
      fs.mkdirSync(path.dirname(dbPath), { recursive: true });
    }
    this.db = new DatabaseSync(dbPath);
    this._initSchema();
  }

  _initSchema() {
    this.db.exec(`
      CREATE TABLE IF NOT EXISTS villages (
        village_id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        region TEXT,
        lat REAL,
        lng REAL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
      );
      CREATE TABLE IF NOT EXISTS patients (
        patient_id TEXT PRIMARY KEY,
        age_group TEXT,
        gender TEXT,
        village_id TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
      );
      CREATE TABLE IF NOT EXISTS visits (
        visit_id TEXT PRIMARY KEY,
        patient_id TEXT NOT NULL,
        worker_id TEXT,
        village_id TEXT NOT NULL,
        visit_date TEXT NOT NULL,
        symptoms TEXT NOT NULL DEFAULT '{}',
        schema_version TEXT NOT NULL DEFAULT '1.0',
        model_version TEXT NOT NULL DEFAULT 'gramcare-symptoms-v1',
        analysis_status TEXT NOT NULL DEFAULT 'ok',
        predicted_condition_id TEXT,
        syndrome_group TEXT,
        possible_conditions TEXT NOT NULL DEFAULT '[]',
        contributing_symptoms TEXT NOT NULL DEFAULT '[]',
        confidence REAL,
        dedup_status TEXT NOT NULL DEFAULT 'unique',
        sync_status TEXT NOT NULL DEFAULT 'synced',
        synced_at TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now')),
        updated_at TEXT NOT NULL DEFAULT (datetime('now'))
      );
      CREATE TABLE IF NOT EXISTS sync_logs (
        sync_id TEXT PRIMARY KEY,
        device_id TEXT,
        visit_id TEXT NOT NULL,
        status TEXT NOT NULL,
        attempt_count INTEGER NOT NULL DEFAULT 1,
        synced_at TEXT NOT NULL
      );
      CREATE TABLE IF NOT EXISTS alerts (
        alert_id TEXT PRIMARY KEY,
        village_id TEXT NOT NULL,
        related_villages TEXT NOT NULL DEFAULT '[]',
        window_start TEXT NOT NULL,
        window_end TEXT NOT NULL,
        case_count INTEGER NOT NULL,
        cluster_total_count INTEGER NOT NULL,
        baseline_count REAL NOT NULL,
        effective_baseline REAL NOT NULL,
        baseline_ratio REAL NOT NULL,
        condition_group TEXT NOT NULL,
        reason_codes TEXT NOT NULL DEFAULT '[]',
        supporting_case_ids TEXT NOT NULL DEFAULT '[]',
        notice TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'new',
        reviewed_by TEXT,
        review_note TEXT,
        reviewed_at TEXT,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
      );
      CREATE TABLE IF NOT EXISTS reference_surveillance (
        ref_id TEXT PRIMARY KEY,
        source TEXT NOT NULL,
        indicator TEXT NOT NULL,
        condition TEXT NOT NULL,
        country_code TEXT NOT NULL,
        period_start TEXT NOT NULL,
        period_end TEXT NOT NULL,
        reported_or_estimated TEXT NOT NULL CHECK (reported_or_estimated IN ('reported', 'estimated')),
        value REAL NOT NULL,
        unit TEXT NOT NULL,
        retrieved_at TEXT NOT NULL
      );
    `);
  }

  async upsertVillages(villages) {
    const stmt = this.db.prepare(`
      INSERT INTO villages (village_id, name, region, lat, lng)
      VALUES (?, ?, ?, ?, ?)
      ON CONFLICT(village_id) DO UPDATE SET
        name = excluded.name,
        region = COALESCE(excluded.region, villages.region),
        lat = excluded.lat,
        lng = excluded.lng
    `);
    for (const v of villages) {
      stmt.run(
        v.village_id,
        v.name || v.village_id,
        v.region || null,
        v.lat ?? null,
        v.lng ?? null
      );
    }
  }

  async listVillages() {
    return this.db
      .prepare("SELECT village_id, name, region, lat, lng FROM villages ORDER BY village_id")
      .all();
  }

  async upsertVisitBatch(visits, deviceId = "unknown-device") {
    const results = [];
    const checkVillage = this.db.prepare("SELECT village_id FROM villages WHERE village_id = ?");
    const insertVillage = this.db.prepare(
      "INSERT OR IGNORE INTO villages (village_id, name, lat, lng) VALUES (?, ?, ?, ?)"
    );
    const upsertPatient = this.db.prepare(`
      INSERT INTO patients (patient_id, age_group, gender, village_id)
      VALUES (?, ?, ?, ?)
      ON CONFLICT(patient_id) DO NOTHING
    `);
    const findVisit = this.db.prepare(
      "SELECT visit_id, synced_at, dedup_status FROM visits WHERE visit_id = ?"
    );
    const upsertVisit = this.db.prepare(`
      INSERT INTO visits (
        visit_id, patient_id, worker_id, village_id, visit_date,
        symptoms, schema_version, model_version, analysis_status,
        predicted_condition_id, syndrome_group, possible_conditions,
        contributing_symptoms, confidence, dedup_status, sync_status,
        synced_at, updated_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'synced', ?, datetime('now'))
      ON CONFLICT(visit_id) DO UPDATE SET
        patient_id = excluded.patient_id,
        worker_id = COALESCE(excluded.worker_id, visits.worker_id),
        village_id = excluded.village_id,
        visit_date = excluded.visit_date,
        symptoms = excluded.symptoms,
        schema_version = excluded.schema_version,
        model_version = excluded.model_version,
        analysis_status = excluded.analysis_status,
        predicted_condition_id = excluded.predicted_condition_id,
        syndrome_group = excluded.syndrome_group,
        possible_conditions = excluded.possible_conditions,
        contributing_symptoms = excluded.contributing_symptoms,
        confidence = excluded.confidence,
        dedup_status = excluded.dedup_status,
        sync_status = 'synced',
        synced_at = excluded.synced_at,
        updated_at = datetime('now')
    `);
    const insertSyncLog = this.db.prepare(`
      INSERT INTO sync_logs (sync_id, device_id, visit_id, status, attempt_count, synced_at)
      VALUES (?, ?, ?, ?, ?, ?)
    `);

    for (const v of visits) {
      const vid = String(v.visit_id);
      const villageId = String(v.village_id);
      if (!checkVillage.get(villageId)) {
        insertVillage.run(villageId, v.village_name || villageId, v.lat ?? null, v.lng ?? null);
      }
      upsertPatient.run(
        String(v.patient_id),
        v.age_group || null,
        v.gender || null,
        villageId
      );

      const syncedAt = String(v.synced_at || new Date().toISOString());
      const dedupStatus = String(v.dedup_status || "unique").toLowerCase();
      const existing = findVisit.get(vid);

      let action = "inserted";
      if (existing) {
        const prevSynced = String(existing.synced_at || "");
        if (syncedAt < prevSynced) {
          action = "ignored_stale";
        } else if (dedupStatus === "deleted") {
          action = "marked_deleted";
        } else if (dedupStatus === "corrected") {
          action = "updated_corrected";
        } else {
          action = "dedup_reconciled";
        }
      }

      if (action !== "ignored_stale") {
        upsertVisit.run(
          vid,
          String(v.patient_id),
          v.worker_id || null,
          villageId,
          String(v.visit_date).slice(0, 10),
          JSON.stringify(v.symptoms || {}),
          String(v.schema_version || "1.0"),
          String(v.model_version || "gramcare-symptoms-v1"),
          String(v.analysis_status || "ok"),
          v.condition_id || v.predicted_condition_id || null,
          v.syndrome_group || null,
          JSON.stringify(v.possible_conditions || []),
          JSON.stringify(v.contributing_symptoms || []),
          v.confidence ?? null,
          dedupStatus,
          syncedAt
        );
      }

      const logStatus = action === "ignored_stale" ? "skipped_stale" : "synced";
      insertSyncLog.run(
        crypto.randomUUID(),
        deviceId,
        vid,
        logStatus,
        Number(v.attempt_count || 1),
        new Date().toISOString()
      );
      results.push({ visit_id: vid, sync_status: "synced", action });
    }
    return results;
  }

  async listVisitsForAnalysis() {
    const rows = this.db
      .prepare(`
        SELECT v.*, vil.lat AS village_lat, vil.lng AS village_lng
        FROM visits v
        LEFT JOIN villages vil ON v.village_id = vil.village_id
        ORDER BY v.visit_date ASC, v.visit_id ASC
      `)
      .all();
    return rows.map((r) => ({
      visit_id: r.visit_id,
      patient_id: r.patient_id,
      worker_id: r.worker_id,
      village_id: r.village_id,
      lat: r.village_lat ?? null,
      lng: r.village_lng ?? null,
      visit_date: r.visit_date,
      synced_at: r.synced_at,
      condition_id: r.predicted_condition_id,
      syndrome_group: r.syndrome_group,
      contributing_symptoms: parseJsonField(r.contributing_symptoms, []),
      possible_conditions: parseJsonField(r.possible_conditions, []),
      dedup_status: r.dedup_status,
      sync_status: r.sync_status,
    }));
  }

  async listSyncLogs(limit = 50) {
    return this.db
      .prepare("SELECT * FROM sync_logs ORDER BY synced_at DESC LIMIT ?")
      .all(limit);
  }

  async syncGeneratedAlerts(alerts) {
    const existingRows = this.db.prepare("SELECT * FROM alerts").all();
    const existingById = new Map(existingRows.map((r) => [r.alert_id, r]));

    const upsert = this.db.prepare(`
      INSERT INTO alerts (
        alert_id, village_id, related_villages, window_start, window_end,
        case_count, cluster_total_count, baseline_count, effective_baseline,
        baseline_ratio, condition_group, reason_codes, supporting_case_ids,
        notice, status, reviewed_by, review_note, reviewed_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT(alert_id) DO UPDATE SET
        related_villages = excluded.related_villages,
        case_count = excluded.case_count,
        cluster_total_count = excluded.cluster_total_count,
        baseline_count = excluded.baseline_count,
        effective_baseline = excluded.effective_baseline,
        baseline_ratio = excluded.baseline_ratio,
        reason_codes = excluded.reason_codes,
        supporting_case_ids = excluded.supporting_case_ids,
        notice = excluded.notice
    `);

    for (const a of alerts) {
      const alertId = makeAlertId(a);
      const prev = existingById.get(alertId);
      upsert.run(
        alertId,
        a.village_id,
        JSON.stringify(a.related_villages || []),
        a.window_start,
        a.window_end,
        a.case_count,
        a.cluster_total_count,
        a.baseline_count,
        a.effective_baseline,
        a.baseline_ratio,
        a.condition_group,
        JSON.stringify(a.reason_codes || []),
        JSON.stringify(a.supporting_case_ids || []),
        a.notice,
        prev ? prev.status : "new",
        prev ? prev.reviewed_by : null,
        prev ? prev.review_note : null,
        prev ? prev.reviewed_at : null
      );
    }
  }

  async listAlerts(statusFilter = null) {
    const rows = statusFilter
      ? this.db
          .prepare("SELECT * FROM alerts WHERE status = ? ORDER BY window_end DESC, case_count DESC")
          .all(statusFilter)
      : this.db
          .prepare("SELECT * FROM alerts ORDER BY window_end DESC, case_count DESC")
          .all();
    return rows.map((r) => ({
      alert_id: r.alert_id,
      village_id: r.village_id,
      related_villages: parseJsonField(r.related_villages, []),
      window_start: r.window_start,
      window_end: r.window_end,
      case_count: r.case_count,
      cluster_total_count: r.cluster_total_count,
      baseline_count: r.baseline_count,
      effective_baseline: r.effective_baseline,
      baseline_ratio: r.baseline_ratio,
      condition_group: r.condition_group,
      reason_codes: parseJsonField(r.reason_codes, []),
      supporting_case_ids: parseJsonField(r.supporting_case_ids, []),
      notice: r.notice,
      status: r.status,
      reviewed_by: r.reviewed_by,
      review_note: r.review_note,
      reviewed_at: r.reviewed_at,
      created_at: r.created_at,
    }));
  }

  async reviewAlert(alertId, { status, reviewed_by, review_note = null }) {
    const existing = this.db.prepare("SELECT * FROM alerts WHERE alert_id = ?").get(alertId);
    if (!existing) return null;
    const reviewedAt = new Date().toISOString();
    this.db
      .prepare(`
        UPDATE alerts
        SET status = ?, reviewed_by = ?, review_note = ?, reviewed_at = ?
        WHERE alert_id = ?
      `)
      .run(status, reviewed_by, review_note, reviewedAt, alertId);
    const updated = await this.listAlerts();
    return updated.find((a) => a.alert_id === alertId) || null;
  }

  async upsertReferenceSurveillance(records) {
    const stmt = this.db.prepare(`
      INSERT INTO reference_surveillance (
        ref_id, source, indicator, condition, country_code,
        period_start, period_end, reported_or_estimated, value, unit, retrieved_at
      ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
      ON CONFLICT(ref_id) DO UPDATE SET
        value = excluded.value,
        retrieved_at = excluded.retrieved_at
    `);
    for (const r of records) {
      stmt.run(
        r.ref_id,
        r.source,
        r.indicator,
        r.condition,
        r.country_code,
        r.period_start,
        r.period_end,
        r.reported_or_estimated,
        Number(r.value),
        r.unit,
        r.retrieved_at
      );
    }
  }

  async listReferenceSurveillance({ country = null, condition = null, reportedOrEstimated = null } = {}) {
    const clauses = [];
    const params = [];
    if (country) {
      clauses.push("country_code = ?");
      params.push(String(country).toUpperCase());
    }
    if (condition) {
      clauses.push("condition = ?");
      params.push(String(condition).toLowerCase());
    }
    if (reportedOrEstimated) {
      clauses.push("reported_or_estimated = ?");
      params.push(String(reportedOrEstimated).toLowerCase());
    }
    const where = clauses.length > 0 ? `WHERE ${clauses.join(" AND ")}` : "";
    return this.db
      .prepare(`SELECT * FROM reference_surveillance ${where} ORDER BY period_start DESC, indicator ASC`)
      .all(...params);
  }

  async close() {
    this.db.close();
  }
}

export class PostgresStore {
  constructor(connectionString) {
    this.mode = "postgres";
    this.pool = new Pool({ connectionString });
  }

  async initSchema(schemaPath) {
    const sql = fs.readFileSync(schemaPath, "utf-8");
    await this.pool.query(sql);
  }

  async upsertVillages(villages) {
    for (const v of villages) {
      await this.pool.query(
        `INSERT INTO villages (village_id, name, region, lat, lng)
         VALUES ($1, $2, $3, $4, $5)
         ON CONFLICT (village_id) DO UPDATE SET
           name = EXCLUDED.name,
           region = COALESCE(EXCLUDED.region, villages.region),
           lat = EXCLUDED.lat,
           lng = EXCLUDED.lng`,
        [v.village_id, v.name || v.village_id, v.region || null, v.lat ?? null, v.lng ?? null]
      );
    }
  }

  async listVillages() {
    const { rows } = await this.pool.query(
      "SELECT village_id, name, region, lat, lng FROM villages ORDER BY village_id"
    );
    return rows;
  }

  async upsertVisitBatch(visits, deviceId = "unknown-device") {
    const client = await this.pool.connect();
    const results = [];
    try {
      await client.query("BEGIN");
      for (const v of visits) {
        const vid = String(v.visit_id);
        const villageId = String(v.village_id);
        await client.query(
          `INSERT INTO villages (village_id, name, lat, lng)
           VALUES ($1, $2, $3, $4)
           ON CONFLICT (village_id) DO NOTHING`,
          [villageId, v.village_name || villageId, v.lat ?? null, v.lng ?? null]
        );
        await client.query(
          `INSERT INTO patients (patient_id, age_group, gender, village_id)
           VALUES ($1, $2, $3, $4)
           ON CONFLICT (patient_id) DO NOTHING`,
          [String(v.patient_id), v.age_group || null, v.gender || null, villageId]
        );
        const existingRes = await client.query(
          "SELECT visit_id, synced_at FROM visits WHERE visit_id = $1",
          [vid]
        );
        const syncedAt = String(v.synced_at || new Date().toISOString());
        const dedupStatus = String(v.dedup_status || "unique").toLowerCase();
        let action = "inserted";
        if (existingRes.rows.length > 0) {
          const prevSynced = new Date(existingRes.rows[0].synced_at).toISOString();
          if (syncedAt < prevSynced) action = "ignored_stale";
          else if (dedupStatus === "deleted") action = "marked_deleted";
          else if (dedupStatus === "corrected") action = "updated_corrected";
          else action = "dedup_reconciled";
        }
        if (action !== "ignored_stale") {
          await client.query(
            `INSERT INTO visits (
               visit_id, patient_id, worker_id, village_id, visit_date,
               symptoms, schema_version, model_version, analysis_status,
               predicted_condition_id, syndrome_group, possible_conditions,
               contributing_symptoms, confidence, dedup_status, sync_status,
               synced_at, updated_at
             ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,'synced',$16,NOW())
             ON CONFLICT (visit_id) DO UPDATE SET
               patient_id = EXCLUDED.patient_id,
               worker_id = COALESCE(EXCLUDED.worker_id, visits.worker_id),
               village_id = EXCLUDED.village_id,
               visit_date = EXCLUDED.visit_date,
               symptoms = EXCLUDED.symptoms,
               schema_version = EXCLUDED.schema_version,
               model_version = EXCLUDED.model_version,
               analysis_status = EXCLUDED.analysis_status,
               predicted_condition_id = EXCLUDED.predicted_condition_id,
               syndrome_group = EXCLUDED.syndrome_group,
               possible_conditions = EXCLUDED.possible_conditions,
               contributing_symptoms = EXCLUDED.contributing_symptoms,
               confidence = EXCLUDED.confidence,
               dedup_status = EXCLUDED.dedup_status,
               sync_status = 'synced',
               synced_at = EXCLUDED.synced_at,
               updated_at = NOW()`,
            [
              vid,
              String(v.patient_id),
              v.worker_id || null,
              villageId,
              String(v.visit_date).slice(0, 10),
              JSON.stringify(v.symptoms || {}),
              String(v.schema_version || "1.0"),
              String(v.model_version || "gramcare-symptoms-v1"),
              String(v.analysis_status || "ok"),
              v.condition_id || v.predicted_condition_id || null,
              v.syndrome_group || null,
              JSON.stringify(v.possible_conditions || []),
              JSON.stringify(v.contributing_symptoms || []),
              v.confidence ?? null,
              dedupStatus,
              syncedAt,
            ]
          );
        }
        await client.query(
          `INSERT INTO sync_logs (sync_id, device_id, visit_id, status, attempt_count, synced_at)
           VALUES ($1, $2, $3, $4, $5, NOW())`,
          [
            crypto.randomUUID(),
            deviceId,
            vid,
            action === "ignored_stale" ? "skipped_stale" : "synced",
            Number(v.attempt_count || 1),
          ]
        );
        results.push({ visit_id: vid, sync_status: "synced", action });
      }
      await client.query("COMMIT");
      return results;
    } catch (err) {
      await client.query("ROLLBACK");
      throw err;
    } finally {
      client.release();
    }
  }

  async listVisitsForAnalysis() {
    const { rows } = await this.pool.query(`
      SELECT v.*, vil.lat AS village_lat, vil.lng AS village_lng,
             TO_CHAR(v.visit_date, 'YYYY-MM-DD') AS visit_date_str
      FROM visits v
      LEFT JOIN villages vil ON v.village_id = vil.village_id
      ORDER BY v.visit_date ASC, v.visit_id ASC
    `);
    return rows.map((r) => ({
      visit_id: r.visit_id,
      patient_id: r.patient_id,
      worker_id: r.worker_id,
      village_id: r.village_id,
      lat: r.village_lat ?? null,
      lng: r.village_lng ?? null,
      visit_date: r.visit_date_str,
      synced_at: new Date(r.synced_at).toISOString(),
      condition_id: r.predicted_condition_id,
      syndrome_group: r.syndrome_group,
      contributing_symptoms: parseJsonField(r.contributing_symptoms, []),
      possible_conditions: parseJsonField(r.possible_conditions, []),
      dedup_status: r.dedup_status,
      sync_status: r.sync_status,
    }));
  }

  async listSyncLogs(limit = 50) {
    const { rows } = await this.pool.query(
      "SELECT * FROM sync_logs ORDER BY synced_at DESC LIMIT $1",
      [limit]
    );
    return rows;
  }

  async syncGeneratedAlerts(alerts) {
    for (const a of alerts) {
      const alertId = makeAlertId(a);
      await this.pool.query(
        `INSERT INTO alerts (
           alert_id, village_id, related_villages, window_start, window_end,
           case_count, cluster_total_count, baseline_count, effective_baseline,
           baseline_ratio, condition_group, reason_codes, supporting_case_ids,
           notice, status
         ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,'new')
         ON CONFLICT (alert_id) DO UPDATE SET
           related_villages = EXCLUDED.related_villages,
           case_count = EXCLUDED.case_count,
           cluster_total_count = EXCLUDED.cluster_total_count,
           baseline_count = EXCLUDED.baseline_count,
           effective_baseline = EXCLUDED.effective_baseline,
           baseline_ratio = EXCLUDED.baseline_ratio,
           reason_codes = EXCLUDED.reason_codes,
           supporting_case_ids = EXCLUDED.supporting_case_ids,
           notice = EXCLUDED.notice`,
        [
          alertId,
          a.village_id,
          JSON.stringify(a.related_villages || []),
          a.window_start,
          a.window_end,
          a.case_count,
          a.cluster_total_count,
          a.baseline_count,
          a.effective_baseline,
          a.baseline_ratio,
          a.condition_group,
          JSON.stringify(a.reason_codes || []),
          JSON.stringify(a.supporting_case_ids || []),
          a.notice,
        ]
      );
    }
  }

  async listAlerts(statusFilter = null) {
    const sql = statusFilter
      ? `SELECT *, TO_CHAR(window_start,'YYYY-MM-DD') AS ws, TO_CHAR(window_end,'YYYY-MM-DD') AS we
         FROM alerts WHERE status = $1 ORDER BY window_end DESC, case_count DESC`
      : `SELECT *, TO_CHAR(window_start,'YYYY-MM-DD') AS ws, TO_CHAR(window_end,'YYYY-MM-DD') AS we
         FROM alerts ORDER BY window_end DESC, case_count DESC`;
    const { rows } = await this.pool.query(sql, statusFilter ? [statusFilter] : []);
    return rows.map((r) => ({
      alert_id: r.alert_id,
      village_id: r.village_id,
      related_villages: parseJsonField(r.related_villages, []),
      window_start: r.ws,
      window_end: r.we,
      case_count: r.case_count,
      cluster_total_count: r.cluster_total_count,
      baseline_count: r.baseline_count,
      effective_baseline: r.effective_baseline,
      baseline_ratio: r.baseline_ratio,
      condition_group: r.condition_group,
      reason_codes: parseJsonField(r.reason_codes, []),
      supporting_case_ids: parseJsonField(r.supporting_case_ids, []),
      notice: r.notice,
      status: r.status,
      reviewed_by: r.reviewed_by,
      review_note: r.review_note,
      reviewed_at: r.reviewed_at,
      created_at: r.created_at,
    }));
  }

  async reviewAlert(alertId, { status, reviewed_by, review_note = null }) {
    const { rows } = await this.pool.query(
      `UPDATE alerts
       SET status = $1, reviewed_by = $2, review_note = $3, reviewed_at = NOW()
       WHERE alert_id = $4
       RETURNING alert_id`,
      [status, reviewed_by, review_note, alertId]
    );
    if (rows.length === 0) return null;
    const all = await this.listAlerts();
    return all.find((a) => a.alert_id === alertId) || null;
  }

  async upsertReferenceSurveillance(records) {
    for (const r of records) {
      await this.pool.query(
        `INSERT INTO reference_surveillance (
           ref_id, source, indicator, condition, country_code,
           period_start, period_end, reported_or_estimated, value, unit, retrieved_at
         ) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
         ON CONFLICT (ref_id) DO UPDATE SET
           value = EXCLUDED.value,
           retrieved_at = EXCLUDED.retrieved_at`,
        [
          r.ref_id,
          r.source,
          r.indicator,
          r.condition,
          r.country_code,
          r.period_start,
          r.period_end,
          r.reported_or_estimated,
          Number(r.value),
          r.unit,
          r.retrieved_at,
        ]
      );
    }
  }

  async listReferenceSurveillance({ country = null, condition = null, reportedOrEstimated = null } = {}) {
    const clauses = [];
    const params = [];
    if (country) {
      params.push(String(country).toUpperCase());
      clauses.push(`country_code = $${params.length}`);
    }
    if (condition) {
      params.push(String(condition).toLowerCase());
      clauses.push(`condition = $${params.length}`);
    }
    if (reportedOrEstimated) {
      params.push(String(reportedOrEstimated).toLowerCase());
      clauses.push(`reported_or_estimated = $${params.length}`);
    }
    const where = clauses.length > 0 ? `WHERE ${clauses.join(" AND ")}` : "";
    const { rows } = await this.pool.query(
      `SELECT ref_id, source, indicator, condition, country_code,
              TO_CHAR(period_start, 'YYYY-MM-DD') AS period_start,
              TO_CHAR(period_end, 'YYYY-MM-DD') AS period_end,
              reported_or_estimated, value, unit, retrieved_at
       FROM reference_surveillance ${where}
       ORDER BY period_start DESC, indicator ASC`,
      params
    );
    return rows;
  }

  async close() {
    await this.pool.end();
  }
}

export async function createStore({
  databaseUrl = process.env.DATABASE_URL,
  sqlitePath = process.env.SQLITE_PATH || ":memory:",
  schemaPath,
} = {}) {
  if (databaseUrl) {
    const store = new PostgresStore(databaseUrl);
    if (schemaPath) await store.initSchema(schemaPath);
    return store;
  }
  return new SqliteStore(sqlitePath);
}
