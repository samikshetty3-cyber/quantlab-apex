# QuantLab REST API

Base URL (local): `http://127.0.0.1:8000`

- Interactive docs: `/docs`
- OpenAPI JSON: `/openapi.json`
- Version prefix: `/api/v1`
- Content type: `application/json` except multipart upload and file downloads

All calculations are server-side. Responses include dataset provenance and
assumptions/limitations. The API is unauthenticated by default because it is a
single-user local tool. Setting `QUANTLAB_API_TOKEN` enables an optional bearer
(or `X-QuantLab-Token`) gate on `/api/*`; `GET /api/v1/health`, `/openapi.json`,
`/docs`, and `/redoc` stay public. See [`SECURITY.md`](../SECURITY.md).

## Conventions and errors

- Tickers: `QLX-[A-Z]+` (bundled) or `UP-[A-F0-9]{10}` (uploads), case-insensitive.
- Dates: ISO `YYYY-MM-DD`, inclusive; omitted bounds use full history.
- Returns are decimals (`0.0512` = 5.12%); annualization is 252 days.
- VaR/CVaR are positive loss magnitudes.
- Request bodies are bounded; invalid inputs return 422.

```json
{
  "detail": "QLX-ALPHA has 20 observations in the selected range; at least 60 are required.",
  "required": 60,
  "available": 20,
  "type": "insufficient_data"
}
```

Types: `insufficient_data`, `data_error`, `optimization_error`,
`payload_too_large`, `rate_limited`, `internal_error`. Pydantic errors use the
standard `detail[]` array. No tracebacks are returned.

HTTP headers: `X-Content-Type-Options`, `X-Frame-Options: DENY`,
`Referrer-Policy: no-referrer`, `Permissions-Policy`, API CSP, and
`Cache-Control: no-store`.

## System

### `GET /api/v1/health`

```json
{
  "status": "ok",
  "version": "0.2.0",
  "dataset": {
    "id": "quantlab-synthetic-demo-v1",
    "label": "Synthetic demonstration data",
    "is_synthetic": true,
    "observations_per_series": 5217,
    "start": "2005-01-03",
    "end": "2024-12-31"
  }
}
```

### `GET /api/v1/meta`

Version, license, module availability, dataset metadata, disclaimer, docs paths.

## Market data

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/market/assets` | List datasets + benchmark + data notice |
| GET | `/api/v1/datasets` | List datasets with provenance |
| GET | `/api/v1/datasets/{ticker}` | Dataset descriptor including fingerprint/version |
| GET | `/api/v1/datasets/{ticker}/quality` | Coverage, gaps, missing fields, descriptive stats, warnings |
| POST | `/api/v1/datasets/upload` | Validated CSV/Parquet upload |
| GET | `/api/v1/market/prices` | Prices, benchmark, summary metrics, yearly returns |
| GET | `/api/v1/market/compare` | Cross-sectional comparison, max 10 tickers |
| GET | `/api/v1/market/long-run` | Real monthly U.S. equity study (1871–2024 snapshot) |

`prices` query: `ticker`, `start`, `end`.
`compare` query: `tickers` (comma-separated), `start`, `end`, `risk_free`.
`long-run` query: `window_months` (12, 36, 60, or 120; default 60), optional
`start`/`end`. The response distinguishes itself with `dataset.is_synthetic: false`,
annualizes monthly data with 12 periods (never 252), and embeds the locally built
provenance record, decade/subperiod tables, bootstrap intervals, variance ratios,
structural-break tests, drawdown episodes, and explicit limitations. The payload
is roughly 200 KB because it includes the full monthly series.

Upload: multipart field `file`; CSV/Parquet; ≤5 MB; required `date`, `close`;
optional `open`, `high`, `low`, `volume`; ≥60 valid rows; positive finite closes.
Response includes generated ticker, fingerprint, version, and a user-data notice.

## Backtesting and validation

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/backtest/strategies` | Strategy catalogue |
| POST | `/api/v1/backtest/run` | Single-asset backtest |
| POST | `/api/v1/backtest/walk-forward` | Rolling selection + embargoed OOS folds |
| POST | `/api/v1/backtest/diagnostics` | Sensitivity, block bootstrap, deflated Sharpe |
| POST | `/api/v1/backtest/multi-asset` | Rebalanced portfolio with cash/costs |

