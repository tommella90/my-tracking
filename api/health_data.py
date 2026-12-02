"""Read the unified health data and derive the metrics the dashboard shows.

Mirrors the loading and derived-metric logic of the Streamlit app (app.py) so
the React frontend displays the same numbers: daily merge, sample-level
signals, RMSSD from valid beat-to-beat intervals, and Pearson correlations.
"""

from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DAILY_CSV = os.path.join(ROOT, "data", "unified", "daily.csv")
NIGHTLY_CSV = os.path.join(ROOT, "data", "unified", "nightly.csv")
CONTINUOUS_DIR = os.path.join(ROOT, "data", "unified", "continuous")

# Subjective energy-tracker variables plotted on the left axis (0-10).
# Ordered as in app.py; key -> friendly label.
DAILY_LABELS: dict[str, str] = {
    "stress_level(1-5)": "Stress (1-5)",
    "sleep_hours": "Sleep (h)",
    "physical activity": "Physical activity",
    "focus": "Focus",
    "cognitive-usage": "Cognitive usage",
    "total activity": "Total activity",
    "social activity": "Social activity",
    "POTS 0-5": "POTS (0-5)",
    "mood": "Mood",
    "energy": "Energy",
    "fatigue": "Fatigue",
}

# Variables drawn as bars instead of lines.
BAR_VARS = {"stress_level(1-5)", "POTS 0-5", "physical activity"}

# Device metrics plotted on the right axis against their own scale.
DEVICE_LABELS: dict[str, str] = {
    "sleepScore": "Sleep score",
    "asleep_hours": "Asleep (h)",
    "recovery_rmssd_ms": "Recovery RMSSD (ms)",
    "hr_asleep_median": "HR asleep (bpm)",
    "hr_p10": "Resting HR (bpm)",
    "ppi_rmssd_ms": "Daytime HRV (ms)",
    "skin_temp_mean_c": "Skin temp (C)",
}

# Sample-level sources: key -> (file, metric filter, value column, label, unit).
CONTINUOUS_SIGNALS: dict[str, tuple[str, str | None, str, str, str]] = {
    "hr": ("hr.csv", None, "heart_rate", "Heart rate", "bpm"),
    "mets": ("activity_samples.csv", "mets", "value", "METs", "METs / 30 s"),
    "steps": ("activity_samples.csv", "steps", "value", "Steps", "steps / min"),
    "skin_temp": (
        "skin_temperature.csv",
        None,
        "temperature_celsius",
        "Skin temperature",
        "C",
    ),
}

# RMSSD window sizes offered in the UI (label -> pandas offset alias).
HRV_BIN_OPTIONS: dict[str, str] = {"5 min": "5min", "15 min": "15min", "1 h": "1h"}
HRV_DEFAULT_BIN = "15 min"
HRV_MIN_BEATS = 5  # bins with fewer valid beats are too noisy to show
HRV_MA_WINDOW = "24h"  # time-based window of the moving-average overlay


# --- small helpers -----------------------------------------------------------


def _file_state(path: str) -> tuple[int, int]:
    """(mtime_ns, size) used as a cache key, so cached frames reload when the
    underlying CSV changes on disk (after scripts/unify_polar_data.py runs)."""
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return (0, 0)


_cache: dict[str, tuple[tuple[int, int], Any]] = {}


def _cached(name: str, path: str, loader) -> Any:
    state = _file_state(path)
    hit = _cache.get(name)
    if hit is not None and hit[0] == state:
        return hit[1]
    value = loader(path)
    _cache[name] = (state, value)
    return value


def _iso_day(ts: pd.Timestamp) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


def _ms(ts) -> int:
    return int(pd.Timestamp(ts).value // 1_000_000)


def _num(value) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)


# --- loaders -----------------------------------------------------------------


def _read_daily(path: str) -> pd.DataFrame | None:
    if not os.path.exists(path):
        return None
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    df.index.name = "date"
    df = df.sort_index()
    # A night split in two sleep sessions yields byte-identical duplicate rows
    # in daily.csv; keep one row per calendar date.
    df = df[~df.index.duplicated(keep="first")]
    if "asleep_hours" not in df.columns and "asleep_s" in df.columns:
        df["asleep_hours"] = df["asleep_s"] / 3600
    return df


def load_daily() -> pd.DataFrame | None:
    return _cached("daily", DAILY_CSV, _read_daily)


