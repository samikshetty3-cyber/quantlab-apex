# QuantLab Apex

**An open-source quantitative research terminal.** Transparent mathematics,
explicit data provenance, reproducible experiments, and a professional analytical
interface.

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](backend/requirements.txt)
[![Node 20+](https://img.shields.io/badge/Node-20%2B-339933.svg)](frontend/package.json)
[![Status: 0.2.0 alpha](https://img.shields.io/badge/status-0.2.0%20alpha-orange.svg)](CHANGELOG.md)

QuantLab is a working application, not a product mockup. Every displayed number is
computed by the FastAPI backend from a bundled **synthetic demonstration dataset**,
a user-uploaded CSV/Parquet file, or a **public dataset you fetch locally** (a
150-year U.S. equity series and a U.S. macro snapshot). There are no paid feeds,
fabricated metrics, fake users, or simulated integrations.

> **Research and education only.** QuantLab is not an investment adviser, broker,
> or fiduciary. It provides no personalised advice, live trading, or brokerage
> connectivity. Bundled market data is synthetic and labelled. Historical results
> do not predict future performance.

---

## Demonstration

[Open the read-only synthetic demo](https://samikshetty3-cyber.github.io/quantlab-apex/). It displays volatility, drawdown, and a normalized price chart from the bundled QLX-ALPHA series.

## What is implemented

| Module | Status | Capabilities |
| --- | --- | --- |
| Landing & terminal shell | Implemented | Responsive navigation, command palette (`Ctrl/Cmd+K`), light/dark themes, glossary, chart PNG export, skeletons, accessible forms |
| Data Explorer | Implemented | Search, quality report, coverage/gaps, fingerprints, provenance, CSV/JSON export, CSV/Parquet upload, descriptive statistics |
| Backtesting | Implemented | Buy & hold, MA crossover, momentum, mean reversion; lagged signals; costs; equity/drawdown/trades |
| Strategy Laboratory | Implemented | Walk-forward selection, embargo, sensitivity heatmaps, block bootstrap, deflated Sharpe, multi-asset accounting |
| Volatility | Implemented | EWMA, Parkinson, Garman-Klass, GARCH/GJR/EGARCH, regimes, ACF/Ljung-Box, forecast scoring |
| Risk | Implemented | Sharpe/Sortino/Calmar, historical and parametric VaR/CVaR, stress episodes, scenarios, rolling correlation |
| Portfolio | Implemented | Mean-variance frontier, Ledoit-Wolf shrinkage, risk parity, max diversification, caps, OOS, clustering |
| Factors | Implemented | CAPM, three-factor, five-factor (RMW/CMA), momentum, HAC errors, diagnostics, rolling exposures, OOS model comparison |
| Monte Carlo | Implemented | Seeded GBM, historical/block bootstrap, correlated paths, drawdowns, convergence, percentile bands |
| Derivatives | Implemented | Black-Scholes European calls/puts, Greeks, parity check, implied-volatility solve |
| ML Lab | Implemented | Causal features, purge gap, time-series CV, baselines/regularized/tree models, permutation importance, model cards |
| Long-run real data | Optional dataset | Local Shiller monthly U.S. equity snapshot (1871–2024), real total returns, decade/subperiod statistics, bootstrap intervals, variance ratios, break tests, drawdowns |
| Macro | Optional dataset | Ten sourced U.S. series, yield curve, NBER recession overlays, correlations, revision caveats |
| Research Studio | Implemented | Projects, hypotheses, four structured methods, run comparison, CSV/report/manifest, versioned reproducibility bundles with SHA-256 checksums and a verifier |
| Systemic Risk Lab | Implemented | Hypothetical networks, Eisenberg–Noe clearing, threshold contagion, centrality, concentration, topology comparison, round playback, export |
| Strategy Builder | Implemented | Validated typed DAG, cycle detection, real backend execution, undo/redo, save/load, JSON import/export, execution log |
| Research Diagnostics | Implemented | 15 deterministic checks with severity, evidence, corrective actions, and an explicit list of undetectable risks |
| Quant Academy | Implemented | Eight lessons, formulas, worked examples, return calculator, glossary, knowledge checks |
| Python SDK & CLI | Implemented | Dependency-free typed client and `quantlab` CLI for all major modules |
| Developer Platform | Implemented | OpenAPI docs, endpoint inventory, examples, error and security contracts |

Known gaps: [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md).

---

## Quick start

Requirements: Python 3.11+ (verified 3.13.5), Node.js 20+ (verified 24.18.0), npm.
No API keys and no paid services are required.

```bash
git clone https://github.com/samikshetty3-cyber/quantlab-apex.git quantlab
cd quantlab

python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
(cd frontend && npm install)

# Option A — both services in development mode:
scripts/dev.sh

# Option B — production candidate (builds on first run, reuses healthy services):
scripts/start.sh
```

- Web: <http://127.0.0.1:3000>
- API: <http://127.0.0.1:8000>
- OpenAPI docs: <http://127.0.0.1:8000/docs>
- Health: <http://127.0.0.1:8000/api/v1/health>

The frontend proxies `/api/v1/*` to `BACKEND_URL` (default
`http://127.0.0.1:8000`). Copy [`.env.example`](.env.example) to `.env` and export
the values with your process manager; QuantLab does not auto-load `.env`.

### Optional: enable the two real-data modules

The Shiller long-run equity series and the FRED macro snapshot are **not
redistributed** with this repository, because neither provider grants a
redistribution right this project can rely on (see
[`docs/DATA_LICENSES.md`](docs/DATA_LICENSES.md)). Everything else runs without
them; `/long-run` and `/macro` show an actionable message until you build the
snapshots locally.

```bash
.venv/bin/pip install xlrd                          # only for the Shiller converter
.venv/bin/python backend/scripts/fetch_shiller_data.py     # -> backend/data/real/
.venv/bin/python backend/scripts/fetch_macro_snapshot.py   # -> backend/data/macro/ (needs curl)
```

Both write a provenance manifest next to the data. They are gitignored, so your
local snapshots never enter a commit.

### Manual startup

```bash
cd backend && ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
cd frontend && npm run dev        # or: npm run build && npm run start
```

Services bind to loopback. The local build has **no authentication**; do not
expose it publicly. See [`SECURITY.md`](SECURITY.md) and
[`docs/DEPLOYMENT_DEMO.md`](docs/DEPLOYMENT_DEMO.md).

---

## Verification

GitHub Actions checks backend, SDK, frontend, and live API integration. The
optional historical datasets are excluded from the snapshot, so tests requiring
them skip when the local snapshots are absent.

### Research publications

| Study | Subject | Data | Reproduce |
| --- | --- | --- | --- |
| A | Long-run U.S. equity volatility and regimes | Public (Shiller monthly, fetched locally) | `research/long_run_volatility.py --check` |
| B | Historical drawdowns and hypothetical cascade risk | Public + hypothetical networks | `research/crisis_risk.py --check` |
| D | In-sample vs out-of-sample and selection inflation | Synthetic + simulation | `research/overfitting.py --check` |

Studies C and E are not produced as standalone papers; their methods exist in
`/portfolio` and `/ml`. None of these are peer-reviewed.

---

## Architecture

```
Next.js 16 (React 19, TypeScript, Tailwind v4)
  ├── plotly.js (client-only, lazy loaded)
  ├── client-side formatting/exports only
  └── /api/v1/* proxy ──► FastAPI (Python 3.11+)
                            ├── Pydantic-validated REST API
                            ├── security headers, body-size cap, local rate limit
                            ├── quant engine (NumPy, pandas, SciPy, statsmodels,
                            │   scikit-learn, arch)
                            ├── dataset registry + SHA-256 fingerprints
                            ├── SQLite research store + CSV/JSON artifacts
                            └── locally built public snapshots (gitignored)

sdk/python ──► REST API          research/ ──► reproducible studies A, B, D
```

| Path | Contents |
| --- | --- |
| `backend/app` | FastAPI app, routers, schemas, security middleware, quant core |
| `backend/app/core/network.py` | Eisenberg–Noe clearing, threshold contagion, graph metrics |
| `backend/app/core/diagnostics.py` | Deterministic research checks |
| `backend/app/core/workflow.py` | Typed DAG validation and execution |
| `backend/app/core/repro.py` | Reproducibility bundles and verification |
| `backend/data/demo` | Deterministic synthetic OHLCV + metadata |
| `backend/tests` | Unit, API, property, security, research-contract tests |
| `frontend` | Next.js terminal, Vitest unit tests |
| `sdk/python` | Installable SDK and CLI |
| `research` | [Reproducible example studies](research/README.md) |
| `docs` | Architecture, API, methodology, audits, licences, reproducibility |
| `tests/integration` | Live HTTP tests |

More: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Data provenance

### Bundled market data (synthetic)

`backend/data/demo` contains five synthetic equities and one synthetic index over
2005-01-03 → 2024-12-31 (5,217 sessions). The generator
([`backend/scripts/generate_demo_data.py`](backend/scripts/generate_demo_data.py))
uses seed `20240617` and reproduces identical prices. Dynamics: two-state
volatility regimes, a common market factor, and Student-t idiosyncratic shocks.
Tickers are prefixed `QLX`; every relevant API response includes
`data_notice.is_synthetic = true`.

### Public data (built locally, not redistributed)

| Dataset | Build | Terms |
| --- | --- | --- |
| Shiller monthly U.S. equity total return, 1871-01 → 2024-09, 1,845 months | `backend/scripts/fetch_shiller_data.py` | Author retains copyright; no confirmed redistribution grant → excluded from this repo |
| Ten U.S. macro series (`CPIAUCSL`, `UNRATE`, `PAYEMS`, `GDPC1`, `INDPRO`, `FEDFUNDS`, `DGS2`, `DGS10`, `T10Y2Y`, `USREC`) | `backend/scripts/fetch_macro_snapshot.py` | FRED terms require the data owner's permission for third-party series → excluded from this repo |

Each script writes a provenance manifest with source URL, retrieval time, SHA-256,
row count, and known limitations. Because both providers revise history without
publishing vintages, a locally built snapshot — not a live download — is the
reference for every reported number. Full details:
[`docs/DATA_LICENSES.md`](docs/DATA_LICENSES.md) and
[`docs/DATA_CATALOG.md`](docs/DATA_CATALOG.md).

### Uploads

CSV and Parquet, ≤ 5 MB, one series, required `date`/`close`, at least 60 valid
rows, positive finite closes. Stored under server-generated IDs with SHA-256,
version, and adjustment metadata. Original filenames are never filesystem paths.

---

## Quantitative conventions

- Simple returns for performance/risk; log returns for volatility and GARCH.
- 252 trading days; volatility = daily σ × √252. The long-run monthly study uses
  12 periods per year and says so everywhere.
- Backtest signals lag one bar: `position_t = signal_{t-1}`.
- Costs: `|Δposition| × cost_bps / 10,000`, charged on turnover.
- VaR/CVaR are positive loss magnitudes; parametric VaR assumes normality.
- Walk-forward selects on training folds only; test folds are never used for
  selection.
- ML uses a purge gap and expanding time-series CV; test metrics never select the
  model.
- Portfolio weights are long-only and sum to one under configured caps.
- Monte Carlo is seeded and bounded; output describes the model, not the future.
- Factor factors are constructed from synthetic metadata, **not** published
  Fama-French data.

Full formulas and bias disclosures: [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md)
and the in-app `/methodology` page.

---

## API, SDK, and CLI

```bash
.venv/bin/pip install -e sdk/python
.venv/bin/quantlab health
.venv/bin/quantlab backtest QLX-ALPHA --strategy ma_crossover --cost-bps 10
.venv/bin/quantlab risk QLX-ALPHA --benchmark QLX-BENCH
.venv/bin/quantlab research list
```

```python
from quantlab_sdk import QuantLabClient

client = QuantLabClient("http://127.0.0.1:8000")
project = client.create_project(
    "Volatility persistence",
    "Daily realized volatility is persistent in the synthetic sample.",
)
run = client.run_project(project["id"], "volatility", name="Baseline", ticker="QLX-ALPHA")
print(run["metrics"])
client.download_run(run["id"], "manifest", "manifest.json")
```

API reference: [`docs/API.md`](docs/API.md) and the live `/docs`. SDK README:
[`sdk/python/README.md`](sdk/python/README.md). Validation failures return HTTP
422 with a readable `detail` and error `type`; no stack traces are returned.

---

## Security posture

Implemented today: security headers, declared-body-size cap, per-client POST rate
limit, strict CORS, no arbitrary code execution, parameterised SQL, and an
optional constant-time API token gate (`QUANTLAB_API_TOKEN`) for API-only
deployments.

**This is a local, single-user application.** It has no user accounts, no TLS, no
per-user isolation, and no distributed rate limiting. Run it on loopback, or
behind an authenticated reverse proxy; [`SECURITY.md`](SECURITY.md) lists the
required controls and [`docs/DEPLOYMENT_DEMO.md`](docs/DEPLOYMENT_DEMO.md) gives a
restricted public-demo plan (authentication, HTTPS, resource limits, per-session
isolation) for the full terminal. The hosted demo serves a static page with synthetic statistics.

Operations: `scripts/backup.sh` and `scripts/restore.sh`. Optional container
files are included for local use.

---

## Project conventions

- Never fabricate data, metrics, users, integrations, or research findings.
- Label synthetic data at the API and UI layers.
- No look-ahead or leakage; test timing invariants.
- State units, annualization, assumptions, and limitations with the result.
- Prefer a smaller rigorously validated feature over superficial breadth.
- Keep the application runnable and preserve working behaviour.

## Documentation

| Document | Purpose |
| --- | --- |
| [`docs/WHITEPAPER.md`](docs/WHITEPAPER.md) | Technical narrative |
| [`docs/WALKTHROUGH.md`](docs/WALKTHROUGH.md) | Five-minute feature walkthrough |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Components, requests, storage |
| [`docs/METHODOLOGY.md`](docs/METHODOLOGY.md) | Formulas, estimators, bias disclosures |
| [`docs/API.md`](docs/API.md) | Endpoint reference |
| [`docs/DATA_CATALOG.md`](docs/DATA_CATALOG.md) | Datasets, revision policy, redistribution status |
| [`docs/DATA_LICENSES.md`](docs/DATA_LICENSES.md) | Data licences and why two datasets are excluded |
| [`docs/REPRODUCIBILITY.md`](docs/REPRODUCIBILITY.md) | Bundles, fingerprints, environment capture |
| [`docs/KNOWN_LIMITATIONS.md`](docs/KNOWN_LIMITATIONS.md) | Blunt list of what it cannot do |
| [`docs/ADVERSARIAL_REVIEW.md`](docs/ADVERSARIAL_REVIEW.md) | Strongest remaining criticisms |

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md), [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md),
and the issue/PR templates. CI runs backend, SDK, frontend, and live integration
checks.

## License

Apache License 2.0 — see [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE). Third-party
data is not redistributed. QuantLab is not affiliated with or endorsed by any data
vendor, exchange, or financial institution.