### `POST /api/v1/backtest/run`

```json
{
  "ticker": "QLX-ALPHA",
  "strategy": "ma_crossover",
  "start": "2015-01-01",
  "end": "2024-12-31",
  "fast_window": 20,
  "slow_window": 100,
  "lookback": 126,
  "ma_window": 20,
  "entry_z": 1.0,
  "exit_z": 0.0,
  "cost_bps": 10,
  "risk_free": 0.02,
  "benchmark": null
}
```

`strategy ∈ buy_hold | ma_crossover | momentum | mean_reversion`. Response:
dates, close, indicators, equity, drawdown, position, metrics, turnover, exposure,
trades (last 200; `trades_truncated`), yearly, assumptions, data notice.

### Walk-forward

Extends the backtest body with `train_days` (120–2520), `test_days` (40–1260),
`embargo_days` (0–60), and optional parameter grids (`fast_grid`, `slow_grid`,
`lookback_grid`, `ma_grid`, each 2–504). Returns folds, selected parameters,
selection stability, concatenated OOS equity, metrics, turnover, caveats.

### Diagnostics

Extends the backtest body with `simulations` (10–5000), `block_size` (2–120),
`seed`, `confidence`, and grids. Returns sensitivity rows/heatmap, circular block
bootstrap intervals, probabilities, and deflated Sharpe statistics.

### Multi-asset

```json
{
  "tickers": ["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE"],
  "start": "2015-01-01",
  "end": "2024-12-31",
  "mode": "risk_parity",
  "rebalance_days": 63,
  "lookback": 126,
  "cost_bps": 10,
  "slippage_bps": 5,
  "execution_delay": 1,
  "max_weight": 0.45,
  "initial_capital": 1000000,
  "risk_free": 0.02
}
```

`mode ∈ equal | inverse_vol | risk_parity | max_diversification | momentum`.
Returns equity, drawdown, weight history, trades, turnover, costs, yearly, and
assumptions.

## Volatility

### `POST /api/v1/volatility/analyze`

```json
{"ticker": "QLX-ALPHA", "start": "2010-01-01", "end": "2024-12-31", "windows": [21, 63], "ewma_decay": 0.94}
```

Sections: summary, per-window statistics, return distribution, rolling payload
with EWMA, range estimators (Parkinson/Garman-Klass), autocorrelation and
Ljung-Box, GARCH/GJR/EGARCH comparison, regimes, extremes, decades, fixed-
parameter forecast evaluation, notes.

## Risk

### `POST /api/v1/risk/analyze`

```json
{
  "ticker": "QLX-ALPHA",
  "benchmark": "QLX-BENCH",
  "start": "2015-01-01",
  "end": "2024-12-31",
  "risk_free": 0.02,
  "confidences": [0.95, 0.99],
  "corr_tickers": ["QLX-BRAVO", "QLX-CHARLIE"]
}
```

Sections: summary, CAPM/tracking statistics, historical tail risk, parametric
tail risk with assumptions, shock scenarios, historical stress episodes, rolling
correlation, correlation matrix, series, yearly, notes.

## Portfolio

### `POST /api/v1/portfolio/optimize`

```json
{
  "tickers": ["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE"],
  "start": "2015-01-01",
  "end": "2024-12-31",
  "risk_free": 0.02,
  "frontier_points": 30,
  "covariance": "ledoit_wolf",
  "max_weight": 0.5
}
```

`covariance ∈ sample | ledoit_wolf`. Returns inputs, weights for min-variance,
max-Sharpe, risk parity, max diversification, equal weight; stats; risk
contributions; frontier; OOS rows; return sensitivity; correlation clusters;
constraints; assumptions.

## Factors

### `POST /api/v1/factors/regress`

```json
{
  "ticker": "QLX-ALPHA",
  "start": "2010-01-01",
  "end": "2024-12-31",
  "risk_free": 0.02,
  "momentum_lookback": 126,
  "factors": ["MKT", "SMB", "HML", "RMW", "CMA"]
}
```

MKT is always included. Returns HAC loadings with confidence intervals, fit and
diagnostics (Jarque-Bera, Durbin-Watson, Breusch-Pagan, VIF, condition number),
factor statistics/correlation, residual histogram, chronological model
comparison, rolling exposures, and definitions/caveats.

