"""HTTP API for the health dashboard.

Run from the repository root:
    .venv/bin/uvicorn api.main:app --reload --port 8000

Reads data/unified/*.csv directly, so the numbers follow the raw data as the
git hooks regenerate it (see scripts/sync_unified_data.sh).
"""

from __future__ import annotations

import os
from datetime import date
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import health_data

app = FastAPI(title="myTracking health API", version="1.0.0")

# Vite dev server origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def _resolve_range(start: date | None, end: date | None) -> tuple[date, date]:
    default_start, default_end = health_data.default_range()
    start = start or default_start
    end = end or default_end
    if start > end:
        raise HTTPException(status_code=400, detail="start must be before end")
    return start, end


@app.get("/api/meta")
def get_meta() -> dict[str, Any]:
    """Available variables, data bounds and the default date range."""
    return health_data.meta_payload()


@app.get("/api/daily")
def get_daily(start: date | None = None, end: date | None = None) -> dict[str, Any]:
    """Daily table as column arrays (dates + one array per variable)."""
    start, end = _resolve_range(start, end)
    return health_data.daily_payload(start, end)


@app.get("/api/continuous")
def get_continuous(
    signals: str = Query(default="hr", description="comma-separated signal keys"),
    start: date | None = None,
    end: date | None = None,
    max_points: int = Query(default=1500, ge=50, le=20000),
) -> dict[str, Any]:
    """Sample-level signals downsampled to at most max_points per signal."""
    start, end = _resolve_range(start, end)
    keys = [k.strip() for k in signals.split(",") if k.strip()]
    return health_data.continuous_payload(keys, start, end, max_points)


@app.get("/api/hrv")
def get_hrv(
    start: date | None = None,
    end: date | None = None,
    bin: str = Query(default=health_data.HRV_DEFAULT_BIN),
) -> dict[str, Any]:
    """RMSSD series split into asleep/awake points, with sleep windows."""
    start, end = _resolve_range(start, end)
    if bin not in health_data.HRV_BIN_OPTIONS:
        raise HTTPException(
            status_code=400,
            detail=f"bin must be one of {list(health_data.HRV_BIN_OPTIONS)}",
        )
    return health_data.hrv_payload(start, end, bin)


@app.get("/api/correlations")
def get_correlations(
    start: date | None = None, end: date | None = None
) -> dict[str, Any]:
    """Pearson correlation matrix plus the strongest variable pairs."""
    start, end = _resolve_range(start, end)
    return health_data.correlations_payload(start, end)


# Serve the built frontend (web/dist) when it exists, so `uvicorn api.main:app`
# alone is enough after `npm run build`.
_DIST = os.path.join(health_data.ROOT, "web", "dist")
if os.path.isdir(_DIST):
    app.mount("/", StaticFiles(directory=_DIST, html=True), name="web")
