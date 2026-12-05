# Data catalog

Every dataset reachable by the running application, with provenance, revision
policy, and redistribution status. The guiding rule: if a dataset is synthetic,
say so before the user sees a number.

## Summary

| ID | Kind | Frequency | Coverage | Observations | Redistributed? |
| --- | --- | --- | --- | --- | --- |
| `QLX-ALPHA` … `QLX-ECHO` | Synthetic equities | Daily | 2005-01-03 → 2024-12-31 | 5,217 each | Generated in-repo |
| `QLX-BENCH` | Synthetic index | Daily | 2005-01-03 → 2024-12-31 | 5,217 | Generated in-repo |
| `UPL-*` | User uploads | User-declared | User-declared | ≥ 60 | User's responsibility |
| `SHILLER-SP500-MONTHLY` | Real public equity series | Monthly | 1871-01-31 → 2024-09-30 | 1,845 | **Not redistributed** — built locally by `backend/scripts/fetch_shiller_data.py` |
| `MACRO-US-SNAPSHOT` | Real public macro series | Monthly / quarterly | Series-dependent | Series-dependent | **Not redistributed** — built locally by `backend/scripts/fetch_macro_snapshot.py` |

The two real datasets are absent from a fresh clone by design (see
`docs/DATA_LICENSES.md`). Both modules detect this and report how to build the
snapshot instead of failing ambiguously.

## Synthetic demonstration equities

- **Source**: `backend/scripts/generate_demo_data.py`, seed `20240617`.
- **Dynamics**: two-state volatility regimes, one common market factor, Student-t
  idiosyncratic shocks. Deliberately not calibrated to any real asset.
- **Revision policy**: none; regeneration is deterministic.
- **Fingerprint**: SHA-256 of each CSV is exposed by `/api/v1/datasets/{ticker}`.
- **Use**: software testing and teaching. No empirical claims are permitted.
- **Label**: `data_notice.is_synthetic = true` on every response; a warning badge
  is shown in the terminal header.

## Uploaded data

- **Accepted formats**: CSV (and Parquet where the parser is available), ≤ 5 MB.
- **Required**: a date column and a positive finite close column; at least 60
  valid rows.
- **Storage**: `backend/var/uploads/`, under a generated identifier; the original
  filename is never used as a path.
- **Metadata**: SHA-256, row count, coverage, version, adjustment note.
- **Revision policy**: none. The fingerprint identifies the exact file.
- **Licensing**: the uploader is responsible. QuantLab does not check rights.
- **Known limitation**: the parser cannot detect survivorship bias, splits, or
  dividend adjustments; the uploader must document them.

## Shiller long-run U.S. equity series

- **Provider**: Robert Shiller, "Irrational Exuberance" public dataset
  (<http://www.econ.yale.edu/~shiller/data.htm>).
- **Content**: monthly S&P Composite level, dividends, CPI, and a real
  total-return price series with dividends reinvested and CPI deflation.
- **Coverage**: 1871-01-31 → 2024-09-30, 1,845 months.
- **Retrieval**: 2026-12-04 for the published study, via `backend/scripts/fetch_shiller_data.py`. The file is built locally and is not committed.
- **Fingerprint**: `27b14a88ca1ced091e8f1433395fc51c43c7233ec73d7340d4ba75cd91a246f9`
  (1,845 data rows) — verified against `provenance.json`.
- **Revision policy**: the provider updates and revises history. QuantLab commits
  one snapshot and never silently refreshes it; replacing the file invalidates
  the analysis cache and changes the fingerprint.
- **Adjustment methodology**: real total return = nominal return with dividends
  reinvested, deflated by the CPI. The derived monthly log return is computed in
  `longrun.py`, not stored.
- **Redistribution**: the snapshot is **not** redistributed because no explicit
  grant is confirmed. Only derived statistics appear in the published reports;
  the row-level export `research/outputs/long_run/rolling_volatility.csv` is
  regenerated locally and gitignored. See `docs/DATA_LICENSES.md`.
- **Known limitations**: monthly closes hide intra-month losses; pre-1871 data
  does not exist; CPI methodology changes over 150 years; the series is a
  composite, not the modern S&P 500; dividends are modeled rather than observed
  tick-by-tick.

## U.S. macro snapshot

- **Provider**: FRED public CSV endpoint.
- **Series**: `CPIAUCSL`, `UNRATE`, `PAYEMS`, `GDPC1`, `INDPRO`, `FEDFUNDS`,
  `DGS2`, `DGS10`, `T10Y2Y`, `USREC`.
- **Retrieval**: 2026-12-04; built locally as a fixed snapshot.
- **Revision policy**: most series are revised; GDP and payrolls substantially.
  This is **not** a vintage/real-time database, so using it as if it were known
  at the time would introduce look-ahead bias. The UI states this.
- **Redistribution**: the snapshot is **not** redistributed; FRED's terms
  require the data owner's permission for third-party series. Derived statistics
  appear in bundles and reports. Build it locally with
  `backend/scripts/fetch_macro_snapshot.py`.
- **Known limitations**: monthly/quarterly frequency, seasonal adjustment
  differences, missing observations, and definitional changes over decades.

## What is deliberately absent

- No daily history for the 1929, 1987, 2000, 2008, 2020, or 2022 episodes. The
  Market Time Machine milestone was therefore not built; inventing dates or
  upsampling monthly data would be fabrication.
- No interbank exposure data. The systemic risk laboratory is explicitly
  hypothetical.
- No live market feed, no paid vendor data, no scraped content.

## Quality checks available in-app

`GET /api/v1/datasets/{ticker}/quality` reports coverage, expected business days,
missing business days, duplicate dates, missing values per column, non-positive
closes, invalid high/low relationships, extreme returns, and descriptive
statistics. For the long-run series, `provenance.json` records row counts and the
SHA-256, and `research/outputs/long_run/robustness.json` records the sensitivity
checks.
