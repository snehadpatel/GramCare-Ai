# GramCare — Dataset Strategy

> **Project:** GramCare — AI-Powered Offline Disease Outbreak Monitoring System
> **Document:** Dataset Strategy (data sources, synthetic-data plan, integrity)
> **Version:** 0.1 (Review 1 — Research & System Design)
> **Status:** Baseline — dataset not yet finalized
> **Last updated:** 2026-08-22
> **Team:** M. Faizan Patel · Yasa Ghanchi · Niranjan Mohite · Yash S. Waghela
> **Guide / College:** *To be finalized*

---

## 1. Purpose and stance

This document sets out what data GramCare needs, where it will come from, and how integrity is protected. The governing decision is D-008: the prototype is driven by **synthetic / demo data**, not real patient information. Two integrity rules follow and are applied throughout: every generated dataset is labelled **"DEMO / SIMULATED DATA,"** and no public dataset is treated as verified unless its provenance has been checked. The specific dataset(s) are **not finalized** here — this remains open item O-05 in `DECISIONS.md`.

## 2. What data the two AI layers need

The two problems in `AI_METHODOLOGY.md` have different data needs, so the strategy addresses them separately.

The **patient-level classifier** needs labelled records: a set of symptoms (and basic attributes such as age and gender) paired with a known "possible condition" label, so a supervised model can be trained and evaluated. The **community-level analysis** needs a stream of *cases* stamped with time and location, arranged so that normal background activity and an unusual increase are both present — this is what exercises the trend, clustering, and anomaly logic. The community layer does not need condition labels; it needs realistic spatio-temporal structure.

## 3. Primary source for the prototype — synthetic data

For the MVP the primary source is a synthetic generator the team controls, for three reasons: it avoids the privacy and ethics burden of real health data in a college prototype (NFR-05); it lets the demonstration reproduce a specific, explainable pattern on demand; and it sidesteps the dependency on obtaining and licensing a suitable real dataset within a 3–4 month window.

**Demo pattern (source of truth for the numbers).** The synthetic community dataset reproduces the pattern already fixed in `PROJECT_OVERVIEW.md` and `MVP_SCOPE.md`, so all documents agree:

| Time trend (one location) | Cases |
|---|---|
| Week 1 | 5 |
| Week 2 | 7 |
| Week 3 | 15 |

| Location snapshot | Cases | Role in demo |
|---|---|---|
| Village A | 3 | Normal |
| Village B | 4 | Normal |
| Village C | 18 | Sudden increase |
| Village D | *similar symptoms* | Symptom-similarity cluster |

The generator produces normal background activity for most villages and an engineered rise for Village C (with Village D contributing symptom similarity), so the potential-outbreak logic has something real to detect. The full narrative and expected system behaviour live in `DEMO_SCENARIO.md`; this document owns only the data-generation intent.

**Labelling rule.** Every synthetic file, screen, and report derived from it is marked **DEMO / SIMULATED DATA** so no output can be mistaken for a real-world claim. This restates the boundary in D-007/D-008 at the level of the data itself.

## 4. Verified Public Datasets (Updated 2027-01-01, `D-014`)

Following Review 2 reconciliation (`REVIEW2_RECONCILIATION.md` §5.2), patient-level ML training/evaluation uses verified, open-licensed clinical datasets while community outbreak demonstration uses strictly segregated `DEMO / SIMULATED DATA` (`data/demo/`, `ai/community_analysis/`). Unverified Kaggle/Hugging Face symptom tables are **excluded**.

| Dataset | Local Path & Source | License | Role & Verification Status |
|---|---|---|---|
| **WHO-IMCI Tanzania Outpatient Fever Cohort** (`1,005` encounters; `641` deduplicated across 5 conditions) | `data/who_clinical/feverstudyanalnew.dta` (`10.5281/zenodo.166713`) | **CC BY 4.0** | **Primary Deliverable A training/evaluation dataset** (Swiss TPH / *NEJM* 2014). |
| **Thai Outpatient ILI Cohort** (`4,568` encounters) | `data/who_clinical/thai_influenza_plos.csv` (`10.5281/zenodo.4938859`) | **CC0 1.0** | Supplementary peer-reviewed respiratory/ILI reference. |
| **WHO GHO Surveillance Indicators** (Malaria, Measles, TB, Diphtheria, Leprosy, Polio — `IND`/`TZA`) | `data/who_surveillance/*.json` (`ghoapi.azureedge.net`) | **WHO Open Data** | Official WHO macro epidemiological surveillance context. |
| **UCI Chronic Kidney Disease** (`399` valid parsed records, `25` attributes) | `data/uci_ckd/Chronic_Kidney_Disease/chronic_kidney_disease.arff` | **CC BY 4.0** | Verified Paper 2 classifier sanity-check (`ai/sanity_benchmarks.py`). |
| **Italian Civil Protection COVID-19 Regional Time-Series** (`37,401` rows, `21` regions) | `data/italian_covid_ts/dpc-covid19-ita-regioni.csv` (`pcm-dpc/COVID-19`) | **CC BY 4.0** | Verified Paper 3 spatio-temporal anomaly sanity-check (`ai/sanity_benchmarks.py`). |

## 5. Data volume and scale

Volumes are deliberately small — demo scale, matching NFR-09: on the order of tens to low hundreds of records across roughly three to five villages and a few weeks of time. This is enough to demonstrate the full flow and to make trends and a sudden increase visible and explainable, without the effort of large-scale data engineering that the timeline does not allow. Scaling beyond demo size is explicitly future scope, not an MVP target.

## 6. Integrity and privacy rules

Four rules protect the project's defensibility and follow directly from the decisions log:

Synthetic data is always labelled **DEMO / SIMULATED DATA** (D-008). No real personal health information is collected or stored; identifiers are pseudonymous (NFR-05, and the pseudonymous `patient_id` in `DATA_MODEL.md`). No public dataset is used until its licence and provenance are confirmed, and unverified sources are never cited as evidence (extends D-009's honesty stance from literature to data). And no results are invented: any accuracy or detection figure must come from an actual run on a stated dataset, reported per `TESTING_STRATEGY.md` — this document plans data, it does not report outcomes.

## 7. Decision status

Open item **O-05 is closed by `D-014` (`2027-01-01`)**: Deliverable A uses the verified CC BY 4.0 WHO-IMCI Tanzania Fever Cohort (`10.5281/zenodo.166713`) with Paper 2/3 sanity benchmarks and official WHO GHO surveillance context, while community outbreak demonstration fixtures (`data/demo/`, `ai/community_analysis/`) remain strictly synthetic **`DEMO / SIMULATED DATA`**.

---

### Related documents

- [Project Overview](./PROJECT_OVERVIEW.md)
- [MVP Scope](./MVP_SCOPE.md)
- [Architecture](./ARCHITECTURE.md)
- [AI Requirements](./AI_REQUIREMENTS.md)
- [Requirements Specification](./REQUIREMENTS.md)
- [Data Model](./DATA_MODEL.md)
- [AI Methodology](./AI_METHODOLOGY.md)
- [Dataset Strategy](./DATASET_STRATEGY.md) *(this document)*
- [Demo Scenario](./DEMO_SCENARIO.md)
- [Testing Strategy](./TESTING_STRATEGY.md)
- [Decisions Log](./DECISIONS.md)
- [Literature Review](./LITERATURE_REVIEW.md)
