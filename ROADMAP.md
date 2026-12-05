# QuantLab roadmap

Status: 2026-12-04. Implemented means working code plus tests; planned means not
exposed as a finished feature. Measured evidence is in `PROGRESS.md`. This file
does not claim adoption, users, or endorsements.

## Delivered — QuantLab 2.0 local release candidate

### Foundation and data

- [x] Monorepo: FastAPI backend, Next.js terminal, Python SDK/CLI, research study,
      docs, unit/property/security/integration tests
- [x] Deterministic synthetic market dataset with seed, metadata, and SHA-256
      fingerprints
- [x] CSV + Parquet uploads, validation, quality reports, provenance, local cache
- [x] Local importer for the U.S. macro snapshot with provider, retrieval date, series
      metadata, and revision warnings
- [x] Apache-2.0 license, security policy, contribution guide, environment
      template, issue/PR templates, CI

### Analytics

- [x] Four long-only strategies, one-bar lag, costs, trade log, yearly returns
- [x] Walk-forward selection with embargo, sensitivity grids, block bootstrap,
      deflated Sharpe
- [x] Multi-asset simulation with rebalancing, cash, costs, slippage, execution
      delay, and weight caps
- [x] EWMA, Parkinson, Garman-Klass, GARCH/GJR/EGARCH, ACF/Ljung-Box, regimes,
      forecast MSE/QLIKE evaluation
- [x] Historical/parametric VaR and CVaR, beta/alpha/tracking error, stress
      episodes, shock scenarios, rolling correlation
- [x] Mean-variance frontier, min variance, max Sharpe, risk parity, max
      diversification, Ledoit-Wolf shrinkage, caps, out-of-sample evaluation,
      correlation clustering
- [x] CAPM, three-factor, five-factor, momentum, HAC inference, diagnostics,
      rolling exposures, chronological model comparison
- [x] GBM, historical/block bootstrap, correlated paths, drawdowns, convergence,
      Black-Scholes, Greeks, implied volatility
- [x] Leakage-safe ML with purge, time-series CV, baselines, regularized/tree
      models, permutation importance, model cards

### Product and research

- [x] Terminal shell, command palette, themes, glossary, chart/table export,
      loading/error/empty states, responsive routes
- [x] Data Explorer, Strategy Lab, Volatility, Risk, Portfolio, Factors, Monte
      Carlo, Derivatives, ML, Macro, Academy, Developer Platform pages
- [x] Research Studio projects, hypotheses, structured method runs, comparison,
      CSV/Markdown/report/manifest/ZIP exports
- [x] Quant Academy lessons with formulas, worked examples, calculator, glossary,
      knowledge checks
- [x] Versioned REST API with OpenAPI, structured errors, pagination where
      relevant, health/meta, request bounds
- [x] Dependency-free typed SDK and CLI, wheel build, isolated install test

### Reliability and release

- [x] Security headers, CORS allowlist, request-size cap, local POST rate limit,
      upload restrictions, safe errors, parameterized SQL
- [x] Backend unit/API/property/security/research tests, frontend unit tests,
      live integration tests, coverage measurement
- [x] Reproducible benchmark script and measured local results
- [x] One-command dev/start scripts, backup/restore, environment template,
      release checklist, known limitations
- [x] Optional Docker/Compose files (not built in the development environment)

## Next — prioritized, not yet complete

### 1. Browser validation

- [ ] Automated visual/accessibility suite with a real browser engine
- [ ] Screenshot baselines for every route at desktop/tablet/mobile widths
- [ ] Keyboard-only and screen-reader audit

**Acceptance:** failures block CI; screenshots and an accessibility report are
archived; no claim is made until the suite actually runs.

### 2. Stronger evaluation

- [ ] Combinatorial purged cross-validation
- [ ] White's Reality Check / SPA test alongside deflated Sharpe
- [ ] Structural-break tests and HAC lag sensitivity
- [ ] Student-t GARCH and forecast combination benchmarks

**Acceptance:** independent reference tests; look-ahead timing tests for every new
path; uncertainty reported, not just point estimates.

### 3. Data breadth

- [ ] Optional public end-of-day provider adapter with caching and provenance
- [ ] Adjusted prices and corporate-action handling from user-supplied actions
- [ ] Point-in-time universe membership and delisting returns
- [ ] Dataset retention and export controls

**Acceptance:** provider fixtures replay deterministically; every series shows
provider, retrieval time, adjustment method, and license; no fabricated fallback.

### 4. Shared deployment

- [ ] TLS-terminating reverse proxy example
- [ ] Authentication, authorization, and per-user isolation
- [ ] Shared rate limiting and request logging with redaction
- [ ] PostgreSQL migration path and background jobs
- [ ] Encrypted backups and retention policy

**Acceptance:** auth and isolation integration tests; threat model reviewed; no
public instance is implied by the local release.

### 5. Release operations

- [ ] Tagged release with signed artifacts and SBOM
- [ ] Docker images built and tested on a Docker-capable host
- [ ] Dependency audit and upgrade policy
- [ ] Community issue triage with beginner-friendly scopes

**Acceptance:** reproducible build, documented checksums, owner approval before
any remote push or registry publication.

## Explicit non-goals

- Live trading, order routing, brokerage connectivity, or custody.
- Personalized investment advice or suitability determinations.
- Real-time feeds or redistribution of licensed/proprietary data.
- Claims of alpha, predictive accuracy, users, stars, or adoption.
- Fabricated data or placeholder modules presented as complete.

## Proposing changes

Open an issue stating the research question, method, data provenance, validation
plan, and biases the feature must disclose. Features without an independent
validation path are not merged.