def _read_sleep_windows(path: str) -> pd.DataFrame | None:
    if not os.path.exists(path):
        return None
    n = pd.read_csv(path, usecols=["sleep_start", "sleep_end"])
    n["sleep_start"] = pd.to_datetime(n["sleep_start"], errors="coerce")
    n["sleep_end"] = pd.to_datetime(n["sleep_end"], errors="coerce")
    return n.dropna().sort_values("sleep_start").reset_index(drop=True)


def load_sleep_windows() -> pd.DataFrame | None:
    return _cached("sleep_windows", NIGHTLY_CSV, _read_sleep_windows)


def _read_continuous(path: str) -> pd.DataFrame | None:
    if not os.path.exists(path):
        return None
    cols = ["timestamp"]
    head = pd.read_csv(path, nrows=0)
    if "metric" in head.columns:
        cols.append("metric")
    value_col = [c for c in head.columns if c not in ("timestamp", "metric", "source")]
    return pd.read_csv(path, usecols=cols + value_col[:1])


def load_continuous(key: str) -> pd.DataFrame | None:
    filename, metric, value_col, _, _ = CONTINUOUS_SIGNALS[key]
    path = os.path.join(CONTINUOUS_DIR, filename)
    df = _cached(f"continuous:{filename}", path, _read_continuous)
    if df is None:
        return None
    if metric is not None and "metric" in df.columns:
        df = df[df["metric"] == metric]
    if value_col not in df.columns:
        return None
    df = df[["timestamp", value_col]].rename(columns={value_col: "value"})
    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df.dropna(subset=["value"])


def hrv_series() -> dict[str, pd.DataFrame] | None:
    """RMSSD per time bin for each window size, computed from valid PPI beats."""

    def compute(_path: str) -> dict[str, pd.DataFrame] | None:
        path = os.path.join(CONTINUOUS_DIR, "ppi.csv")
        if not os.path.exists(path):
            return None
        ppi = pd.read_csv(path, usecols=["timestamp", "pulse_length_ms", "valid"])
        valid = ppi["valid"]
        if valid.dtype != bool:
            valid = valid.astype(str).str.lower().isin(["true", "1"])
        ppi = ppi[valid].copy()
        ppi["timestamp"] = pd.to_datetime(ppi["timestamp"])
        ppi = ppi.sort_values("timestamp").reset_index(drop=True)

        ts = ppi["timestamp"]
        rr = ppi["pulse_length_ms"].to_numpy(dtype=float)
        # RMSSD is built from successive differences; diff i belongs to beat i+1.
        d2 = pd.Series(np.diff(rr) ** 2, index=ts.iloc[1:].to_numpy())

        out: dict[str, pd.DataFrame] = {}
        for label, bin_size in HRV_BIN_OPTIONS.items():
            grouped = d2.groupby(d2.index.floor(bin_size))
            counts = grouped.size()
            rmssd = np.sqrt(grouped.mean())
            bin_df = pd.DataFrame(
                {
                    "timestamp": rmssd.index,
                    "rmssd_ms": rmssd.to_numpy(),
                    "beats": counts.to_numpy(),
                }
            )
            out[label] = bin_df[bin_df["beats"] >= HRV_MIN_BEATS].reset_index(drop=True)
        return out

    return _cached("hrv", os.path.join(CONTINUOUS_DIR, "ppi.csv"), compute)


# --- payload builders --------------------------------------------------------


def _daily_subset(start: date, end: date) -> pd.DataFrame | None:
    df = load_daily()
    if df is None:
        return None
    mask = (df.index.normalize() >= pd.Timestamp(start)) & (
        df.index.normalize() <= pd.Timestamp(end)
    )
    return df[mask]


def _sampled_series(
    timestamps: pd.Series, values: pd.Series, max_points: int
) -> list[dict[str, Any]]:
    """Downsample to at most max_points points by averaging fixed-size buckets.

    Each point also carries the bucket min/max so the chart can show the spread
    that the averaging hides.
    """
    n = len(values)
    if n == 0:
        return []
    if n <= max_points:
        return [
            {"t": _ms(timestamps.iloc[i]), "v": float(values.iloc[i])}
            for i in range(n)
        ]

    step = int(np.ceil(n / max_points))
    frame = pd.DataFrame(
        {
            "ts": timestamps.to_numpy(),
            "v": values.to_numpy(),
            "bucket": np.arange(n) // step,
        }
    )
    agg = frame.groupby("bucket").agg(
        ts=("ts", "first"), v=("v", "mean"), lo=("v", "min"), hi=("v", "max")
    )
    return [
        {
            "t": _ms(row.ts),
            "v": float(row.v),
            "lo": float(row.lo),
            "hi": float(row.hi),
        }
        for row in agg.itertuples()
    ]


