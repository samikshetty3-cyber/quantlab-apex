# Known limitations

This file is intentionally blunt. QuantLab is a research and education tool, not
an investment system.

## Data

- All bundled equity/index prices are **synthetic**. They cannot support claims
  about real securities, markets, or trading strategies.
- The fixed synthetic universe has no delistings, corporate actions, dividends,
  splits, borrow costs, or point-in-time index membership. Survivorship and
  corporate-action biases are not modeled.
- User uploads are validated for basic format/integrity only. Adjustment status,
  accuracy, and licensing are the user's responsibility.
- The macro snapshot is fixed, revision-prone, and not release-time aware. It is
  not suitable for point-in-time macro research.
- No real-time, intraday, options-chain, futures, FX, or crypto feeds are bundled.

## Backtesting and markets

- Long-only single-asset strategies with close-to-close execution and a one-bar
  signal lag. This is still optimistic versus realistic execution.
- Flat bps costs and optional slippage; no spread, market impact, queue position,
  partial fills, borrow, taxes, or financing.
- Walk-forward selection is rolling, not a full purged k-fold combinatorial
  cross-validation. Deflated Sharpe is an approximation.
- Historical stress windows are selected ex post; they are not ex-ante signals.
- Results depend on the sample. In-sample fit and even out-of-sample folds do not
  guarantee future performance.

## Statistics and models

- Sharpe/Sortino/VaR assume the sample is informative; fat tails and regime
  change are only partially addressed.
- Parametric VaR assumes normal i.i.d. returns.
- GARCH estimates can fail to converge or hit parameter boundaries; Gaussian
  innovations understate tails.
- Portfolio optimizers are highly sensitive to expected-return estimates;
  shrinkage helps covariance, not mean estimation.
- Factor models use static synthetic classifications and are **not** published
  Fama-French factors.
- ML results have low signal-to-noise, one chronological split, and a small
  universe. Model cards and permutation importance are diagnostics, not causal
  explanations.
- Monte Carlo paths describe the model, not the future. GBM has no jumps or
  stochastic volatility; bootstrap assumes the sampled history is representative.
- Black-Scholes assumes constant volatility/rates and European exercise.

## Product and engineering

- No authentication, multi-user isolation, TLS, or production hardening. Do not
  expose the API publicly without an authenticated reverse proxy.
- Rate limiting is in-process, fixed-window, per client IP, and resets on restart.
  It is a resource guard, not a security boundary.
- SQLite and local uploads are single-node. No background jobs, streaming, or
  horizontal scaling.
- No browser engine was available in the development environment. Build,
  typecheck, unit tests, routing, and HTTP integration were verified; pixel-level
  visual and cross-browser behavior were not.
- Docker/Compose configuration is provided but was not built or run in this
  environment.
- Git was unavailable in the development environment; no commits or tags exist.
- No mobile-native app, email, notifications, live collaboration, or cloud sync.
