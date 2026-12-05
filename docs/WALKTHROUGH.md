# Feature walkthrough

A route-by-route tour for a reviewer who wants to check the product rather than
read about it. Start the API and frontend (`README.md` § Quick start), then open
`http://localhost:3000`.

Every page states its assumptions and limitations near the results. If a number
looks surprising, the methodology page and the relevant test file are the place to
look next.

## Platform

| Route | Try this | What it demonstrates |
| --- | --- | --- |
| `/showcase` | Scroll the tour, then follow a module link | The product story, verified evidence, and explicit "what this is not" disclosure |
| `/long-run` | Switch the rolling window (1/3/5/10 years), read the decade table, open the tests table | A real 150-year dataset with bootstrap intervals, variance ratios, break tests, and stated caveats |
| `/macro` | Change the series and range | Locally built FRED snapshot, yield-curve inversion, recession bands, revision warnings |
| `/research` | Create a project with a falsifiable hypothesis, run a method, download the ZIP | Structured research records, reproducibility manifests, SHA-256 bundles |
| `/academy` | Work through a lesson and the return calculator | The formulas the engine uses, explained without marketing language |
| `/developers` | Open `/docs`, copy an example, run the CLI | OpenAPI contract, error types, SDK and CLI parity |
| `/methodology` | Compare a formula with the one in `docs/METHODOLOGY.md` | Conventions, annualization, bias register, references |

## Research modules

| Route | Try this | What it demonstrates |
| --- | --- | --- |
| `/market` | Change the asset and dates; upload a CSV | Price history, summary statistics, benchmark comparison, provenance labels |
| `/data` | Inspect coverage, gaps, and the quality report | Fingerprints, versions, adjustment metadata, export |
| `/backtest` | Run MA crossover and momentum; raise costs | Lagged signals, cost drag, equity and drawdown curves |
| `/strategy-lab` | Run walk-forward with a purge gap | Selection on training folds only, embargo, deflated Sharpe, sensitivity |
| `/volatility` | Compare EWMA, Parkinson, GARCH | Estimator differences, ACF/Ljung-Box, forecast scoring |
| `/risk` | Change confidence and horizon | Historical vs parametric VaR/CVaR, stress episodes, rolling correlation |
| `/monte-carlo` | Run GBM and block bootstrap variants | Seeded paths, percentile bands, drawdown distributions |
| `/derivatives` | Price a call, then solve implied volatility | Black–Scholes, Greeks, parity check, numerical solver |
| `/portfolio` | Compare equal-weight, risk parity, max diversification | Shrinkage, caps, turnover, out-of-sample evaluation |
| `/factors` | Run the five-factor model and rolling exposures | HAC errors, factor construction limits, model comparison |
| `/ml` | Run a walk-forward experiment with a purge gap | Causal features, time-series CV, permutation importance, model card |

## Things to verify while clicking

1. **Synthetic labeling.** Every `QLX-*` response says it is synthetic; `/long-run`
   says it is real and cites the source.
2. **Annualization.** Daily pages show √252; `/long-run` shows √12.
3. **Signals.** A backtest's first tradable position reflects the prior bar, not
   the current one.
4. **Intervals.** Long-run point estimates carry bootstrap intervals; overlapping
   intervals are called out as imprecise.
5. **Failures.** Upload a malformed CSV or request too few observations; the error
   names the problem and the requirement.

## What a reviewer should not conclude

- That synthetic demo backtests imply real performance.
- That the long-run study forecasts future volatility.
- That the app is multi-user, authenticated, or production-hardened by default.
- That Docker or cross-browser behavior was verified in this environment.