# unify_polar_data.py fills empty values of these columns with 0, so an all-NaN
# spreadsheet row still looks like a tracked day. Excluded from the bounds
# calculation so the tracker's empty future rows don't stretch the range.
PADDING_FILLED_COLUMNS = {"physical activity"}

# History starts with the energy tracker. The daily.csv rows before this only
# carry sparse device metrics, which would stretch the full-range charts over
# years of empty squares.
DATA_START = date(2026, 3, 1)


def data_bounds() -> tuple[date, date]:
    """First and last calendar date with tracked data in daily.csv."""
    df = load_daily()
    if df is None or df.empty:
        today = date.today()
        return max(today - timedelta(days=90), DATA_START), today

    tracked_cols = [
        c
        for c in (*DAILY_LABELS, *DEVICE_LABELS)
        if c in df.columns and c not in PADDING_FILLED_COLUMNS
    ]
    tracked = df[tracked_cols].notna().any(axis=1) if tracked_cols else df.notna().any(axis=1)
    if not tracked.any():
        first, last = df.index.min().date(), df.index.max().date()
    else:
        dates = df.index[tracked]
        first, last = dates.min().date(), dates.max().date()
    first = max(first, DATA_START)
    return first, max(last, first)


def default_range() -> tuple[date, date]:
    """Last 90 days of tracked data."""
    first, last = data_bounds()
    start = max(first, last - timedelta(days=90))
    return start, last


def meta_payload() -> dict[str, Any]:
    df = load_daily()
    columns = list(df.columns) if df is not None else []

    daily_vars = [
        {"key": key, "label": label, "kind": "bar" if key in BAR_VARS else "line"}
        for key, label in DAILY_LABELS.items()
        if key in columns
    ]
    device_vars = [
        {"key": key, "label": label} for key, label in DEVICE_LABELS.items() if key in columns
    ]
    continuous = [
        {
            "key": key,
            "label": spec[3],
            "unit": spec[4],
            "available": os.path.exists(os.path.join(CONTINUOUS_DIR, spec[0])),
        }
        for key, spec in CONTINUOUS_SIGNALS.items()
    ]
    first, last = data_bounds()
    start, end = default_range()

    return {
        "data_start": _iso_day(first),
        "data_end": _iso_day(last),
        "default_start": _iso_day(start),
        "default_end": _iso_day(end),
        "daily_variables": daily_vars,
        "device_metrics": device_vars,
        "continuous_signals": continuous,
        "hrv_bins": list(HRV_BIN_OPTIONS),
        "hrv_default_bin": HRV_DEFAULT_BIN,
        "hrv_available": os.path.exists(os.path.join(CONTINUOUS_DIR, "ppi.csv")),
        "generated_at": datetime.now().isoformat(timespec="seconds"),
    }


def daily_payload(start: date, end: date) -> dict[str, Any]:
    """Column-oriented daily table: dates plus one array per variable."""
    sub = _daily_subset(start, end)
    if sub is None or sub.empty:
        return {"dates": [], "series": {}, "exertion": []}

    dates = [_iso_day(ts) for ts in sub.index]
    series: dict[str, list[float | None]] = {}
    for key in [*DAILY_LABELS, *DEVICE_LABELS]:
        if key not in sub.columns:
            continue
        series[key] = [
            _num(v) for v in pd.to_numeric(sub[key], errors="coerce").tolist()
        ]

    exertion = []
    if "exertion" in sub.columns:
        exertion = [1 if v == 1 else 0 for v in pd.to_numeric(sub["exertion"], errors="coerce").fillna(0)]

    return {"dates": dates, "series": series, "exertion": exertion}


def continuous_payload(
    keys: list[str], start: date, end: date, max_points: int
) -> dict[str, Any]:
    max_points = max(50, min(max_points, 20000))
    out: list[dict[str, Any]] = []
    for key in keys:
        spec = CONTINUOUS_SIGNALS.get(key)
        if spec is None:
            continue
        df = load_continuous(key)
        if df is None or df.empty:
            continue
        mask = (df["timestamp"].dt.date >= start) & (df["timestamp"].dt.date <= end)
        sub = df[mask]
        if sub.empty:
            continue
        points = _sampled_series(sub["timestamp"], sub["value"], max_points)
        out.append(
            {
                "key": key,
                "label": spec[3],
                "unit": spec[4],
                "samples": int(len(sub)),
                "points": points,
            }
        )
    return {"signals": out}


