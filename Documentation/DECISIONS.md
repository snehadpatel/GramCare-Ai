# GramCare — Decisions Log

> **Project:** GramCare — AI-Powered Offline Disease Outbreak Monitoring System
> **Document:** Engineering & Scope Decisions
> **Version:** 0.1 (Review 1 — Research & System Design)
> **Status:** Living log
> **Last updated:** 2026-08-22
> **Team:** M. Faizan Patel · Yasa Ghanchi · Niranjan Mohite · Yash S. Waghela
> **Guide / College:** *To be finalized*

---

## 1. How to use this log

This is the record of decisions that shape GramCare. It exists so that choices — and the reasons behind them — are not lost or silently reversed. The core project idea should not change without adding a decision here. When revisiting a decision, add a new dated entry rather than deleting the old one, so the history stays intact. Each decision records what was decided, why, and its current status.

## 2. Status snapshot

**Finalized (agreed baseline + Review 2/ML updates):** project name; core problem; core vision; the offline-first concept; the health-worker mobile-application concept; patient and symptom recording; local/offline storage (Flutter); central PostgreSQL + Node.js/Express backend; React + Recharts + Leaflet dashboard; on-device AI (`RandomForest_20_d8_balanced` via `scikit-learn -> m2cgen -> Dart`, `D-013`); verified clinical/WHO/benchmark datasets + `DEMO / SIMULATED DATA` separation (`D-014`); explainable community pattern detection (`D-015`); potential outbreak alerts; the medical-authority decision-support role; and the research-gap direction.

**Remaining open implementation items:** local storage engine choice (`O-02`: Hive vs sqflite), synchronization conflict-resolution rule (`O-07`), and final mobile/dashboard UI polish (`O-10`).

Keeping the second list open is itself a decision (see D-001).

## 3. Decision records

### D-001 — Keep the architecture technology-neutral during the idea/review stage
**Decision:** Describe the system in terms of responsibilities and data flow, and defer commitment to specific frameworks, databases, and cloud providers.
**Rationale:** Choosing tools before requirements, dataset availability, device limits, model complexity, timeline, and team skills are understood would constrain the project prematurely and risk selecting the wrong stack.
**Status:** Active.

### D-002 — Reject the auto-generated "buzzword" architecture
**Decision:** Do not adopt the previously-generated architecture built around a generic web application, API gateway, RAG orchestrator, LLM server, and vector database.
**Rationale:** It does not represent the GramCare concept. The primary interface is a health-worker mobile application, not a web app, and the project does not currently require an LLM/RAG/vector-database stack.
**Status:** Active.

### D-003 — The health-worker mobile application is the primary user-facing component
**Decision:** Treat the mobile field application as the centre of the design; all other components support the flow of data from it.
**Rationale:** The project's value comes from enabling field data collection in low-connectivity settings.
**Status:** Active.

### D-004 — Offline-first is a core concept, not an optional feature
**Decision:** The application must remain fully usable for data collection without connectivity.
**Rationale:** Health workers operate where internet access is unreliable; if connectivity were required, the system would fail at its main purpose.
**Status:** Active.

### D-005 — Graph technology is not mandatory for the MVP
**Decision:** Do not adopt a graph database (for example, Neo4j) for the MVP; first evaluate whether graph-based analysis adds meaningful value.
**Rationale:** Health data contains relationships, but graph approaches add data and implementation complexity. Sophistication alone does not justify adoption within the project timeline.
**Status:** Active — pending evaluation.

### D-006 — Prefer simple detection over complex epidemiological models for the MVP
**Decision:** For potential-outbreak detection, favour a simple threshold or anomaly-based approach for the MVP.
**Rationale:** A simple method is more achievable, testable, and explainable in the available time than a complex deep-learning epidemiological model; the exact algorithm remains open.
**Status:** Active — algorithm not finalized.

### D-007 — Firm medical boundary: assisted decision support, not diagnosis
**Decision:** GramCare provides AI-assisted analysis, possible-condition predictions, disease-pattern insights, and *potential* outbreak alerts. It does not diagnose, does not confirm outbreaks automatically, and does not make autonomous medical decisions. The final decision rests with medical authorities.
**Rationale:** Accuracy, safety, and defensibility. Overclaiming would be both unsafe and indefensible in review.
**Status:** Active — governs all documents and demonstrations. See `AI_REQUIREMENTS.md`.

### D-008 — Use synthetic / demo data for the prototype
**Decision:** Drive development and demonstrations with synthetic data; do not use real patient information without an appropriate process.
**Rationale:** Enables realistic scenario demonstrations while avoiding privacy and ethical issues in a college prototype.
**Status:** Active.

### D-009 — Do not fabricate literature to pad the count
**Decision:** Base the survey on 8 verified IEEE papers rather than inventing sources to reach 15–20, and document access honestly (Tier 1 fully reviewed; Tier 2 verified but access-gated).
**Rationale:** Integrity and defensibility in review. A smaller, honest, verifiable foundation is stronger than an inflated one. See `LITERATURE_REVIEW.md`.
**Status:** Active.

