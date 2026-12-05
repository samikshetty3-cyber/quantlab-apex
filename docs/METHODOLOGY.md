# QuantLab methodology

This document defines implemented calculations, units, assumptions, and
limitations. The in-app `/methodology` page mirrors the key points. If code and
documentation disagree, treat it as a bug.

## 1. Data provenance

### Bundled market data

- Generator: `backend/scripts/generate_demo_data.py`, seed `20240617`
- Coverage: 2005-01-03 → 2024-12-31, 5,217 business days
- Instruments: `QLX-ALPHA` … `QLX-ECHO`, index `QLX-BENCH`
- Prices are synthetic unadjusted closes with derived OHLC/volume; no corporate
  actions; license Apache-2.0
- A regime-switching common market factor plus Student-t idiosyncratic shocks
  generates returns; this is **not real market history**

### Uploads

CSV/Parquet, one series, required `date`/`close`; optional OHLCV. Normalization
lowercases columns, parses dates, drops missing/non-positive closes, sorts,
keeps the last duplicate, requires ≥60 rows, and rejects multi-ticker files.
Files are stored under generated `UP-` identifiers with a SHA-256 fingerprint and
metadata sidecar. No original filename becomes a path.

### Macro snapshot

Ten U.S. public series from FRED's public CSV endpoint, built locally under
`backend/data/macro` by `backend/scripts/fetch_macro_snapshot.py` and refreshed
only by that script. The snapshot is not redistributed with the repository, is
fixed, revision-prone, and not release-time aware. It must not be treated as
point-in-time data. Provenance and license: `docs/DATA_LICENSES.md`.

## 2. Returns and annualization

- Performance/risk: simple daily returns, `r_t = P_t/P_{t−1} − 1`.
- Volatility/GARCH: daily log returns, `r_t = ln(P_t/P_{t−1})`.
- 252 trading days per year.
- Annualized volatility: sample std (`ddof=1`) × √252.
- CAGR: `(∏(1+r_t))^(252/n) − 1`.
- Decimal fractions everywhere; the UI multiplies by 100 for display.

## 3. Backtesting and validation

### Timing and costs

```
signal_t ∈ {0,1}, using information through close t
position_t = signal_{t−1}          (buy-and-hold: long from bar 1)
turnover_t = |position_t − position_{t−1}|
net_return_t = position_t × r_t − turnover_t × cost_bps/10,000
```

Signals lag one bar, so a signal formed at close `t` earns from `t+1`. Costs are
charged on absolute turnover, including entry. Benchmarks are costless.

### Strategies

| Strategy | Signal |
| --- | --- |
| Buy & hold | Always long |
| MA crossover | Long when `SMA(fast) > SMA(slow)` |
| Momentum | Long when trailing `lookback` return > 0 |
| Mean reversion | Enter when z ≤ −`entry_z`; exit when z ≥ `exit_z` |

### Walk-forward validation

Rolling train/test blocks. Candidate parameters are ranked on training Sharpe and
applied to the next test block; an embargo gap is removed between train and test.
Test windows are never used for selection. The response reports fold detail,
selection stability, concatenated out-of-sample equity, turnover, and coverage.
This is not full combinatorial purged cross-validation.

### Sensitivity, bootstrap, and multiple testing

- A one- or two-dimensional parameter grid is evaluated in-sample for descriptive
  sensitivity; the best cell is not an out-of-sample result.
- Circular block bootstrap resamples contiguous return blocks to preserve
  short-range dependence. Intervals are percentile intervals at the requested
  confidence.
- Deflated Sharpe follows the Bailey–López de Prado framework: the observed Sharpe
  is compared with the expected maximum under the null given the number of trials
  and the non-normal moments of returns. The implementation is an approximation,
  not a correction for every selection channel.

### Multi-asset simulation

Weights are chosen at decision dates from trailing data, then executed after a
one-bar delay (if configured). Turnover pays cost plus slippage; cash earns the
risk-free rate; weights are capped long-only. Rebalancing, holdings, and costs are
tracked explicitly. No borrow, taxes, market impact, or intraday fills.

## 4. Volatility

```
rolling_vol_t(w) = std(log returns over w, ddof=1) × √252
EWMA: σ²_t = λσ²_{t−1} + (1−λ) r²_t
Parkinson: σ = sqrt(mean(ln(H/L)² / (4 ln 2))) × √252
Garman-Klass: σ = sqrt(mean(0.5 ln(H/L)² − (2ln2−1) ln(C/O)²)) × √252
```

