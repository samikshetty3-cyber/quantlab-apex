# Data sources and licenses

QuantLab redistributes only data it is permitted to include. Every analytical
response carries provenance; the UI labels synthetic series.

## Release policy: no third-party historical data is redistributed

Two datasets used by the application are **not** committed to this repository:

| Dataset | Why it is excluded |
| --- | --- |
| Shiller long-run U.S. equity series | The author publishes the workbook for research and education and retains copyright; no explicit redistribution grant was found. |
| FRED U.S. macro snapshot | FRED's terms of use require the data owner's permission before third-party series are redistributed, and restrict commercial redistribution. No explicit grant covers this repository. |

Both are built locally with the scripts listed below and remain subject to their
providers' terms. `backend/data/real/` and `backend/data/macro/` are gitignored.
A fresh clone runs every module except `/long-run` and `/macro`, which return an
actionable "build the snapshot" message until those files exist. Historical-data-derived outputs and prior screenshots are excluded from the publication candidate. Regenerate locally subject to provider terms.

## Bundled market data

| Item | Source | License / status | Notes |
| --- | --- | --- | --- |
| `backend/data/demo/*.csv` | QuantLab synthetic generator, seed `20240617` | Apache-2.0 (project-generated) | **Not real market history.** Five synthetic equities and one synthetic index, 2005-01-03 → 2024-12-31, 5,217 sessions. Deterministic; no corporate actions. |
| Uploaded CSV/Parquet | User-provided | User responsibility | Stored locally under a server-generated ID. Do not upload or redistribute data you lack rights to. |

Tickers use the `QLX-` prefix specifically to prevent confusion with real
securities.

## Long-run U.S. equity series (not redistributed)

| Field | Value |
| --- | --- |
| Dataset | Monthly U.S. stock market total-return index and CPI, 1871-01 → 2024-09 |
| Compiler | Robert J. Shiller, Yale University, "Irrational Exuberance" dataset |
| Distribution point | `http://www.econ.yale.edu/~shiller/data/ie_data.xls` |
| Citation | Shiller, R. J. (2015). *Irrational Exuberance* (3rd ed.). Princeton University Press; data updated by the author. |
| License | Publicly distributed for research and education; the author retains copyright. **No redistribution grant is confirmed, so QuantLab does not redistribute it.** |
| Redistribution status | **Excluded from this repository.** `backend/data/real/` is gitignored; only the converter script and its documentation are published. |
| Build locally | `backend/scripts/fetch_shiller_data.py` (downloads, or `--offline` with a cached workbook; needs `xlrd`) |
| Adjustment | Nominal price and dividend series combined into a total-return index with dividends reinvested, then deflated by the CPI. Returns are therefore real total returns. |
| Provenance | The script writes `provenance.json` (source URL, retrieval time, SHA-256, row count, limitations). The snapshot used for the published study had SHA-256 `27b14a88ca1ced091e8f1433395fc51c43c7233ec73d7340d4ba75cd91a246f9` over 1,845 months. |
| Reuser obligation | Obtain the data from the author and comply with his terms. Do not republish the snapshot from this project. |

The provider revises history without publishing vintages, so a locally built
snapshot — not a live download — is the reference for every reported number.
This is the only real market-price dataset QuantLab can use; every `QLX-*`
ticker remains synthetic and is labeled as such.

## Macro snapshot (not redistributed)

| Field | Value |
| --- | --- |
| Provider / distribution point | Federal Reserve Bank of St. Louis (FRED) public CSV endpoint |
| Underlying series | U.S. Bureau of Labor Statistics, Bureau of Economic Analysis, Federal Reserve Board, U.S. Treasury, and the NBER recession indicator as distributed by FRED |
| Series | `CPIAUCSL`, `UNRATE`, `PAYEMS`, `GDPC1`, `INDPRO`, `FEDFUNDS`, `DGS2`, `DGS10`, `T10Y2Y`, `USREC` |
| License | U.S. federal statistical series are generally public-domain works, but FRED's terms of use require the data owner's permission before redistributing third-party series and restrict commercial redistribution. **No grant covering this repository is confirmed, so the snapshot is not redistributed.** |
| Redistribution status | **Excluded from this repository.** `backend/data/macro/` is gitignored. |
| Build locally | `backend/scripts/fetch_macro_snapshot.py` (network and `curl` required; not run automatically) |
| Attribution | Cite FRED and the originating agency (BLS, BEA, Federal Reserve Board, U.S. Treasury, NBER) in any publication that uses these series. |

The snapshot is **not** a live feed and **not** a vintage/real-time dataset.
Values are revised after first publication, and release timing is ignored. It is
unsuitable for point-in-time macro backtests.

## Fama-French factors

No published Fama-French data files are redistributed. QuantLab constructs
illustrative factors from the synthetic research universe using static metadata.
These are **not** the Fama-French factors, and results must not be presented as a
replication of Fama-French research.

## Third-party software

Software dependencies retain their own licenses. See `NOTICE` and the lockfiles
for versions. Generated charts and exported research reports contain only data
already loaded by the user's local instance.

## User responsibilities

- Build the two public snapshots yourself with the documented scripts; do not
  expect them in the repository.
- Verify redistribution rights before sharing uploaded datasets or exports.
- Do not upload personal, confidential, or licensed proprietary data to a shared
  instance.
- Cite the original statistical agencies and FRED when discussing macro results.
- Do not describe synthetic results as evidence about real securities.
