#!/usr/bin/env python3
"""Build the long-run U.S. equity snapshot locally from Shiller's public dataset.

Source
------
Robert J. Shiller, *Irrational Exuberance* (Princeton University Press), monthly
U.S. stock-market data: S&P Composite price, dividends, earnings, CPI, the
10-year Treasury yield, and Shiller's real total-return index. The workbook is
published by the author at <http://www.econ.yale.edu/~shiller/data.htm> and
mirrored on his current site.

Why a fixed local snapshot
-------------------------
The provider revises history (CPI rebasing, dividend and earnings restatements,
index composition changes). A file fetched at analysis time would therefore not
reproduce a published result. This script downloads once, records the source
SHA-256 and retrieval timestamp, and writes a normalized CSV that every analysis
reads. Re-running the converter over the same cached workbook reproduces the
CSV byte-for-byte; re-downloading may legitimately produce a different vintage.

Usage
-----
    .venv/bin/python backend/scripts/fetch_shiller_data.py            # download + convert
    .venv/bin/python backend/scripts/fetch_shiller_data.py --offline  # convert cached copy
    .venv/bin/python backend/scripts/fetch_shiller_data.py --source /path/ie_data.xls

Requires `xlrd` (legacy .xls reader), which is only needed for this script, not
for serving the application.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT_DIR = REPO_ROOT / "backend" / "data" / "real"
DEFAULT_CACHE_DIR = REPO_ROOT / "backend" / "var" / "cache"
SOURCE_URLS = (
    "https://img1.wsimg.com/blobby/go/e5e77e0b-59d1-44d9-ab25-4763ac982e53/downloads/ie_data.xls",
    "http://www.econ.yale.edu/~shiller/data/ie_data.xls",
)
USER_AGENT = "QuantLab/3.0 (research reproducibility; +https://github.com/)"
# The workbook's header is split across several merged rows, so names are read by
# validated column position rather than by searching for a label. ``EXPECTED_HEADERS``
# is checked on every run; a layout change raises instead of silently mis-mapping.
#  0 Date | 1 P | 2 D | 3 E | 4 CPI | 5 Date Fraction | 6 Rate GS10 |
#  7 Real Price | 8 Real Dividend | 9 Real Total Return Price |
#  10 Real Earnings | 11 Real TR Scaled Earnings | 12 CAPE
COLUMNS = [
    ("date", 0),
    ("sp500_nominal", 1),
    ("dividend", 2),
    ("earnings", 3),
    ("cpi", 4),
    ("long_rate", 6),
    ("real_price", 7),
    ("real_dividend", 8),
    ("real_total_return_price", 9),
    ("real_earnings", 10),
    ("cape", 12),
]
# Each header cell carries only the final word of its stacked label ("Real Price"
# appears as "Price"), so the checks below are the literal cells, not the full names.
EXPECTED_HEADERS = {0: "Date", 1: "P", 2: "D", 3: "E", 4: "CPI", 6: "Rate GS10", 7: "Price", 8: "Dividend", 9: "Price", 10: "Earnings", 12: "CAPE"}
MIN_ROWS = 1_000


class IngestError(RuntimeError):
    """Raised when the source workbook cannot be trusted or parsed."""


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(cache_dir: Path, *, timeout: int = 60, retries: int = 3) -> tuple[Path, str, str]:
    """Download the workbook into the cache directory, or reuse a valid cache hit."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / "shiller_ie_data.xls"
    if cached.exists() and cached.stat().st_size > 100_000:
        return cached, SOURCE_URLS[0], "cache"
    last_error: Exception | None = None
    for url in SOURCE_URLS:
        for attempt in range(1, retries + 1):
            try:
                request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    if response.status != 200:
                        raise IngestError(f"{url} returned HTTP {response.status}.")
                    payload = response.read()
                if len(payload) < 100_000:
                    raise IngestError(f"{url} returned only {len(payload)} bytes; expected an .xls workbook.")
                if payload[:4] != b"\xd0\xcf\x11\xe0":
                    raise IngestError(f"{url} did not return an OLE2 (.xls) workbook.")
                tmp = cached.with_suffix(".part")
                tmp.write_bytes(payload)
                tmp.replace(cached)
                return cached, url, "download"
            except (urllib.error.URLError, TimeoutError, OSError, IngestError) as exc:
                last_error = exc
                if attempt < retries:
                    time.sleep(1.5 * attempt)
    raise IngestError(
        f"Could not download the Shiller workbook. Last error: {last_error}. "
        "Use --source <path> with a manually downloaded ie_data.xls, or --offline "
        f"after placing the file at {cached}."
    )