Range estimators require valid OHLC. GARCH family:

```
GARCH:  σ²_t = ω + α ε²_{t−1} + β σ²_{t−1}
GJR:    σ²_t = ω + α ε²_{t−1} + γ ε²_{t−1}·1[ε<0] + β σ²_{t−1}
EGARCH: ln σ²_t = ω + α(|z_{t−1}|−E|z|) + γ z_{t−1} + β ln σ²_{t−1}
```

Fit by maximum likelihood on percent log returns with Gaussian innovations,
then rescaled to annualized decimal volatility. Requires ≥250 observations.
Persistence, half-life, unconditional volatility, AIC/BIC, and a forecast are
reported. Models may fail to converge; the response explains unavailability.

Autocorrelation and Ljung-Box tests describe return and squared-return dependence.
Forecast evaluation freezes parameters at a chronological split and scores
one-step variance forecasts on the later block with MSE and QLIKE, including skill
versus a constant-variance forecast. Regimes are in-sample terciles, not forecasts.
Decade comparisons are descriptive.

## 5. Risk

Uses simple returns; `rf` is annual and converted per day.

| Metric | Definition |
| --- | --- |
| Cumulative return | `∏(1+r_t) − 1` |
| CAGR | `(1+cumulative)^(252/n) − 1` |
| Volatility | `std(r, ddof=1) × √252` |
| Sharpe | `mean(r−rf/252)/std(r−rf/252) × √252` |
| Downside deviation | `√(mean(min(r−rf/252,0)²)) × √252` |
| Sortino | `(mean(r)−rf/252)×252 / downside deviation` |
| Max drawdown | `max_t(1 − E_t/max_{s≤t}E_s)` |
| Calmar | `CAGR / max drawdown` |
| Historical VaR(α) | `max(−q_{1−α}(r), 0)` |
| Historical CVaR(α) | `max(−mean(r | r ≤ q_{1−α}(r)), 0)` |
| Parametric VaR | `−(μ_d + z_{1−α}σ_d)` when positive |
| Beta | `Cov(r_i,r_b)/Var(r_b)` |
| Alpha (ann.) | `252 × (mean(r_i)−rf/252 − β(mean(r_b)−rf/252))` |
| Tracking error | `std(r_i−r_b, ddof=1) × √252` |
| Information ratio | `mean(r_i−r_b)×252 / tracking error` |

Parametric CVaR uses the normal tail mean `μ − σ φ(z)/(1−α)`. Ten-day VaR scales
by √10 under an i.i.d. assumption. Scenario shocks are immediate linear repricings.
Historical stress episodes are benchmark peak-to-trough windows selected ex post;
asset behavior through recovery is reported where available. Rolling correlation
is Pearson over a fixed window. VaR/CVaR are positive loss magnitudes.

## 6. Portfolio construction

```
μ = 252 × mean(r)
Σ = 252 × cov(r), optionally Ledoit-Wolf shrunk
min wᵀΣw    s.t. 1ᵀw = 1, 0 ≤ w_i ≤ cap
max (wᵀμ − rf)/√(wᵀΣw)
```

Solved with SciPy SLSQP. Allocations: minimum variance, maximum Sharpe, equal
weight, inverse volatility, risk parity (equal variance contributions), and
maximum diversification (maximize weighted volatility / portfolio volatility).
Risk contributions:

```
component variance_i = w_i(Σw)_i
variance share_i = component variance_i / wᵀΣw
volatility contribution_i = component variance_i / √(wᵀΣw)
```

Out-of-sample evaluation fits weights on a training window and applies them to a
later return window without re-optimization. Return sensitivity rescales expected
returns and re-solves. Correlation clustering uses hierarchical clustering on
correlation distance. Sample means are extremely noisy; constraints are not
recommendations.

## 7. Factor research

Construction from the synthetic universe:

- **MKT**: benchmark excess return.
- **SMB**: small-cap minus large-cap equal-weight portfolios (static metadata).
- **HML**: value minus growth (static metadata).
- **RMW**: robust minus weak profitability (static metadata).
- **CMA**: conservative minus aggressive investment (static metadata).
- **MOM**: top-minus-bottom trailing return portfolio with a one-bar lag.

```
r_i,t − rf/252 = α + Σ_k β_k F_k,t + ε_t
```

OLS with Newey-West HAC covariance (automatic lag); coefficients, SEs, t-stats,
two-sided p-values, 95% CIs, R², adjusted R², F-test, AIC/BIC, Jarque-Bera,
Breusch-Pagan, Durbin-Watson, VIF, and condition number. Chronological model
comparison estimates CAPM, three-factor, five-factor, and momentum specifications
on a training block and scores a later test block. Rolling exposures refit over a
fixed window.

