# QuantLab architecture

## 1. System overview

```
Browser
  Next.js 16 App Router · React 19 · TypeScript · Tailwind v4
  local primitives · Plotly (client-only) · command palette · themes
        │ /api/v1/* (Next rewrite proxy; BACKEND_URL configurable)
        ▼
FastAPI 0.2.0 · Pydantic v2
  routers: system · market · backtest · analytics · research · macro
  middleware: security headers · body-size cap · local POST rate limit
  error handlers: data / insufficient / optimization / unhandled
        │
        ▼
Quant core (backend/app/core)
  data · metrics · backtest · validation · multiasset · volatility · risk
  portfolio · factors · montecarlo · options · ml · macro · research_engine
        │
        ├── SQLite research store (backend/var)
        ├── CSV/JSON research artifacts (backend/var/research)
        ├── user uploads (backend/data/uploads, generated IDs)
        └── data: synthetic demo + locally built public snapshots

sdk/python ──► REST API        scripts/ ──► dev, start, backup, restore
```

The SDK and browser do not duplicate quantitative logic. The browser formats and
renders values; all calculations are server-side Python.

## 2. Backend modules

| Module | Responsibility | Key invariants |
| --- | --- | --- |
| `core/data.py` | Registry, provenance, uploads, quality | Tickers pattern-validated; uploads use generated IDs; fingerprints SHA-256 |
| `core/metrics.py` | Returns, CAGR, volatility, Sharpe/Sortino/Calmar, drawdown, VaR/CVaR, CAPM | 252-day annualization; positive loss magnitudes; empty/NaN guards |
| `core/backtest.py` | Signals, one-bar lag, costs, trades | `position_t = signal_{t-1}`; costs on absolute turnover |
| `core/validation.py` | Walk-forward, embargo, sensitivity, block bootstrap, deflated Sharpe | Selection only on training data; test folds held out |
| `core/multiasset.py` | Rebalancing, cash, costs, slippage, delay, caps | Decisions and executions separated; weights ≤ cap; cash accounted |
| `core/volatility.py` | EWMA, range estimators, GARCH family, ACF, forecast scoring | Optional models fail explicitly with reasons |
| `core/risk.py` | Parametric tails, stress episodes, scenarios, rolling correlation | Historical windows selected ex post and labeled |
| `core/portfolio.py` | Shrinkage, optimizers, OOS, clustering, sensitivity | Long-only, fully invested, weight caps; PSD guards |
| `core/factors.py` | CAPM/3/5-factor + momentum, HAC OLS, rolling exposure | MKT included; factor sorts lagged; synthetic labels disclosed |
| `core/montecarlo.py` | GBM, bootstrap, correlated paths, drawdowns | Seeded, bounded, model assumptions returned |
| `core/options.py` | Black-Scholes, Greeks, implied volatility | Put-call parity checked numerically; European only |
| `core/ml.py` | Causal features, purge, time-series CV, model cards | Test metrics never select models; scaling inside folds |
| `core/macro.py` | Fixed public snapshot, transformations, yield curve | Revision/release caveats on every response |
| `core/research_engine.py` | Four structured method adapters | No arbitrary code; structured parameters only |
| `store.py` | Projects, runs, artifacts, manifests, reports | Parameterized SQL; bounded record counts |
| `security.py` | Headers, body cap, rate limit | Local resource guard, not an auth boundary |

## 3. Request lifecycle

1. Middleware checks declared body size and POST rate.
2. Pydantic validates types and bounds.
3. Router calls a core function with explicit configuration.
4. Core loads data through the registry, aligns dates, checks minimum observations,
   and computes.
5. Domain errors map to 422 with readable `detail` and a machine-readable `type`.
6. Responses include series/metrics plus assumptions and `data_notice`.
7. Security headers and `Cache-Control: no-store` are added to API responses.

## 4. Data model and provenance

**Demo data.** Committed CSVs + `metadata.json`; cached frames; deterministic
generator with seed `20240617`; synthetic flag true everywhere.

