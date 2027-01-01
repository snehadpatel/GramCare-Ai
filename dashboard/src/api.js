/**
 * Typed client helpers for the GramCare Node.js + Express backend API.
 */

const BASE = import.meta.env.VITE_API_BASE_URL || "";

async function requestJson(url, options = {}) {
  const res = await fetch(`${BASE}${url}`, options);
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(body.error || `Request failed (${res.status})`);
  }
  return body;
}

export const api = {
  getOverview: (windowEnd) =>
    requestJson(`/api/analytics/overview${windowEnd ? `?window_end=${encodeURIComponent(windowEnd)}` : ""}`),
  getVillages: (windowEnd) =>
    requestJson(`/api/analytics/villages${windowEnd ? `?window_end=${encodeURIComponent(windowEnd)}` : ""}`),
  getWhoContext: ({ country = "", reportedOrEstimated = "" } = {}) => {
    const params = new URLSearchParams();
    if (country) params.set("country", country);
    if (reportedOrEstimated) params.set("reported_or_estimated", reportedOrEstimated);
    const qs = params.toString();
    return requestJson(`/api/analytics/who-context${qs ? `?${qs}` : ""}`);
  },
  getSummaryReport: (windowEnd) =>
    requestJson(`/api/reports/summary${windowEnd ? `?window_end=${encodeURIComponent(windowEnd)}` : ""}`),
  reviewAlert: (alertId, payload) =>
    requestJson(`/api/alerts/${encodeURIComponent(alertId)}/review`, {
      method: "PATCH",
      headers: {
        "Content-Type": "application/json",
        "x-gramcare-role": "medical_officer",
      },
      body: JSON.stringify(payload),
    }),
};