def _parse_month(value) -> int:
    """Shiller encodes the month as a hundredths fraction: 1871.01 = Jan, 1871.1 = Oct."""
    fraction = float(value) - math.floor(float(value))
    month = int(round(fraction * 100))
    if not 1 <= month <= 12:
        month = int(round(fraction * 12 + 0.5))
    if not 1 <= month <= 12:
        raise IngestError(f"Cannot derive a month from date value {value!r}.")
    return month


def read_workbook(path: Path) -> pd.DataFrame:
    try:
        raw = pd.read_excel(path, sheet_name="Data", header=None)
    except Exception as exc:  # pandas/xlrd raise several unrelated types
        raise IngestError(
            f"Could not read sheet 'Data' from {path.name}: {type(exc).__name__}: {exc}. "
            "Install xlrd (`pip install xlrd`)."
        ) from exc
    header_row = None
    for index in range(min(30, len(raw))):
        values = {str(v).strip() for v in raw.iloc[index].tolist()}
        if "Date" in values and "P" in values:
            header_row = index
            break
    if header_row is None:
        raise IngestError("Header row with 'Date' and 'P' was not found in the workbook.")
    labels = [str(v).strip() for v in raw.iloc[header_row].tolist()]
    for index, expected in EXPECTED_HEADERS.items():
        actual = labels[index] if index < len(labels) else ""
        if actual != expected:
            raise IngestError(
                f"Unexpected workbook layout: column {index} is {actual!r}, expected {expected!r}. "
                "Re-inspect the sheet before trusting the conversion."
            )

    records: list[dict] = []
    for position in range(header_row + 1, len(raw)):
        row = raw.iloc[position]
        date_value = row.iloc[0]
        if pd.isna(date_value):
            continue
        try:
            year = int(math.floor(float(date_value)))
        except (TypeError, ValueError):
            continue
        if not 1800 <= year <= 2200:
            continue
        month = _parse_month(date_value)
        record: dict[str, object] = {"date": pd.Timestamp(year=year, month=month, day=1) + pd.offsets.MonthEnd(0)}
        for name, index in COLUMNS[1:]:
            value = row.iloc[index] if index < len(row) else None
            try:
                numeric = float(value) if value is not None and not pd.isna(value) else None
            except (TypeError, ValueError):
                numeric = None
            record[name] = numeric
        records.append(record)

    if not records:
        raise IngestError("No monthly rows were parsed from the workbook.")
    frame = pd.DataFrame.from_records(records)
    frame = frame.dropna(subset=["sp500_nominal", "real_total_return_price"])
    frame = frame.drop_duplicates(subset=["date"], keep="last").sort_values("date").reset_index(drop=True)
    if len(frame) < MIN_ROWS:
        raise IngestError(f"Parsed only {len(frame)} usable rows; expected at least {MIN_ROWS}.")
    if not frame["date"].is_monotonic_increasing:
        raise IngestError("Parsed dates are not monotonically increasing.")
    if frame["date"].duplicated().any():
        raise IngestError("Parsed dates contain duplicates after de-duplication.")
    if (frame["sp500_nominal"] <= 0).any() or (frame["real_total_return_price"] <= 0).any():
        raise IngestError("Non-positive price levels were found; the source layout may have changed.")
    monthly_gaps = frame["date"].diff().dt.days.dropna()
    if (monthly_gaps > 40).any():
        gap = frame.loc[monthly_gaps[monthly_gaps > 40].index[0], "date"]
        raise IngestError(f"Missing month(s) detected around {gap.date()}; refusing to publish a gapped series.")
    return frame


