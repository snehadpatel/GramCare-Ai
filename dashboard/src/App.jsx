import { useCallback, useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "./api.js";
import ReviewDialog from "./components/ReviewDialog.jsx";
import VillageMap from "./components/VillageMap.jsx";

const TABS = [
  { id: "overview", label: "Overview & Trends" },
  { id: "locations", label: "Locations & Map" },
  { id: "alerts", label: "Potential Alerts & Clusters" },
  { id: "who", label: "WHO Reference Context" },
  { id: "reports", label: "Summary Reports" },
];

export default function App() {
  const [activeTab, setActiveTab] = useState("overview");
  const [windowEnd, setWindowEnd] = useState("2026-12-07");
  const [overview, setOverview] = useState(null);
  const [villages, setVillages] = useState([]);
  const [whoContext, setWhoContext] = useState(null);
  const [report, setReport] = useState(null);
  const [whoCountry, setWhoCountry] = useState("");
  const [whoType, setWhoType] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedAlert, setSelectedAlert] = useState(null);

  const loadDashboard = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [ov, vil, rep] = await Promise.all([
        api.getOverview(windowEnd),
        api.getVillages(windowEnd),
        api.getSummaryReport(windowEnd),
      ]);
      setOverview(ov);
      setVillages(vil.villages || []);
      setReport(rep);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [windowEnd]);

  const loadWho = useCallback(async () => {
    try {
      const data = await api.getWhoContext({
        country: whoCountry,
        reportedOrEstimated: whoType,
      });
      setWhoContext(data);
    } catch (err) {
      setError(err.message);
    }
  }, [whoCountry, whoType]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    loadWho();
  }, [loadWho]);

  async function handleReviewSubmit(alertId, payload) {
    await api.reviewAlert(alertId, payload);
    await loadDashboard();
  }

  function downloadSummaryJson() {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `gramcare-summary-${report.period_end}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  const trendData = (overview?.weekly_trend || []).map((w) => ({
    label: `W${w.window_index} (${w.window_end.slice(5)})`,
    cases: w.total_cases,
    active: w.is_active_window ? "Active 7d" : "Baseline",
  }));

  const villageChartData = villages.map((v) => ({
    name: v.name || v.village_id,
    active: v.active_window_cases,
    total: v.total_tracked_cases,
  }));

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand-block">
          <div className="brand-title-row">
            <h1>GramCare Monitoring Dashboard</h1>
            <span className="demo-badge">DEMO / SIMULATED DATA</span>
          </div>
          <p className="brand-subtitle">
            Decision-support surveillance for medical officers &middot; Potential patterns require human investigation
          </p>
        </div>

        <div className="controls-row">
          <label className="window-picker">
            Window End
            <input
              type="date"
              value={windowEnd}
              onChange={(e) => setWindowEnd(e.target.value)}
            />
          </label>
          <button type="button" className="btn-secondary" onClick={loadDashboard}>
            Refresh
          </button>
        </div>
      </header>

      <nav className="tabbar" aria-label="Dashboard sections">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`tab-btn ${activeTab === t.id ? "is-active" : ""}`}
            onClick={() => setActiveTab(t.id)}
          >
            {t.label}
            {t.id === "alerts" && overview?.totals?.active_alerts > 0 && (
              <span className="tab-count">{overview.totals.active_alerts}</span>
            )}
          </button>
        ))}
      </nav>

      {error && (
        <div className="error-banner" role="alert">
          <strong>Backend connection error:</strong> {error}. Make sure `backend/` is running on port 4000.
        </div>
      )}

      {loading && !overview ? (
        <main className="main-content">
          <p className="loading-state">Loading surveillance data...</p>
        </main>
      ) : (
        <main className="main-content">
          {overview && (
            <section className="kpi-grid" aria-label="Key metrics">
              <article className="kpi-card">
                <span className="kpi-label">Active Tracked Cases</span>
                <strong className="kpi-value">{overview.totals.active_cases}</strong>
                <span className="kpi-meta">Deduplicated episodes across 4 windows</span>
              </article>
              <article className="kpi-card">
                <span className="kpi-label">Current 7-Day Window</span>
                <strong className="kpi-value">{overview.totals.active_window_cases}</strong>
                <span className="kpi-meta">
                  {overview.window_start} to {overview.window_end}
                </span>
              </article>
              <article className="kpi-card">
                <span className="kpi-label">Villages Monitored</span>
                <strong className="kpi-value">{overview.totals.villages_monitored}</strong>
                <span className="kpi-meta">{overview.totals.hotspot_villages} potential hotspot(s)</span>
              </article>
              <article className={`kpi-card ${overview.totals.active_alerts > 0 ? "kpi-alert" : ""}`}>
                <span className="kpi-label">Potential Alerts</span>
                <strong className="kpi-value">{overview.totals.active_alerts}</strong>
                <span className="kpi-meta">
                  {overview.overall_status === "potential_outbreak_pattern"
                    ? "Investigation recommended"
                    : "No unusual pattern"}
                </span>
              </article>
            </section>
          )}

          {activeTab === "overview" && overview && (
            <div className="panel-grid">
              <section className="panel">
                <h2>Weekly Case Trend</h2>
                <p className="panel-desc">
                  Total deduplicated encounters per 7-day window ending {overview.window_end}.
                </p>
                <div className="chart-box">
                  <ResponsiveContainer width="100%" height={270}>
                    <AreaChart data={trendData} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="label" tick={{ fontSize: 12 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Area
                        type="monotone"
                        dataKey="cases"
                        stroke="#0f766e"
                        fill="#99f6e4"
                        strokeWidth={2.5}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
              </section>

              <section className="panel">
                <h2>Cases by Village</h2>
                <p className="panel-desc">
                  Active 7-day count vs cumulative tracked cases per village.
                </p>
                <div className="chart-box">
                  <ResponsiveContainer width="100%" height={270}>
                    <BarChart data={villageChartData} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Bar dataKey="active" name="Active 7d" fill="#dc2626" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="total" name="Total Tracked" fill="#0f766e" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </section>
            </div>
          )}

          {activeTab === "locations" && (
            <div className="panel-grid">
              <section className="panel panel-wide">
                <h2>Geographic Hotspot Map</h2>
                <p className="panel-desc">
                  Red: Potential hotspot &middot; Amber: Adjacent cluster neighbor &middot; Teal: Normal background
                </p>
                <VillageMap villages={villages} clusters={overview?.clusters || []} />
              </section>

              <section className="panel panel-wide">
                <h2 id="village-table-title">Village Activity Breakdown</h2>
                <div
                  tabIndex={0}
                  role="region"
                  aria-labelledby="village-table-title"
                  className="table-wrapper"
                >
                  <table className="village-table">
                    <thead>
                      <tr>
                        <th>Village</th>
                        <th>Active 7d</th>
                        <th>Total Tracked</th>
                        <th>Baseline Avg</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {villages.map((v) => (
                        <tr key={v.village_id}>
                          <th>{v.name || v.village_id}</th>
                          <td>{v.active_window_cases}</td>
                          <td>{v.total_tracked_cases}</td>
                          <td>{v.baseline_avg_cases}</td>
                          <td>
                            <span
                              className={`pill ${
                                v.is_potential_hotspot ? "pill-danger" : "pill-ok"
                              }`}
                            >
                              {v.is_potential_hotspot ? "Potential Hotspot" : "Normal"}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            </div>
          )}

          {activeTab === "alerts" && overview && (
            <div className="stack-gap">
              <section className="panel">
                <h2>Potential Outbreak Alerts</h2>
                <p className="panel-desc">
                  Generated when case rises, syndrome similarity, and spatial proximity coincide.
                </p>
                {overview.alerts.length === 0 ? (
                  <p className="empty-state">No potential outbreak alerts for this window.</p>
                ) : (
                  <div className="alerts-list">
                    {overview.alerts.map((a) => (
                      <article key={a.alert_id} className="alert-card">
                        <div className="alert-header">
                          <div>
                            <span className="pill pill-danger">{a.status}</span>
                            <h3 className="alert-title">
                              {a.village_id} &mdash; {a.condition_group}
                            </h3>
                          </div>
                          <button
                            type="button"
                            className="btn-primary"
                            onClick={() => setSelectedAlert(a)}
                          >
                            Review Alert
                          </button>
                        </div>
                        <dl className="alert-meta">
                          <div>
                            <dt>Window</dt>
                            <dd>
                              {a.window_start} to {a.window_end}
                            </dd>
                          </div>
                          <div>
                            <dt>Active / Cluster Total</dt>
                            <dd>
                              {a.case_count} cases ({a.cluster_total_count} incl. neighbors)
                            </dd>
                          </div>
                          <div>
                            <dt>Baseline &amp; Ratio</dt>
                            <dd>
                              {a.baseline_count} avg ({a.baseline_ratio}x effective floor)
                            </dd>
                          </div>
                          <div>
                            <dt>Adjacent Villages</dt>
                            <dd>
                              {a.related_villages?.length
                                ? a.related_villages.join(", ")
                                : "None"}
                            </dd>
                          </div>
                        </dl>
                        <p className="reason-row">
                          <strong>Reasons:</strong>{" "}
                          {(a.reason_codes || []).map((rc) => (
                            <code key={rc} className="code-chip">
                              {rc}
                            </code>
                          ))}
                        </p>
                        <p className="supporting-row">
                          <strong>Supporting Case IDs:</strong>{" "}
                          {(a.supporting_case_ids || []).join(", ")}
                        </p>
                        {a.reviewed_by && (
                          <p className="review-stamp">
                            Reviewed by <strong>{a.reviewed_by}</strong> &middot;{" "}
                            {a.review_note || "No note"}
                          </p>
                        )}
                        <p className="notice-line">{a.notice}</p>
                      </article>
                    ))}
                  </div>
                )}
              </section>

              <section className="panel">
                <h2>Detected Spatio-Temporal Clusters</h2>
                {(overview.clusters || []).length === 0 ? (
                  <p className="empty-state">No multi-case clusters detected in active window.</p>
                ) : (
                  <div className="clusters-grid">
                    {overview.clusters.map((c, idx) => (
                      <article key={`${c.syndrome_group}-${idx}`} className="cluster-card">
                        <h3>{c.syndrome_group}</h3>
                        <p>
                          <strong>Villages:</strong> {c.villages.join(", ")}
                        </p>
                        <p>
                          <strong>Cases:</strong> {c.case_count}
                        </p>
                        <p className="supporting-row">
                          IDs: {c.supporting_case_ids.join(", ")}
                        </p>
                      </article>
                    ))}
                  </div>
                )}
              </section>
            </div>
          )}

          {activeTab === "who" && whoContext && (
            <section className="panel">
              <div className="who-header">
                <div>
                  <h2>WHO Surveillance Reference Context</h2>
                  <p className="panel-desc">{whoContext.notice}</p>
                </div>
                <div className="who-filters">
                  <select
                    aria-label="Filter by country"
                    value={whoCountry}
                    onChange={(e) => setWhoCountry(e.target.value)}
                  >
                    <option value="">All Countries (IND &amp; TZA)</option>
                    <option value="IND">India (IND)</option>
                    <option value="TZA">Tanzania (TZA)</option>
                  </select>
                  <select
                    aria-label="Filter by reported or estimated"
                    value={whoType}
                    onChange={(e) => setWhoType(e.target.value)}
                  >
                    <option value="">Reported &amp; Estimated (Separated)</option>
                    <option value="reported">Reported Only</option>
                    <option value="estimated">Estimated Only</option>
                  </select>
                </div>
              </div>

              <div className="who-stats-bar">
                <span>
                  Total Records: <strong>{whoContext.total_records}</strong>
                </span>
                <span>
                  Reported: <strong>{whoContext.reported_records}</strong>
                </span>
                <span>
                  Estimated: <strong>{whoContext.estimated_records}</strong>
                </span>
              </div>

              <div tabIndex={0} role="region" aria-label="WHO surveillance indicators" className="table-wrapper">
                <table className="who-table">
                  <thead>
                    <tr>
                      <th>Source &amp; Indicator</th>
                      <th>Condition</th>
                      <th>Type</th>
                      <th>Countries</th>
                      <th>Records</th>
                      <th>Latest Period</th>
                    </tr>
                  </thead>
                  <tbody>
                    {whoContext.indicators.map((ind) => (
                      <tr key={`${ind.source}-${ind.indicator}-${ind.reported_or_estimated}`}>
                        <th>
                          {ind.source}: {ind.indicator}
                        </th>
                        <td>{ind.condition}</td>
                        <td>
                          <span
                            className={`pill ${
                              ind.reported_or_estimated === "reported"
                                ? "pill-ok"
                                : "pill-warn"
                            }`}
                          >
                            {ind.reported_or_estimated}
                          </span>
                        </td>
                        <td>{ind.countries.join(", ")}</td>
                        <td>{ind.records_count}</td>
                        <td>{ind.latest_period_end}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {activeTab === "reports" && report && (
            <section className="panel">
              <div className="who-header">
                <div>
                  <h2>Summary Surveillance Report</h2>
                  <p className="panel-desc">
                    Report ID: <code>{report.report_id}</code> &middot; Period:{" "}
                    {report.period_start} to {report.period_end}
                  </p>
                </div>
                <button type="button" className="btn-primary" onClick={downloadSummaryJson}>
                  Download JSON Report
                </button>
              </div>
              <p className="notice-line">{report.notice}</p>
              <pre className="report-json">{JSON.stringify(report, null, 2)}</pre>
            </section>
          )}
        </main>
      )}

      <ReviewDialog
        alert={selectedAlert}
        onClose={() => setSelectedAlert(null)}
        onSubmit={handleReviewSubmit}
      />
    </div>
  );
}