### D-010 — Frame the research gap as an integration gap
**Decision:** Claim that the novelty lies in integrating existing capabilities into a single offline-first rural workflow, not in inventing the individual algorithms.
**Rationale:** The components exist in the literature; the defensible contribution is their end-to-end integration. This is more credible than claiming "nobody has done this before."
**Status:** Active.

### D-011 — Development philosophy: Simple → Working → Testable → Explainable → Extendable
**Decision:** Build in this order and justify every feature by the project objective.
**Rationale:** A complete, explainable system is worth more for this project than an unfinished complex one. See `MVP_SCOPE.md`.
**Status:** Active.

### D-012 — Commit Review 2 implementation stack (2027-01-01)
**Decision:** Supersede D-001's review-stage neutrality with the Review 2 stack: Flutter/Dart mobile app, Node.js + Express sync API, PostgreSQL central store, React + Recharts + Leaflet monitoring dashboard, and deferral of Neo4j/graph databases (`O-08`).
**Rationale:** Requirements, methodology, and prototype constraints are established; locking the stack enables implementation across mobile, backend, and ML teams.
**Status:** Active — closes `O-01`, `O-03`, `O-06`, `O-08`, `O-11` (and narrows `O-02`, `O-07`, `O-10`).

### D-013 — Select regularized balanced Random Forest exported via m2cgen → Dart (`O-04`, 2027-01-01)
**Decision:** Adopt `RandomForest_20_d6_leaf10_balanced` (`gramcare-symptoms-v1.2`, `n_estimators=20`, `max_depth=6`, `min_samples_leaf=10`, `class_weight="balanced"`) trained in scikit-learn across 45 WHO-IMCI clinical/exam/demographic features with tri-state unknown encoding (`0.5`) and exported to zero-dependency Dart via `m2cgen`.
**Rationale:** Enforcing `min_samples_leaf=10` across the 6x-augmented training set and `max_depth=6` cuts 5-fold CV train-vs-val macro-F1 overfitting gap from `0.160` to `0.0552` (`cv5_val_acc=0.7962`, `cv5_val_macro_f1=0.7372`), maintains strong held-out generalization (`0.8217` accuracy, `0.7376` macro-F1, `0.9690` top-3 accuracy), and compresses the native Dart bundle to `117.53 KB` with exact Python-vs-Dart parity (`<= 1e-6`).
**Status:** Active — closes `O-04`.

### D-014 — Adopt verified WHO / peer-reviewed clinical datasets for ML and segregated synthetic fixtures for demo (`O-05`, 2027-01-01)
**Decision:** Train and evaluate Deliverable A on the WHO-IMCI-aligned Tanzania Outpatient Fever Cohort (`10.5281/zenodo.166713`, CC BY 4.0) with official WHO GHO surveillance indicators (`data/who_surveillance/`) and Paper 2/3 benchmarks (`data/uci_ckd/`, `data/italian_covid_ts/`) for cross-checks; keep community outbreak fixtures strictly segregated as `DEMO / SIMULATED DATA` in `data/demo/` and `ai/community_analysis/`.
**Rationale:** Avoids unverified synthetic/Hugging Face symptom tables while preserving strict separation between clinical evaluation and prototype outbreak demonstration.
**Status:** Active — closes `O-05`.

### D-015 — Adopt explainable moving-baseline + spatial-syndrome clustering detection (`O-09`, 2027-01-01)
**Decision:** Implement Deliverable B using deterministic `visit_id` / episode deduplication, a 3-week moving baseline with a small-count floor (`2.0`), `2.0x` relative increase + minimum `6`-case trigger, and Haversine spatial clustering (`<= 10.0 km`) within matching `syndrome_group`s.
**Rationale:** Transparent, deterministic under sync retries/late uploads/missing coordinates, directly portable to PostgreSQL/Node.js, and verified on both the canonical demo oracle and Italian Civil Protection early-wave data.
**Status:** Active — closes `O-09`.

## 4. Open decisions to resolve

The following residual items remain to be finalized during mobile/backend integration:

| ID | Open decision | Status |
|----|---------------|--------|
| O-02 | Local mobile database (`Hive` vs `sqflite`) | Open (central PostgreSQL chosen) |
| O-07 | Sync conflict-resolution rule for concurrent edits | Open (`visit_id` last-write-wins for analytics implemented) |
| O-10 | Final mobile and dashboard UI polish | Open |

---

### Related documents

- [Project Overview](./PROJECT_OVERVIEW.md)
- [MVP Scope](./MVP_SCOPE.md)
- [Architecture](./ARCHITECTURE.md)
- [AI Requirements](./AI_REQUIREMENTS.md)
- [Requirements Specification](./REQUIREMENTS.md)
- [Data Model](./DATA_MODEL.md)
- [AI Methodology](./AI_METHODOLOGY.md)
- [Dataset Strategy](./DATASET_STRATEGY.md)
- [Demo Scenario](./DEMO_SCENARIO.md)
- [Testing Strategy](./TESTING_STRATEGY.md)
- [Decisions Log](./DECISIONS.md) *(this document)*
- [Literature Review](./LITERATURE_REVIEW.md)