These are **not** published Fama-French factors. Static classifications create
look-ahead and survivorship-style concerns, and significance is not economic
significance.

## 8. Monte Carlo and options

```
GBM: S_t = S_0 exp[(μ − σ²/2)t + σ√t Z], Z ~ N(0,1)
```

Daily steps, seeded `default_rng`, bounded horizon/simulations. Defaults estimate
μ and σ from log returns; overrides are explicit. Historical bootstrap resamples
observed daily returns; block bootstrap resamples contiguous blocks. Correlated
GBM uses a covariance-derived factor. Outputs include percentile bands, terminal
distribution, probabilities, VaR/CVaR, drawdown distribution, and convergence
diagnostics. The output describes the model, not the future.

Black-Scholes with continuous dividend yield:

```
d1 = [ln(S/K) + (r − q + σ²/2)T] / (σ√T)
d2 = d1 − σ√T
Call = S e^{−qT} Φ(d1) − K e^{−rT} Φ(d2)
Put  = K e^{−rT} Φ(−d2) − S e^{−qT} Φ(−d1)
```

Greeks are analytic; vega is reported per 1.00 and per 1 percentage point; theta
per year and calendar day; rho per 1.00 and per percentage point. Implied
volatility is solved numerically and repriced. Put-call parity is checked:
`C − P = S e^{−qT} − K e^{−rT}`. European exercise only; constant volatility/rate,
no jumps, frictions, or early exercise.

## 9. Machine learning

Features are constructed causally from lagged returns, volatility, momentum, and
calendar-free transforms. The split is chronological with a purge gap for the
label horizon. Preprocessing and model selection occur inside training folds with
expanding `TimeSeriesSplit`. Candidate models: naive baselines, logistic/linear,
ridge, lasso, random forest, histogram gradient boosting, and optional ensemble.
Selection is by mean CV score only. Test metrics are reported after selection and
never used to choose a model.

Reported: accuracy/precision/recall/F1/ROC AUC for direction; RMSE/MAE/R² for
returns; overfitting gap; permutation importance on the test block; error examples;
class balance; model cards. Financial signal-to-noise is low, a single split is
noisy, and permutation importance is not causal.

## 10. Macro

Series: `CPIAUCSL`, `UNRATE`, `PAYEMS`, `GDPC1`, `INDPRO`, `FEDFUNDS`, `DGS2`,
`DGS10`, `T10Y2Y`, `USREC`. Native frequencies differ; correlations use month-end
period-over-period percentage changes. Yield-curve spread is the published 10Y−2Y
series. Recessions are NBER USREC periods, revised with hindsight. Transformation
`level|change|yoy` is at the native frequency (12 periods for monthly, 4 for
quarterly). No release-time alignment or vintage data exists.

## 11. Reproducibility

Research runs persist the full structured config, dataset descriptors and
fingerprints, metrics, summary, result CSV, full payload, Markdown report, and a
manifest with package versions and artifact SHA-256 hashes. Deterministic methods
reproduce exactly for the same data/version; seeded simulations require the same
seed and library versions. Macro revisions change fingerprints. See
`docs/REPRODUCIBILITY.md`.

## 12. Bias register

| Bias / limitation | Status | Treatment |
| --- | --- | --- |
| Look-ahead | Controlled where testable | One-bar signal lag; factor sorts lagged; timing tests |
| Survivorship | Present | Fixed synthetic universe; disclosed; no delistings |
| Selection / data snooping | Partially controlled | Walk-forward, held-out folds, deflated Sharpe; still approximate |
| Multiple testing | Partially controlled | Deflated Sharpe; no formal SPA test or full correction |
| Transaction costs | Simplified | Flat bps + optional slippage; no spread/impact |
| Execution | Simplified | Close-to-close, optional one-bar delay; no partial fills |
| Parameter uncertainty | Partially quantified | Bootstrap intervals for selected statistics; not full posterior |
| Benchmark mismatch | Disclosed | Uploads use synthetic index when overlapping; fallback recorded |
| Non-stationarity | Present | Regime/decade summaries descriptive, not predictive |
| Macro revisions | Present | Fixed current-vintage snapshot; no real-time claims |
| ML leakage | Controlled where testable | Causal features, purge, time-series CV; single split remains noisy |

## 13. Testing and verification