## Monte Carlo and options

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/montecarlo/simulate` | Seeded GBM |
| POST | `/api/v1/montecarlo/advanced` | Historical/block bootstrap or correlated GBM |
| POST | `/api/v1/options/black-scholes` | Price, Greeks, parity, implied volatility |

GBM bounds: horizon 1–2520, simulations 10–20,000, seed 0–2³²−1, μ ∈ [−100%,100%],
σ ∈ (0,300%]. Advanced adds `method ∈ gbm | historical | block_bootstrap |
correlated_gbm`, `block_size`, and drawdown/convergence diagnostics.

Options accept spot, strike, time, rate, volatility, dividend yield, type, and an
optional `implied_price`. Response includes price, d1/d2, Greeks (per 1.00 and per
percentage point where relevant), parity difference, and assumptions.

## Machine learning

### `POST /api/v1/ml/run`

```json
{"ticker": "QLX-ALPHA", "task": "direction", "test_fraction": 0.3, "seed": 42, "include_ensemble": true}
```

`task ∈ direction | return`. Response: split/purge metadata, CV protocol, model
CV and test metrics, best-by-CV, baseline, permutation importance, test errors,
class balance, model cards, data notice. `GET /api/v1/ml/features` exposes feature
alignment for inspection.

## Macro

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/macro/status` | Snapshot availability, provider, series inventory, caveats |
| GET | `/api/v1/macro/dashboard` | Series, summaries, monthly-change correlation, yield curve, recessions |
| GET | `/api/v1/macro/series/{id}` | One series, `transform=level|change|yoy` |

Query `series` accepts up to 10 comma-separated IDs; dates are optional. Macro is a
fixed public snapshot, not a live or vintage feed. Revisions and release timing
are ignored.

## Research Studio

