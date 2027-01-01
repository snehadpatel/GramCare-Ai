-- GramCare Central Database Schema (PostgreSQL 15+)
-- Aligned with Documentation/DATA_MODEL.md & Documentation/REVIEW2_RECONCILIATION.md

CREATE TABLE IF NOT EXISTS villages (
    village_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(128) NOT NULL,
    region VARCHAR(128),
    lat DOUBLE PRECISION,
    lng DOUBLE PRECISION,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Pseudonymous patient records (NFR-05: no real patient names or PHI)
CREATE TABLE IF NOT EXISTS patients (
    patient_id VARCHAR(64) PRIMARY KEY,
    age_group VARCHAR(32),
    gender VARCHAR(16),
    village_id VARCHAR(64) NOT NULL REFERENCES villages(village_id),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS visits (
    visit_id VARCHAR(64) PRIMARY KEY,
    patient_id VARCHAR(64) NOT NULL,
    worker_id VARCHAR(64),
    village_id VARCHAR(64) NOT NULL REFERENCES villages(village_id),
    visit_date DATE NOT NULL,
    symptoms JSONB NOT NULL DEFAULT '{}'::jsonb,
    schema_version VARCHAR(16) NOT NULL DEFAULT '1.0',
    model_version VARCHAR(64) NOT NULL DEFAULT 'gramcare-symptoms-v1',
    analysis_status VARCHAR(32) NOT NULL DEFAULT 'ok',
    predicted_condition_id VARCHAR(64),
    syndrome_group VARCHAR(64),
    possible_conditions JSONB NOT NULL DEFAULT '[]'::jsonb,
    contributing_symptoms JSONB NOT NULL DEFAULT '[]'::jsonb,
    confidence DOUBLE PRECISION,
    dedup_status VARCHAR(24) NOT NULL DEFAULT 'unique',
    sync_status VARCHAR(24) NOT NULL DEFAULT 'synced',
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_visits_date_village ON visits (visit_date, village_id);
CREATE INDEX IF NOT EXISTS idx_visits_patient_syndrome ON visits (patient_id, syndrome_group, visit_date);

CREATE TABLE IF NOT EXISTS sync_logs (
    sync_id VARCHAR(64) PRIMARY KEY,
    device_id VARCHAR(64),
    visit_id VARCHAR(64) NOT NULL,
    status VARCHAR(24) NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 1,
    synced_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS alerts (
    alert_id VARCHAR(128) PRIMARY KEY,
    village_id VARCHAR(64) NOT NULL REFERENCES villages(village_id),
    related_villages JSONB NOT NULL DEFAULT '[]'::jsonb,
    window_start DATE NOT NULL,
    window_end DATE NOT NULL,
    case_count INTEGER NOT NULL,
    cluster_total_count INTEGER NOT NULL,
    baseline_count DOUBLE PRECISION NOT NULL,
    effective_baseline DOUBLE PRECISION NOT NULL,
    baseline_ratio DOUBLE PRECISION NOT NULL,
    condition_group VARCHAR(64) NOT NULL,
    reason_codes JSONB NOT NULL DEFAULT '[]'::jsonb,
    supporting_case_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    notice TEXT NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT 'new',
    reviewed_by VARCHAR(64),
    review_note TEXT,
    reviewed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_alerts_status ON alerts (status, window_end DESC);

-- Normalized WHO surveillance reference table (strictly separate from local visits/alerts)
-- Keeps reported vs estimated metrics explicitly separated via reported_or_estimated.
CREATE TABLE IF NOT EXISTS reference_surveillance (
    ref_id VARCHAR(160) PRIMARY KEY,
    source VARCHAR(32) NOT NULL,
    indicator VARCHAR(96) NOT NULL,
    condition VARCHAR(64) NOT NULL,
    country_code VARCHAR(8) NOT NULL,
    period_start DATE NOT NULL,
    period_end DATE NOT NULL,
    reported_or_estimated VARCHAR(16) NOT NULL CHECK (reported_or_estimated IN ('reported', 'estimated')),
    value DOUBLE PRECISION NOT NULL,
    unit VARCHAR(64) NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ref_surv_lookup
    ON reference_surveillance (country_code, condition, reported_or_estimated, period_start DESC);
