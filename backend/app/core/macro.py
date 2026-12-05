"""Macroeconomic intelligence from a locally built public U.S. data snapshot.

The snapshot is produced by ``backend/scripts/fetch_macro_snapshot.py`` from
FRED's public CSV endpoint. Only U.S. federal statistical series are included:
BLS, BEA, Federal Reserve Board, U.S. Treasury, and the NBER recession indicator
distributed by FRED. These are public-domain U.S. government works; FRED is
credited as the distribution point.

Important limitations, surfaced with every response:

- The data is a **fixed snapshot**, not a live feed. Later revisions are absent.
- Release timing is ignored. The value for a month was usually published weeks
  later, so this module must not be used as a real-time vintage dataset.
- Frequencies differ (daily, monthly, quarterly). Alignment uses period-end
  resampling and is explicitly labeled.
- Recession dates are the NBER-based USREC indicator, which is revised with
  hindsight.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from .errors import DataError

BASE_DIR = Path(__file__).resolve().parents[2]
MACRO_DIR = Path(os.getenv("QUANTLAB_MACRO_DIR", BASE_DIR / "data" / "macro"))
if not MACRO_DIR.is_absolute():
    MACRO_DIR = (BASE_DIR / MACRO_DIR).resolve()

DEFAULT_SERIES = ("CPIAUCSL", "UNRATE", "GDPC1", "FEDFUNDS", "DGS10", "T10Y2Y")
MAX_SERIES = 10
MIN_DATE = "1990-01-01"


@lru_cache(maxsize=1)
def metadata() -> dict:
    path = MACRO_DIR / "metadata.json"
    if not path.exists():
        raise DataError(
            "Macro snapshot is missing. Run backend/scripts/fetch_macro_snapshot.py "
            "or set QUANTLAB_MACRO_DIR to a valid snapshot."
        )
    return json.loads(path.read_text(encoding="utf-8"))


def _specs() -> dict[str, dict]:
    return {item["series_id"]: item for item in metadata()["series"]}


def status() -> dict:
    """Availability and provenance for the configured snapshot."""
    try:
        meta = metadata()
        specs = _specs()
        missing = [sid for sid, spec in specs.items() if not (MACRO_DIR / spec["file"]).exists()]
        available = not missing
        payload = {
            "available": available,
            "status": "snapshot_available" if available else "snapshot_incomplete",
            "reason": (
                "Public U.S. macroeconomic snapshot loaded. Values are revision-prone and are not "
                "real-time vintages."
                if available
                else f"Snapshot metadata exists but files are missing: {', '.join(missing)}."
            ),
            "provider": meta["provider"],
            "source_url": meta["source_url"],
            "license": meta["license"],
            "retrieved_at": meta["retrieved_at"],
            "coverage": {"start": meta["start"], "end": meta["end"]},
            "caveats": meta["caveats"],
            "available_series": [
                {
                    "series_id": item["series_id"],
                    "title": item["title"],
                    "provider": item["provider"],
                    "units": item["units"],
                    "frequency": item["frequency"],
                    "seasonal_adjustment": item["seasonal_adjustment"],
                    "start": item["start"],
                    "end": item["end"],
                    "observations": item["observations"],
                    "missing_values": item["missing_values"],
                }
                for item in meta["series"]
            ],
        }
        if not available:
            payload["planned_series"] = []
        return payload
    except DataError as exc:
        return {
            "available": False,
            "status": "unavailable",
            "reason": str(exc),
            "planned_series": [],
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }


def _resolve(series_id: str) -> dict:
    key = (series_id or "").strip().upper()
    specs = _specs()
    if key not in specs:
        raise DataError(
            f"Unknown macro series '{series_id}'. Available: {', '.join(sorted(specs))}."
        )
    return specs[key]


def load_series(series_id: str, start: str | None = None, end: str | None = None) -> tuple[pd.Series, dict]:
    """Load one macro series indexed by observation date, dropping missing values."""
    spec = _resolve(series_id)
    path = MACRO_DIR / spec["file"]
    if not path.exists():
        raise DataError(f"Macro series file is missing for {spec['series_id']}.")
    frame = pd.read_csv(path, parse_dates=["date"])
    frame = frame.dropna(subset=["value"]).sort_values("date")
    if start:
        frame = frame[frame["date"] >= pd.Timestamp(start)]
    if end:
        frame = frame[frame["date"] <= pd.Timestamp(end)]
    if frame.empty:
        raise DataError(f"No {spec['series_id']} observations in the requested window.")
    series = frame.set_index("date")["value"].astype(float)
    series.name = spec["series_id"]
    return series, spec


def _safe(value) -> float | None:
    if value is None:
        return None
    value = float(value)
    return value if np.isfinite(value) else None


def _prior_year(series: pd.Series) -> float | None:
    if series.empty:
        return None
    target = series.index[-1] - pd.Timedelta(days=365)
    subset = series[series.index <= target]
    if subset.empty:
        return None
    return float(subset.iloc[-1])


def _summary(spec: dict, series: pd.Series) -> dict:
    latest = float(series.iloc[-1])
    prior = _prior_year(series)
    change = latest - prior if prior is not None else None
    pct_change = (latest / prior - 1.0) if prior not in (None, 0) else None
    return {
        "series_id": spec["series_id"],
        "title": spec["title"],
        "provider": spec["provider"],
        "units": spec["units"],
        "frequency": spec["frequency"],
        "seasonal_adjustment": spec["seasonal_adjustment"],
        "latest": latest,
        "latest_date": str(series.index[-1].date()),
        "year_ago": prior,
        "change_vs_year_ago": change,
        "percent_change_vs_year_ago": pct_change,
        "min": float(series.min()),
        "max": float(series.max()),
        "observations": int(len(series)),
    }


def _monthly_aligned(specs: list[dict], start: str | None, end: str | None) -> pd.DataFrame:
    """Month-end levels for correlation of monthly changes across frequencies."""
    columns: dict[str, pd.Series] = {}
    for spec in specs:
        series, _ = load_series(spec["series_id"], start, end)
        columns[spec["series_id"]] = series.resample("ME").last()
    return pd.DataFrame(columns).dropna(how="all")


def _recessions(start: str | None = None, end: str | None = None) -> list[dict]:
    try:
        series, _ = load_series("USREC", start, end)
    except DataError:
        return []
    monthly = series.resample("ME").last().fillna(0)
    periods: list[dict] = []
    in_recession = False
    start_ts = None
    last_ts = None
    for ts, value in monthly.items():
        if value >= 0.5 and not in_recession:
            in_recession = True
            start_ts = ts
        elif value < 0.5 and in_recession:
            periods.append({"start": str(start_ts.date()), "end": str(last_ts.date()), "months": int(((last_ts.year - start_ts.year) * 12) + (last_ts.month - start_ts.month) + 1)})
            in_recession = False
            start_ts = None
        last_ts = ts
    if in_recession and start_ts is not None:
        periods.append({"start": str(start_ts.date()), "end": None, "months": int(((last_ts.year - start_ts.year) * 12) + (last_ts.month - start_ts.month) + 1), "ongoing": True})
    return periods


def _yield_curve(start: str | None = None, end: str | None = None) -> dict:
    two, _ = load_series("DGS2", start, end)
    ten, _ = load_series("DGS10", start, end)
    spread, _ = load_series("T10Y2Y", start, end)
    joined = pd.concat([two.rename("dgs2"), ten.rename("dgs10"), spread.rename("spread")], axis=1, join="inner").dropna()
    if joined.empty:
        raise DataError("No overlapping Treasury observations in the requested window.")
    # Keep payload bounded while preserving the shape: month-end plus the last 250 sessions.
    monthly = joined.resample("ME").last().dropna()
    tail = joined.tail(250)
    combined = pd.concat([monthly, tail]).sort_index()
    combined = combined[~combined.index.duplicated(keep="last")]
    inversion_share = float((joined["spread"] < 0).mean())
    latest = joined.iloc[-1]
    return {
        "latest": {
            "date": str(joined.index[-1].date()),
            "two_year": float(latest["dgs2"]),
            "ten_year": float(latest["dgs10"]),
            "spread_10y_2y": float(latest["spread"]),
            "inverted": bool(latest["spread"] < 0),
        },
        "inversion_share": inversion_share,
        "inversion_days": int((joined["spread"] < 0).sum()),
        "observations": int(len(joined)),
        "dates": [str(ts.date()) for ts in combined.index],
        "two_year": [float(v) for v in combined["dgs2"]],
        "ten_year": [float(v) for v in combined["dgs10"]],
        "spread": [float(v) for v in combined["spread"]],
        "note": (
            "Spread is the published 10-year minus 2-year constant-maturity series. "
            "Inversion is an economic signal, not a timing rule; recessions can lag inversions."
        ),
    }


def dashboard(
    series_ids: list[str] | tuple[str, ...] | None = None,
    start: str | None = None,
    end: str | None = None,
) -> dict:
    """Dashboard payload: series, summaries, monthly-change correlations, yield curve, recessions."""
    meta = metadata()
    requested = [s.upper() for s in (series_ids or DEFAULT_SERIES)]
    if len(requested) > MAX_SERIES:
        raise DataError(f"At most {MAX_SERIES} macro series can be requested at once.")
    specs = [_resolve(s) for s in dict.fromkeys(requested)]
    payload_series = []
    all_specs = []
    for spec in specs:
        series, _ = load_series(spec["series_id"], start, end)
        payload_series.append(
            {
                "series_id": spec["series_id"],
                "dates": [str(ts.date()) for ts in series.index],
                "values": [float(v) for v in series.to_numpy()],
                "summary": _summary(spec, series),
            }
        )
        all_specs.append(spec)
    aligned = _monthly_aligned(all_specs, start, end)
    changes = aligned.pct_change(fill_method=None)
    correlation = changes.corr()
    return {
        "available": True,
        "dataset": {
            "dataset_id": meta["dataset_id"],
            "label": meta["label"],
            "provider": meta["provider"],
            "source_url": meta["source_url"],
            "license": meta["license"],
            "retrieved_at": meta["retrieved_at"],
            "start": meta["start"],
            "end": meta["end"],
            "is_synthetic": False,
        },
        "series": payload_series,
        "correlation": {
            "tickers": list(correlation.columns),
            "matrix": [[_safe(v) for v in row] for row in correlation.to_numpy()],
            "method": "Pearson correlation of month-end period-over-period percentage changes; mixed frequencies resampled to month-end.",
            "common_observations": int(correlation.dropna(how="all").shape[0]),
        },
        "yield_curve": _yield_curve(start, end),
        "recessions": _recessions(start, end),
        "caveats": meta["caveats"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def series_detail(series_id: str, start: str | None = None, end: str | None = None, transform: str = "level") -> dict:
    series, spec = load_series(series_id, start, end)
    if transform == "yoy":
        values = series.pct_change(periods=12 if spec["frequency"] == "monthly" else 4)
        values = values.dropna()
        transform_note = "Year-over-year percentage change at the native frequency."
    elif transform == "change":
        values = series.diff().dropna()
        transform_note = "Period-over-period change in native units."
    elif transform == "level":
        values = series
        transform_note = "Raw reported level in native units."
    else:
        raise DataError("transform must be one of level, change, yoy.")
    return {
        "series_id": spec["series_id"],
        "spec": spec,
        "transform": transform,
        "transform_note": transform_note,
        "dates": [str(ts.date()) for ts in values.index],
        "values": [float(v) for v in values.to_numpy()],
        "summary": _summary(spec, series),
        "caveats": metadata()["caveats"],
        "retrieved_at": metadata()["retrieved_at"],
    }