### Projects

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v1/research/projects` | Create project (name, hypothesis, description, assumptions, limitations) |
| GET | `/api/v1/research/projects` | List projects with run counts |
| GET | `/api/v1/research/projects/{id}` | Project with runs |
| GET | `/api/v1/research/methods` | Supported structured methods |
| GET | `/api/v1/research/compare?run_ids=...` | Compare 1–20 runs with a heterogeneity warning |
| GET | `/api/v1/research/projects/{id}/bundle.zip` | Project ZIP with reports, manifests, CSVs |

### Runs

| Method | Path | Body extras |
| --- | --- | --- |
| POST | `/api/v1/research/projects/{id}/runs/backtest` | Backtest body + `name`, `notes` |
| POST | `/api/v1/research/projects/{id}/runs/volatility` | Volatility body + `name`, `notes` |
| POST | `/api/v1/research/projects/{id}/runs/risk` | Risk body + `name`, `notes` |
| POST | `/api/v1/research/projects/{id}/runs/portfolio` | Portfolio body + `name`, `notes` |

Only structured methods are accepted. No user code is executed.

### Run records and artifacts

| Method | Path |
| --- | --- |
| GET | `/api/v1/research/runs/{run_id}` |
| GET | `/api/v1/research/runs/{run_id}/results.csv` |
| GET | `/api/v1/research/runs/{run_id}/report.md` |
| GET | `/api/v1/research/runs/{run_id}/manifest.json` |

The manifest includes project hypothesis/assumptions/limitations, full config,
dataset descriptors and fingerprints, package versions, artifact SHA-256 hashes,
and a reproduction request body.

### Legacy experiments

`POST/GET /api/v1/research/experiments`, `GET /api/v1/research/experiments/{id}`,
and `/results.csv` / `/report.md` remain available. The main UI uses projects.

## SDK and CLI

```bash
pip install -e sdk/python
quantlab health
quantlab datasets
quantlab quality QLX-ALPHA
quantlab prices QLX-ALPHA --start 2020-01-01
quantlab backtest QLX-ALPHA --strategy ma_crossover --cost-bps 10
quantlab walk-forward QLX-ALPHA --train-days 756 --test-days 252
quantlab risk QLX-ALPHA --benchmark QLX-BENCH
quantlab volatility QLX-ALPHA --windows 21,63
quantlab portfolio QLX-ALPHA QLX-BRAVO QLX-CHARLIE
quantlab factors QLX-ALPHA
quantlab monte-carlo QLX-ALPHA --simulations 2000 --seed 42
quantlab option --spot 100 --strike 100 --volatility 0.2
quantlab ml QLX-ALPHA --task direction
quantlab macro --series CPIAUCSL,UNRATE
quantlab research list
quantlab research run PROJECT_ID --method risk --params '{"ticker":"QLX-ALPHA"}'
quantlab research export RUN_ID --kind report --out report.md
```

The SDK raises `QuantLabConnectionError`, `QuantLabAPIError` (with `.status` and
`.payload`), and `QuantLabValidationError` (422). It performs no client-side math.

## Systemic risk laboratory

All payloads are hypothetical constructions. No interbank exposure data is used
or implied.

### `GET /api/v1/network/presets`

Returns the five preset topologies (id, label, description, node/edge counts,
analytic check), the supported asset classes, and the hypothetical-data notice.

### `POST /api/v1/network/simulate`

| Field | Type | Bounds |
| --- | --- | --- |
| `preset` | string | one of the preset ids |
| `nodes` | array | ≤ 40; `{id, name, kind, external_assets, external_liabilities, asset_class_exposures, x, y}` |
| `edges` | array | ≤ 200; `{source, target, amount}` |
| `shock` | object | asset class → number in [−1, 0] |
| `lgd` | number | [0, 1] |
| `model` | string | `clearing` or `threshold` |

Custom `nodes` replace the preset; both models are always computed. The response
contains per-node balance sheets, payments, shortfalls, default flags, credit
losses, centrality, edge payment ratios, clearing diagnostics, contagion rounds,
graph statistics, assumptions, and the hypothetical notice.

Errors: unknown preset, duplicate node id, unknown edge endpoint, self-loop,
negative exposure, unknown asset class, or positive shock → HTTP 422 with
`type: network_error`.

### `POST /api/v1/network/compare`

Applies one shock and LGD to several presets and returns one summary row per
topology plus caveats about non-comparability.

## Research diagnostics

### `POST /api/v1/diagnostics/audit`

| Field | Default | Notes |
| --- | --- | --- |
| `ticker` | required | bundled or uploaded series |
| `start`, `end` | null | inclusive window |
| `cost_bps` | 10 | 0 triggers a high-severity finding |
| `signal_lag` | 1 | 0 triggers a critical look-ahead finding |
| `parameter_trials` | 1 | 1–100,000 |
| `trial_sharpes` | null | ≤ 500; needed for a deflated Sharpe estimate |
| `train_start/end`, `test_start/end` | null | overlap is critical |
| `stated_out_of_sample` | false | without dates → high severity |
| `minimum_observations` | 252 | 30–10,000 |

Returns `findings` (severity, category, evidence, interpretation, limitation,
action), `checks` (pass/fail with detail), `scorecard` (counts, verdict, an
explicit non-credibility statement), optional `selection` statistics,
`undetectable_risks`, and the method description.

## Workflow builder

- `GET /api/v1/workflows/catalogue` — node types, typed ports, parameter bounds,
  limits, and enforced rules.
- `GET /api/v1/workflows/examples` — three runnable example graphs.
- `POST /api/v1/workflows/validate` — structure, params, typed ports, and
  acyclicity; no execution.
- `POST /api/v1/workflows/run` — executes a valid graph and returns results,
  execution log, assumptions, the canonical hash, and the data notice.

Validation failures return HTTP 422:

```json
{
  "detail": "Workflow validation failed.",
  "type": "workflow_error",
  "errors": [{"node": "bt", "port": "signal", "message": "..."}],
  "warnings": ["..."]
}
```

Limits: 20 nodes, 40 edges, no arbitrary code, one-bar signal lag that cannot be
disabled.

## Reproducibility bundles

- `GET /api/v1/research/projects/{id}/bundle.zip` — schema 1.0 archive with
  `manifest.json`, `CHECKSUMS.sha256`, `METHODOLOGY.md`, `RUNBOOK.md`,
  `project.json`, and per-run results, reports, and manifests.
- `GET /api/v1/research/projects/{id}/bundle-manifest.json` — the manifest plus a
  verification summary without downloading the archive.

Verify locally:

```bash
python scripts/verify_bundle.py quantlab-project-<id>.zip
```

Exit code 0 means every declared checksum matched; 1 means at least one failed.
A valid bundle proves file integrity, not scientific validity.
