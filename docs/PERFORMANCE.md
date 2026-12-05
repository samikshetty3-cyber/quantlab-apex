# Measured performance

Generated 2026-12-05T00:04:04.662924+00:00 on `Linux-6.6.147-09723-g76038b445ba2-x86_64-with-glibc2.41` with Python 3.13.5.

These are wall-clock measurements from `scripts/benchmark.py` using the in-process FastAPI test client.
Endpoint timings include validation and numerical work but exclude network transport. Re-run the script to reproduce them;
values will differ on other hardware and under concurrent load.

## Endpoints

| Endpoint case | Median | p95 | First call | Payload |
| --- | --- | --- | --- | --- |
| `health` | 4.9 ms | 5.12 ms | 20.72 ms | 0.2 KiB |
| `list_datasets` | 6.87 ms | 7.46 ms | 19.0 ms | 3.0 KiB |
| `prices` | 65.0 ms | 68.47 ms | 97.37 ms | 276.4 KiB |
| `backtest_run` | 72.17 ms | 73.56 ms | 81.36 ms | 663.4 KiB |
| `volatility_analyze` | 291.17 ms | 294.64 ms | 329.69 ms | 846.9 KiB |
| `montecarlo_advanced` | 41.76 ms | 44.57 ms | 49.67 ms | 303.9 KiB |
| `portfolio_optimize` | 161.08 ms | 161.45 ms | 207.18 ms | 11.2 KiB |
| `long_run` | 9.52 ms | 10.66 ms | 1217.95 ms | 193.0 KiB |
| `network_simulate` | 7.69 ms | 9.05 ms | 30.12 ms | 13.4 KiB |
| `diagnostics_audit` | 573.6 ms | 652.25 ms | 587.9 ms | 7.3 KiB |
| `workflow_run` | 47.54 ms | 51.37 ms | 122.82 ms | 381.2 KiB |

## Numerical kernels

| Operation | Median | p95 |
| --- | --- | --- |
| `summarize_returns_5000` | 18.52 ms | 18.59 ms |
| `clearing_40_nodes` | 0.07 ms | 0.07 ms |
| `black_scholes_single` | 0.68 ms | 0.69 ms |
| `montecarlo_2000_paths` | 48.01 ms | 49.96 ms |

## Peak memory (tracemalloc)

| Operation | Peak |
| --- | --- |
| `network_simulate_mb` | 0.16 MB |
| `workflow_run_mb` | 1.91 MB |
| `montecarlo_2000_mb` | 15.64 MB |
| `long_run_mb` | 0.44 MB |

## Process and bundle

- Cold import of `app.main`: 2155.17 ms
- Frontend static assets: 5.58 MB across 36 JavaScript files

## Interpretation

- The heaviest interactive paths are multi-window analytics and Monte Carlo; both are bounded by request-level validation and simulation caps.
- Startup is dominated by importing numpy, pandas, scipy, and statsmodels, not by QuantLab code.
- Memory peaks are modest for a Chromebook-class machine; Monte Carlo is the largest allocation.
- No optimization claim is made here. A change is only reported as an improvement when a before/after measurement exists.
