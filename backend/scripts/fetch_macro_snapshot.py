"""Fetch a reproducible snapshot of public U.S. macroeconomic series from FRED.

Only U.S. federal statistical series are included (BLS, BEA, Federal Reserve,
NBER recession indicator). These are U.S. government works in the public domain;
FRED is credited as the distribution point. The script does not require an API
key and writes one CSV plus a metadata manifest.

Usage:
    python backend/scripts/fetch_macro_snapshot.py

The local snapshot lets QuantLab run offline. Re-run deliberately to update
it; every value is revision-prone, and the retrieval timestamp is recorded.
"""

from __future__ import annotations

import csv
import io
import json
import subprocess
import time
from datetime import date, datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
OUT_DIR = BASE_DIR / "data" / "macro"
START = date(1990, 1, 1)

SERIES = [
    ("CPIAUCSL", "Consumer Price Index for All Urban Consumers: All Items", "U.S. Bureau of Labor Statistics", "index (1982-84=100)", "monthly", "seasonally adjusted", "CPIAUCSL"),
    ("UNRATE", "Civilian Unemployment Rate", "U.S. Bureau of Labor Statistics", "percent", "monthly", "seasonally adjusted", "UNRATE"),
    ("PAYEMS", "Total Nonfarm Payroll Employment", "U.S. Bureau of Labor Statistics", "thousands of persons", "monthly", "seasonally adjusted", "PAYEMS"),
    ("GDPC1", "Real Gross Domestic Product", "U.S. Bureau of Economic Analysis", "billions of chained 2017 dollars", "quarterly", "seasonally adjusted annual rate", "GDPC1"),
    ("INDPRO", "Industrial Production Index", "Federal Reserve Board", "index (2017=100)", "monthly", "seasonally adjusted", "INDPRO"),
    ("FEDFUNDS", "Effective Federal Funds Rate", "Federal Reserve Board", "percent", "monthly", "not seasonally adjusted", "FEDFUNDS"),
    ("DGS2", "2-Year Treasury Constant Maturity Yield", "U.S. Department of the Treasury", "percent", "daily", "not seasonally adjusted", "DGS2"),
    ("DGS10", "10-Year Treasury Constant Maturity Yield", "U.S. Department of the Treasury", "percent", "daily", "not seasonally adjusted", "DGS10"),
    ("T10Y2Y", "10-Year minus 2-Year Treasury Spread", "U.S. Department of the Treasury", "percentage points", "daily", "not seasonally adjusted", "T10Y2Y"),
    ("USREC", "NBER-Based Recession Indicator", "National Bureau of Economic Research via FRED", "0/1 indicator", "monthly", "not applicable", "USREC"),
]


def fetch(series_id: str) -> list[tuple[str, float | None]]:
    """Download via curl.

    FRED's CSV endpoint stalls Python's urllib TLS reads in some sandboxes while
    curl succeeds immediately. curl is a documented prerequisite for refreshing
    the snapshot only; runtime code reads the local CSVs and never networks.
    """
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={series_id}&cosd={START.isoformat()}"
    last_error: Exception | None = None
    text = ""
    for attempt in range(3):
        try:
            completed = subprocess.run(
                ["curl", "-fsSL", "--max-time", "60", url],
                capture_output=True,
                check=True,
                timeout=70,
            )
            text = completed.stdout.decode("utf-8")
            break
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as exc:
            last_error = exc
            time.sleep(1.5 * (attempt + 1))
    if not text:
        raise RuntimeError(f"Could not download {series_id}: {last_error}")
    rows: list[tuple[str, float | None]] = []
    for row in csv.DictReader(io.StringIO(text)):
        raw_date = row.get("observation_date") or row.get("DATE") or ""
        raw_value = row.get(series_id) or row.get("VALUE") or ""
        if not raw_date:
            continue
        try:
            parsed = date.fromisoformat(raw_date)
        except ValueError:
            continue
        if parsed < START:
            continue
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            value = None
        rows.append((parsed.isoformat(), value))
    return rows


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = {
        "dataset_id": "quantlab-public-macro-us-v1",
        "label": "U.S. public macroeconomic indicators",
        "is_synthetic": False,
        "provider": "Federal Reserve Bank of St. Louis (FRED) distribution endpoint",
        "source_url": "https://fred.stlouisfed.org/",
        "license": "U.S. Government work (public domain); FRED attribution retained",
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "start": None,
        "end": None,
        "series": [],
        "caveats": [
            "This is a fixed snapshot, not a live feed; later revisions are not reflected.",
            "Release timing is ignored. Values were not necessarily known at their observation dates.",
            "Recession dates come from the NBER-based USREC indicator and are revised with hindsight.",
            "Annualization, deflation, and seasonal adjustments differ by series; read each unit.",
            "Do not compare levels across series without checking units and frequency.",
        ],
    }
    all_dates: list[str] = []
    for series_id, title, provider, units, frequency, adjustment, fred_id in SERIES:
        rows = fetch(series_id)
        if not rows:
            raise SystemExit(f"No observations returned for {series_id}")
        path = OUT_DIR / f"{series_id}.csv"
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["date", "value"])
            writer.writerows(rows)
        all_dates.extend(row[0] for row in rows)
        manifest["series"].append(
            {
                "series_id": series_id,
                "fred_id": fred_id,
                "title": title,
                "provider": provider,
                "units": units,
                "frequency": frequency,
                "seasonal_adjustment": adjustment,
                "file": path.name,
                "start": rows[0][0],
                "end": rows[-1][0],
                "observations": len(rows),
                "missing_values": sum(1 for _, value in rows if value is None),
            }
        )
        print(f"{series_id}: {len(rows)} observations -> {path.name}")
        time.sleep(0.4)
    manifest["start"] = min(all_dates)
    manifest["end"] = max(all_dates)
    (OUT_DIR / "metadata.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_DIR / 'metadata.json'}")


if __name__ == "__main__":
    main()