Independently checkable references include hand-computed compounding and
drawdowns, closed-form Sharpe/Sortino, quantile VaR/CVaR, analytic two-asset
minimum-variance weights, lognormal GBM median, Black-Scholes textbook values and
parity, and exact factor construction. Hypothesis tests cover drawdown bounds,
option parity/monotonicity, and brute-force drawdown equivalence. Timing tests
assert the first signal bar is flat and positions equal `signal.shift(1)`. API
tests cover validation, provenance, uploads, persistence, manifests, bundles, and
security controls. Coverage is measured; unresolved gaps are listed in the final
report.

## 14. References

- Sharpe (1966), *Mutual Fund Performance*.
- Sortino & Price (1994), *Performance Measurement in a Downside Risk Framework*.
- Jorion (2006), *Value at Risk*.
- Bollerslev (1986), *Generalized Autoregressive Conditional Heteroskedasticity*.
- Glosten, Jagannathan & Runkle (1993), GJR-GARCH.
- Nelson (1991), EGARCH.
- Markowitz (1952), *Portfolio Selection*.
- Ledoit & Wolf (2004), covariance shrinkage.
- Fama & French (1993, 2015), factor models.
- Newey & West (1987), HAC covariance.
- Bailey & López de Prado (2014), deflated Sharpe ratio.
- Black & Scholes (1973), option pricing.

## 15. Educational-use disclosure

QuantLab is a research and education tool. It is not an investment adviser,
broker-dealer, or fiduciary and provides no personalized advice. Bundled market
data is synthetic; macro is a public current-vintage snapshot. Historical results
do not guarantee future outcomes. Do not use this software for live trading
without independent validation and professional advice.

## 16. Long-run real-data study

Route `/long-run`; engine `backend/app/core/longrun.py`; study script
`research/long_run_volatility.py`.

- **Data**: monthly U.S. equity total-return index and CPI from Robert Shiller's
  public "Irrational Exuberance" dataset, 1871-01 → 2024-09, built locally as
  `backend/data/real/sp500_monthly.csv` with a SHA-256 in `provenance.json`. The
  snapshot is not redistributed; run `backend/scripts/fetch_shiller_data.py`.
  Dividends are reinvested and the index is deflated by the CPI, so returns are
  real total returns. The snapshot is revision-prone; the provider does not
  guarantee a vintage history.
- **Annualization**: 12 periods per year, not 252. Annualized volatility is the
  sample standard deviation of monthly log returns × √12; geometric return is
  `(P_end/P_start)^(12/n) − 1`. A daily-style √252 factor here would overstate
  volatility by roughly 4.6×.
- **Intervals**: circular moving-block bootstrap (12-month blocks, 5,000 draws,
  seed 20240617) for volatility, decade, and subperiod statistics. Blocks preserve
  short-range dependence; the scheme still assumes a stable dependence structure.
- **Variance ratios**: Lo–MacKinlay with 12- and 60-month horizons, plus a
  post-1946 robustness split. Ratios above one indicate positive serial
  dependence; overlapping observations make the test less powerful than the
  nominal level suggests.
- **Breaks**: permutation sup-F (variance) and sup-Wald (mean) tests for a single
  unknown break, plus Hansen's AR(1) instability statistic. Permutation nulls
  preserve the marginal distribution but assume exchangeability, which volatility
  clustering violates; p-values are therefore approximate and the tests condition
  on one break.
- **Descriptive only**: the study is not a forecast, not a trading signal, and not
  a claim that historical volatility will recur. Selecting a "best decade" from
  overlapping confidence intervals would be data snooping.

## 17. Systemic risk laboratory

Routes `/systemic-risk` and `/api/v1/network/*`; engine
`backend/app/core/network.py`; study `research/crisis_risk.py` (Study B).

- **Data**: entirely hypothetical. Institutions, exposures, capital, and
  asset-class weights are parameters. No interbank exposure data is used,
  inferred, or implied. Presets are constructed so their behaviour can be
  checked by hand; they are not calibrated to any institution.
- **Clearing (Eisenberg–Noe)**: with external assets `a`, nominal liabilities
  `p̄ = L·1 + d` (interbank plus outside), and relative liabilities
  `Π_ij = L_ij / p̄_i`, the payment vector is the greatest fixed point of
  `p = min(p̄, a + Πᵀp)`. Iterating from `p̄` decreases monotonically and
  converges; the residual iteration count is reported. Payments are pro-rata,
  and the outside sector receives `d_i / p̄_i` of what node `i` pays.