def write_snapshot(frame: pd.DataFrame, output_dir: Path, *, source_url: str, source: str, source_path: Path) -> tuple[Path, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "sp500_monthly.csv"
    lines = ["date," + ",".join(name for name, _ in COLUMNS[1:])]
    for _, row in frame.iterrows():
        cells = [row["date"].strftime("%Y-%m-%d")]
        for name, _ in COLUMNS[1:]:
            value = row[name]
            cells.append("" if value is None or (isinstance(value, float) and math.isnan(value)) else f"{value:.12g}")
        lines.append(",".join(cells))
    csv_bytes = ("\n".join(lines) + "\n").encode("utf-8")
    csv_path.write_bytes(csv_bytes)

    provenance = {
        "dataset_id": "SHILLER-SP500-MONTHLY",
        "title": "U.S. S&P Composite monthly price, dividend, earnings, CPI, and real total-return index",
        "compiler": "Robert J. Shiller, Irrational Exuberance dataset (Yale University)",
        "source_url": source_url,
        "citation": (
            "Shiller, R. J. (2015). Irrational Exuberance, 3rd ed., Princeton University Press, "
            "dataset chapter 26. Retrieved from the author's published workbook."
        ),
        "license": (
            "Publicly distributed by the author for research and education. QuantLab claims no "
            "ownership and does not sublicense. Verify the provider's terms before redistributing "
            "the raw workbook; the derived CSV is provided for reproducibility of the published study."
        ),
        "frequency": "monthly",
        "units": "index points (nominal unless the column name starts with 'real_'); CPI index level; rates in percent per annum",
        "coverage": {
            "start": frame["date"].iloc[0].strftime("%Y-%m-%d"),
            "end": frame["date"].iloc[-1].strftime("%Y-%m-%d"),
            "months": int(len(frame)),
            "years": round(len(frame) / 12.0, 1),
        },
        "adjustment_methodology": {
            "real_price": "Nominal price divided by the CPI level and rescaled so the 1871-01 observation equals 100 (as published by the provider).",
            "real_total_return_price": "Cumulative index of nominal price return plus dividends, deflated by CPI; dividends are accrued monthly.",
            "cape": "Cyclically adjusted price-to-earnings ratio: real price divided by the 10-year moving average of real earnings.",
            "long_rate": "10-year U.S. Treasury constant-maturity yield (percent), a monthly average.",
            "note": "No additional adjustment, interpolation, or gap filling is performed by QuantLab.",
        },
        "missing_values": {
            column: int(frame[column].isna().sum()) for column in frame.columns if column != "date"
        },
        "derived_returns": (
            "Monthly log returns are computed from real_total_return_price (dividends reinvested, "
            "CPI-deflated) and are therefore real total returns, not price-only returns."
        ),
        "known_limitations": [
            "Pre-1871 data do not exist in this source; the series starts in 1871-01.",
            "The S&P Composite before 1957 is a small set of large stocks, not today's S&P 500; composition changes are not modeled.",
            "Dividends and earnings before the 1920s are reconstructed and less reliable than the post-war data.",
            "The provider revises history; a later download is a different vintage and may not reproduce these numbers.",
            "Monthly close observations only: intra-month drawdowns and daily volatility are unobservable.",
            "Values are nominal index points as published; nothing here is a trading record or an investable return series.",
        ],
        "processed_at": datetime.now(timezone.utc).isoformat(),
        "processed_by": "backend/scripts/fetch_shiller_data.py",
        "source_file": {
            "retrieval": source,
            "name": source_path.name,
            "bytes": source_path.stat().st_size,
            "sha256": sha256_file(source_path),
        },
        "output_file": {
            "name": csv_path.name,
            "bytes": len(csv_bytes),
            "sha256": sha256_bytes(csv_bytes),
            "rows": int(len(frame)),
        },
    }
    provenance_path = output_dir / "provenance.json"
    provenance_path.write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    return csv_path, provenance_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, help="Use a local .xls workbook instead of downloading.")
    parser.add_argument("--offline", action="store_true", help="Use the cached workbook if present.")
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args(argv)

    try:
        if args.source:
            source_path = args.source.expanduser().resolve()
            if not source_path.exists():
                raise IngestError(f"Source workbook not found: {source_path}")
            source_url, retrieval = str(source_path), "local file"
        elif args.offline:
            source_path = args.cache_dir / "shiller_ie_data.xls"
            if not source_path.exists():
                raise IngestError(
                    f"--offline was requested but {source_path} is missing. Run without --offline once."
                )
            source_url, retrieval = SOURCE_URLS[0], "cache"
        else:
            source_path, source_url, retrieval = download(args.cache_dir)
        frame = read_workbook(source_path)
        csv_path, provenance_path = write_snapshot(
            frame, args.output_dir, source_url=source_url, source=retrieval, source_path=source_path
        )
    except IngestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"wrote {csv_path} ({len(frame)} months, {frame['date'].iloc[0].date()} -> {frame['date'].iloc[-1].date()})")
    print(f"wrote {provenance_path}")
    print(f"sha256(csv) = {sha256_file(csv_path)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
