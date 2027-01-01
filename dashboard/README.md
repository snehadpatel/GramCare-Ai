# GramCare Monitoring Dashboard (`dashboard/`)

React + Vite monitoring dashboard for medical officers and health authorities, featuring:
- **Overview & Weekly Trends** (Recharts area & bar visualizations)
- **Interactive Hotspot Map** (Leaflet circle markers & popups)
- **Potential Outbreak Alerts & Medical Officer Review** (native `<dialog>` review workflow persisted to `backend/`)
- **WHO Reference Context** (official WHO GHO & FluNet indicators with `reported` vs `estimated` separation)
- **Summary Reports** (JSON export)

## Run Locally

Start the backend first (`cd backend && npm start`), then:

```bash
cd dashboard
npm install
npm run dev
```

Vite serves the dashboard on `http://localhost:5173` and proxies `/api/*` requests to `http://localhost:4000`.
