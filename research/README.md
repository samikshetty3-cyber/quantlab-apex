# Research studies

Historical-derived reports and tables are excluded from the publication candidate. Generate locally before using --check; the synthetic study remains available. Output paths below describe generated files, not bundled historical results.

## Flagship: long-run equity volatility (real data)

`long_run_volatility.py` is an independent, offline study of monthly real total
returns of U.S. equities from 1871-01 to 2024-09, built on a locally fetched
Shiller snapshot (`backend/data/real/`, not redistributed — see
`docs/DATA_LICENSES.md`). Build it first with
`python backend/scripts/fetch_shiller_data.py`. The script does not call the
API; it recomputes
annualized volatility, geometric returns, decade and subperiod statistics,
moving-block bootstrap intervals, Lo–MacKinlay variance ratios, permutation
sup-F/sup-Wald break tests, Hansen instability, ADF, Ljung-Box, yearly HAC trend,
and drawdown episodes, then writes a Markdown report and CSV tables.

```bash
.venv/bin/python research/long_run_volatility.py          # regenerate outputs
.venv/bin/python research/long_run_volatility.py --check  # verify byte-identical outputs
```

Outputs live in `research/outputs/`: `LONG_RUN_VOLATILITY_REPORT.md` plus
`long_run/*.csv` (`decades`, `subperiods`, `annual_returns`,
`rolling_volatility`, `statistical_tests`, `drawdowns`, `summary`, `checks`) and
`robustness.json`. Numbers quoted anywhere in the documentation come from this
script; nothing is hand-entered. `rolling_volatility.csv` is a row-level copy of
the provider's series, so it is regenerated locally but gitignored and the
`--check` comparison ignores it.

Key caveats, repeated because they matter: the series is a fixed, revision-prone
snapshot; annualization uses 12 periods per year; permutation break tests assume
exchangeability that volatility clustering violates; the study is descriptive and
not a forecast. See `docs/METHODOLOGY.md` §16 and `docs/DATA_LICENSES.md`.

## Study B — historical drawdowns and hypothetical cascade risk

`crisis_risk.py` computes the deepest peak-to-recovery episodes and tail
frequencies of the real Shiller series, then separately sweeps a shock grid
through the five hypothetical network presets. The two halves are never combined
into one risk number; the report explains why that would be fabrication.

```bash
.venv/bin/python research/crisis_risk.py          # regenerate
.venv/bin/python research/crisis_risk.py --check  # verify byte-identical
```

Outputs: `outputs/CRISIS_RISK_REPORT.md`, `outputs/crisis_risk.json`.

## Study D — in-sample versus out-of-sample performance

`overfitting.py` ranks a 135-configuration moving-average grid on a training
window and evaluates the winner once on a holdout, then runs a controlled
pure-noise experiment showing how the maximum Sharpe grows with the number of
trials. Both components are methodological: the dataset is synthetic and the
noise experiment contains no market data.

```bash
.venv/bin/python research/overfitting.py          # regenerate
.venv/bin/python research/overfitting.py --check  # verify byte-identical
```

Outputs: `outputs/OVERFITTING_REPORT.md`, `outputs/overfitting.json`.

Studies C (diversification stability) and E (ML baselines) are not produced as
standalone publications. Their methods exist in `/portfolio` and `/ml`, but no
paper-quality output with uncertainty and robustness has been written.

## Example API study


`example_study.py` is the checked-in end-to-end study referenced by the
documentation. It calls the running QuantLab REST API and writes its outputs to
`research/outputs/`. It does not compute or hardcode performance numbers itself.

## What it studies

1. Four built-in strategies versus buy-and-hold on five **synthetic** assets.
2. Risk metrics, including historical VaR/CVaR and CAPM statistics.
3. Volatility regimes, decade comparisons, and GARCH(1,1) persistence.
4. Terminal dispersion from seeded one-year GBM simulations.

The report is a reproducibility and software-behavior demonstration. It makes no
claim about real markets and applies no significance or multiple-testing
correction. The universe is fixed, so survivorship bias is present by design.

## Run

Start the API first:

```bash
cd backend && ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then, from the repository root:

```bash
.venv/bin/python research/example_study.py
```

Override the API URL with `QUANTLAB_API_URL` if needed. The script exits non-zero
if the API is unreachable or returns an error.

## Outputs

| File | Contents |
| --- | --- |
| `outputs/config.json` | Exact parameters, generated timestamp, API version, dataset metadata |
| `outputs/strategy_results.csv` | Per-asset, per-strategy return/risk/turnover |
| `outputs/risk_metrics.csv` | Risk and tail-risk statistics |
| `outputs/volatility_regimes.csv` | Regime statistics and GARCH diagnostics |
| `outputs/decade_volatility.csv` | Decade-level volatility and tails |
| `outputs/monte_carlo.csv` | Seeded terminal distributions |
| `outputs/REPORT.md` | Narrative report with tables |

Code and input data are deterministic, so backtest/risk/volatility CSVs reproduce
byte-for-byte. Monte Carlo requires the recorded seeds. The generated timestamp
and report text change between runs.

## Verify determinism

```bash
sha256sum research/outputs/*.csv > /tmp/before.sha
.venv/bin/python research/example_study.py
sha256sum -c /tmp/before.sha
```

Do not describe this study as evidence of real strategy performance.