**Uploads.** CSV/Parquet normalized, deduplicated, validated for positive finite
closes and ≥60 rows, stored as `UP-<random>` with sidecar metadata. User filename
is descriptive metadata only, never a path.

**Macro.** Committed CSVs + metadata retrieved from FRED's public CSV endpoint.
Summaries, changes, yield curve, monthly-change correlations, and USREC recession
periods. Fixed snapshot, explicitly not point-in-time.

**Fingerprints.** Dataset descriptors carry SHA-256 content hashes. Research runs
store descriptors and write manifests with artifact hashes.

## 5. Look-ahead and leakage controls

- Backtest signals are lagged one bar; buy-and-hold is the only exception.
- Factor momentum uses a prior ranking and one-day lag.
- Walk-forward selects parameters on trailing train blocks and applies them to
  later test blocks with an embargo gap.
- ML features use only lagged/causal information; a purge gap separates train and
  test; CV is expanding and time-ordered.
- Tests assert timing, feature stability under truncation, and purge placement.

## 6. Persistence

SQLite tables: `research_projects`, `research_runs`, legacy `experiments`.
Artifacts are written to `backend/var/research/<run>.csv` and `.json`; uploads to
`backend/data/uploads`. Reports are generated on demand from stored records, so
format improvements are retroactive. Project bundles are ZIPs assembled from the
record and artifacts.

Backups copy `backend/var` and `backend/data/uploads`. There is no encryption at
rest; protect the local filesystem.

## 7. Frontend

- `app/layout.tsx`: theme boot script, global metadata, shell.
- `components/shell.tsx`: collapsible sidebar, mobile drawer, command palette,
  glossary, health, theme toggle, footer disclosure.
- `components/plot.tsx`: lazy Plotly, CSS-variable theme, resize observer, PNG
  export.
- `lib/use-api.ts`: abortable GET and mutation hooks.
- `lib/types.ts`: response contracts.
- `lib/format.ts`, `lib/download.ts`, `lib/glossary.ts`: shared formatting/exports
  and definitions.
- Pages are client components; charts render only after data arrives. Error and
  loading states are explicit.

## 8. Testing

- Unit/API tests with controlled series and independently computed expectations.
- Hypothesis properties for drawdown, put-call parity, monotonicity, and
  brute-force drawdown equivalence.
- Security tests for headers, CSP behavior, body cap, and rate limiting.
- Research contract tests for all four methods, manifests, bundle contents, and
  deterministic reruns.
- Frontend Vitest tests for formatting, filenames, and glossary integrity.
- Live integration tests hit an actual uvicorn process.

## 9. Determinism

Demo data, deterministic methods, and seeded simulation all return enough context
to reproduce. Library upgrades can change last digits in optimizers and ML.
Manifests record package versions. Macro revisions change fingerprints.

## 10. Performance

Measured medians are in `docs/BENCHMARKS.md`: data load <1 ms, single backtest
~66 ms, walk-forward ~0.8 s, volatility/risk suites ~0.28 s, five-factor regression
~1.2 s, ML ~0.25 s, Black-Scholes <1 ms on the development machine. These are
local single-process figures, not throughput guarantees.

## 11. Extension points

- **Strategy:** add a label and signal branch; preserve the lag; add controls and
  timing tests.
- **Factor:** extend construction, document labels and limitations, update schema
  enum and UI.
- **Provider:** add a cached adapter with env-only credentials and provenance;
  never fabricate missing observations.
- **Statistic:** add to core, document formula/units, test against an independent
  calculation, surface uncertainty.
- **Research method:** add a Pydantic request + adapter + manifest/report fields;
  do not accept arbitrary code.

## 12. Deployment posture

Local by default, loopback-bound. For shared use, add TLS, authentication,
authorization, shared rate limiting, request logging with redaction, encrypted
storage, and a reverse proxy. SQLite may be replaced if concurrent writes matter.
Docker files are provided as a starting point but were not built in this
environment.
