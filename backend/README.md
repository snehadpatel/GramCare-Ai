# GramCare Backend — Sync, Pattern Analysis & Dashboard API

Node.js (`v22+`) + Express backend implementing:
- Offline-to-central visit synchronization (`POST /api/sync/visits`) with deterministic `visit_id` deduplication, retry safety, `corrected`/`deleted` visit handling, and audit logging.
- Native Node.js port of Deliverable B community pattern analysis (`ai/community_analysis/reference_implementation.js`) with 100% parity against the Python reference.
- Dual-mode persistence: **PostgreSQL** (`pg` + `backend/db/schema.sql` when `DATABASE_URL` is set) or zero-setup local **SQLite** (`node:sqlite`) for instant development and automated testing.
- Dashboard analytics endpoints (`overview`, `trends`, `villages`, `clusters`, `who-context`, `reports/summary`) and medical officer alert review (`PATCH /api/alerts/:alertId/review`).

## Quick Start (Local SQLite + Auto-Seeded Demo)

```bash
cd backend
npm install
npm start
```

Server starts on `http://localhost:4000` and auto-seeds `data/demo/` (`DEMO / SIMULATED DATA`).

## PostgreSQL Setup

1. Apply `backend/db/schema.sql` to your PostgreSQL database (or let `PostgresStore.initSchema` run it on startup).
2. Set `DATABASE_URL` (see `backend/.env.example`).
3. Run `npm run seed` to load `data/demo/` (`villages.json`, `demo_visits.json`).

## Tests

```bash
cd backend
npm test
```
