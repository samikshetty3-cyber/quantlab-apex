# QuantLab benchmarks

Measured locally on 2026-12-04T11:48:36.909443+00:00 with Python 3.13.5.

Platform: `Linux-6.6.147-09723-g76038b445ba2-x86_64-with-glibc2.41`. Median of 3 timed runs after one warm-up. These are
single-process, single-user measurements; they are not claims about production throughput.

| Case | Median ms | Peak traced MB | JSON payload KB |
| --- | ---: | ---: | ---: |
| load 5,217 closes | 0.65 | 0.49 | 0.0 |
| summarize 5,216 daily returns | 8.58 | 0.62 | 0.7 |
| data quality report | 81.14 | 1.68 | 2.1 |
| single-asset MA backtest | 66.19 | 2.55 | 710.0 |
| walk-forward (4 folds) | 788.11 | 1.98 | 426.3 |
| diagnostics (200 bootstrap paths) | 106.45 | 9.05 | 8.1 |
| volatility suite incl. GARCH family | 284.59 | 5.29 | 898.6 |
| risk suite incl. stress and rolling correlation | 281.87 | 2.47 | 666.5 |
| portfolio optimization (5 assets) | 242.5 | 1.19 | 14.9 |
| five-factor regression | 1206.79 | 4.31 | 580.1 |
| advanced Monte Carlo (1,000 paths) | 65.31 | 24.06 | 321.9 |
| Black-Scholes + Greeks | 0.67 | 0.01 | 1.2 |
| ML direction (no ensemble) | 245.01 | 2.4 | 6.3 |
| macro dashboard (6 series) | 184.83 | 3.66 | 416.3 |

## Interpretation

- Walk-forward and diagnostics dominate CPU because they repeatedly refit parameter grids.
- ML time grows with model count; the benchmark excludes the ensemble to keep the run bounded.
- `tracemalloc` measures Python allocations only; native NumPy buffers are partially represented.
- Reproduce with `.venv/bin/python backend/scripts/benchmark.py`. Results vary by machine and load.