- **Threshold contagion**: a separate, deliberately simpler model. A node
  defaults when credit losses on claims against already-defaulted counterparties
  exceed its pre-shock buffer `a_i − d_i`, with a constant loss-given-default.
  It ignores incoming payments, so it is more pessimistic than clearing by
  construction. The two are reported side by side and never blended.
- **Shocks**: asset-class moves in `[-100%, 0%]` are applied through each node's
  declared weights: `ΔA_i = A_i · Σ_k w_ik · shock_k`. Weights are normalised to
  sum to one on input.
- **Graph metrics**: in/out degree, weighted degree, net exposure, eigenvector
  centrality by power iteration on the exposure-weighted undirected graph, and
  Brandes betweenness on the unweighted graph. Concentration uses the
  Herfindahl–Hirschman index of outgoing exposures and the top-5 share.
- **Analytic checks** (asserted in `backend/tests/test_network_lab.py`): a bank
  with sufficient assets pays in full; a bank with 40 of assets and 150 of
  liabilities pays 40 with a 110 shortfall and splits it pro-rata; two banks that
  owe each other 100 with no assets both pay in full; a one-way chain accumulates
  payments downstream (15 → 30 → 45 in the test fixture); threshold cascade order
  follows the credit-claim direction.
- **Why it cannot predict crises**: no real exposures, no fire sales, no funding
  runs, no collateral or maturity structure, no policy response, no behavioural
  response, and a static balance sheet. A default in the model is a mechanical
  consequence of the stated parameters.

## 18. Research diagnostics

Route `/diagnostics`; engine `backend/app/core/diagnostics.py`.

Fifteen deterministic checks: sample size, missing values, degenerate returns,
outliers beyond 4σ, Jarque–Bera normality, Ljung–Box on returns and on squared
returns, ADF on returns and on price levels, declared signal lag, declared costs,
declared number of trials, train/test separation, provenance, and an
autocorrelation-adjusted effective sample size
(`n_eff = n / (1 + 2 Σ_{k=1}^{10} ρ̂_k)`).

Each finding records the statistic that triggered it, an interpretation, what the
diagnostic cannot establish, and a suggested action. Severity follows explicit
rules (for example, signal lag below one bar is always critical; zero costs is
high; more than 100 trials is high, otherwise medium).

The scorecard counts checks passed and states in the payload that it is not a
measure of scientific credibility. Six risks are listed as undetectable from a
single price file: survivorship, publication/researcher degrees of freedom,
fundamental-data look-ahead, market impact and capacity, regime change, and
implementation risk.

## 19. Visual strategy builder

Route `/strategy-builder`; engine `backend/app/core/workflow.py`.

- **Node types**: source, date filter, returns (simple/log), simple moving
average, momentum, rolling volatility, rolling z-score, signal
(`cross_above`, `positive`, `below_threshold`), and backtest. Each declares typed
inputs/outputs from `{price_series, indicator_series, signal_series, metrics}`.
- **Validation**: unique node ids, known types, bounded parameters, every input
connected exactly once, type equality across each edge, at least one source and
one backtest node, and acyclicity via Kahn's algorithm. Arcs are recorded before
type checks so a feedback loop is reported as a cycle, not merely as a type
error.
- **Execution**: topological order; indicators use trailing windows only; the
backtest node shifts the signal one bar with no option to disable it; turnover
costs are charged on `|Δposition|`; the benchmark is buy-and-hold of the same
series. No user code, no `eval`, no subprocess, no network access.
- **Determinism**: the workflow hash is SHA-256 over a canonical form with nodes
sorted by id and edges sorted by endpoints, so formatting does not change it.
The MA-crossover workflow is asserted equal to the independent
`backtest.run_backtest` path to 1e-9 on annualized return, volatility, Sharpe,
total return, and terminal equity.

## 20. Caching and measured performance

Script `scripts/benchmark.py`; results `docs/PERFORMANCE.md`.

The long-run analysis is deterministic for a fixed snapshot, so `longrun.analyze`
caches the computed payload under `(start, end, window, bootstrap reps, file
mtime, file size)`. Replacing the CSV invalidates the entry. A deep copy is
returned so callers cannot mutate the cached object.

Measured on this host: 1,192 ms median before the cache, 9.52 ms after, with the
first call still ~1,218 ms. Network simulation 7.69 ms, workflow run 47.54 ms,
diagnostics 573.6 ms, volatility 291.2 ms, portfolio 161.1 ms, Monte Carlo peak
15.64 MB. No improvement is claimed without a before/after measurement.
