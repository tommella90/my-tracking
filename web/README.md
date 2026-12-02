# myTracking web frontend

React 19 + TypeScript + Vite + D3. Talks to the FastAPI backend in `api/`
via relative `/api/*` calls (see `src/lib/api.ts`), proxied to
`http://localhost:8000` by the Vite dev server.

## Run

From the repository root:

```sh
.venv/bin/uvicorn api.main:app --reload --port 8000   # backend on :8000
cd web && npm run dev                                   # frontend on http://localhost:5173
```

## Pages

Client-side routes (see `src/charts.ts`, the chart registry):

- `/` — home, links to every chart
- `/energy/calendar` — calendar heatmap of daily energy (red/cream/green scale, full history)
- `/energy/by-month` — one line per month over the day of the month
- `/energy/by-week` — week grid of daily energy, one square per day, one row per ISO week (red/cream/green scale, full history)

History starts at `DATA_START` in `api/health_data.py` (March 2026, when the
energy tracker begins), so the full-history charts do not stretch back over the
earlier device-only rows.

Daily data comes from `/api/daily` (`series["energy"]`, sourced from
`data/otherData/energy_tracker.ods` via `data/unified/daily.csv`).

## Scripts

- `npm run dev` — Vite dev server, proxies `/api` to the backend on :8000
- `npm run build` — type-check (`tsc -b`) + production build into `dist/`
- `npm run preview` — serve the production build
- `npm run lint` — oxlint
- `npx vitest run` — smoke tests (jsdom)

After `npm run build`, `uvicorn api.main:app` also serves `web/dist` at `/`,
so the backend alone is enough in production.