def hrv_payload(start: date, end: date, bin_label: str) -> dict[str, Any]:
    series = hrv_series()
    if series is None:
        return {
            "bin": bin_label,
            "bins": list(HRV_BIN_OPTIONS),
            "points": [],
            "moving_average": {"awake": [], "asleep": []},
            "sleep_windows": [],
        }
    if bin_label not in series:
        bin_label = HRV_DEFAULT_BIN

    df = series[bin_label]
    mask = (df["timestamp"].dt.date >= start) & (df["timestamp"].dt.date <= end)
    df = df[mask].reset_index(drop=True)

    asleep = np.zeros(len(df), dtype=bool)
    windows = load_sleep_windows()
    window_payload: list[dict[str, Any]] = []
    if windows is not None and not windows.empty:
        range_start = pd.Timestamp(start)
        range_end = pd.Timestamp(end) + pd.Timedelta(days=1)
        selected = windows[
            (windows["sleep_end"] >= range_start) & (windows["sleep_start"] <= range_end)
        ]
        window_payload = [
            {"start": _ms(row.sleep_start), "end": _ms(row.sleep_end)}
            for row in selected.itertuples()
        ]
        # Mark each HRV bin as asleep when it falls inside a sleep window.
        starts = windows["sleep_start"].to_numpy()
        ends = windows["sleep_end"].to_numpy()
        stamps = df["timestamp"].to_numpy()
        idx = np.searchsorted(starts, stamps, side="right") - 1
        inside = idx >= 0
        asleep[inside] = stamps[inside] <= ends[idx[inside]]

    points = [
        {"t": _ms(ts), "v": float(v), "asleep": bool(a)}
        for ts, v, a in zip(df["timestamp"], df["rmssd_ms"], asleep)
    ]

    moving_average: dict[str, list[dict[str, Any]]] = {"awake": [], "asleep": []}
    index = pd.DatetimeIndex(df["timestamp"])
    for state, name in ((False, "awake"), (True, "asleep")):
        state_mask = asleep == state
        if state_mask.sum() < 3:
            continue
        s = pd.Series(
            df.loc[state_mask, "rmssd_ms"].to_numpy(), index=index[state_mask]
        ).sort_index()
        ma = s.rolling(HRV_MA_WINDOW, min_periods=3).mean()
        moving_average[name] = [
            {"t": _ms(ts), "v": float(v)} for ts, v in zip(ma.index, ma.to_numpy())
        ]

    return {
        "bin": bin_label,
        "bins": list(HRV_BIN_OPTIONS),
        "points": points,
        "moving_average": moving_average,
        "sleep_windows": window_payload,
    }


def correlations_payload(start: date, end: date) -> dict[str, Any]:
    sub = _daily_subset(start, end)
    if sub is None or sub.empty:
        return {"labels": [], "matrix": [], "top_pairs": []}

    columns = [c for c in DAILY_LABELS if c in sub.columns]
    columns += [c for c in DEVICE_LABELS if c in sub.columns]
    frame = sub[columns].apply(pd.to_numeric, errors="coerce")
    frame = frame.rename(columns={**DAILY_LABELS, **DEVICE_LABELS})
    # Keep only variables with enough values in the selected range.
    frame = frame[[c for c in frame.columns if frame[c].count() >= 3]]
    if len(frame.columns) < 2 or len(frame) < 3:
        return {"labels": [], "matrix": [], "top_pairs": []}

    corr = frame.corr()
    labels = [str(c) for c in corr.columns]
    matrix = [[_num(v) for v in row] for row in corr.to_numpy()]

    pairs: list[tuple[str, str, float]] = []
    for i in range(len(labels)):
        for j in range(i + 1, len(labels)):
            r = corr.iloc[i, j]
            if pd.notna(r):
                pairs.append((labels[i], labels[j], float(r)))
    pairs.sort(key=lambda p: abs(p[2]), reverse=True)

    return {
        "labels": labels,
        "matrix": matrix,
        "top_pairs": [{"a": a, "b": b, "r": r} for a, b, r in pairs[:10]],
        "days": int(len(frame)),
    }
