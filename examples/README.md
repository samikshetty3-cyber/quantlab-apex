# Example notebooks

Two small, runnable notebooks. Neither is required to use QuantLab; both exist so
the claims in the README can be checked interactively.

| Notebook | Requires | What it shows |
| --- | --- | --- |
| `01_api_walkthrough.ipynb` | API running on `127.0.0.1:8000`, `requests` | Universe, prices, a backtest, risk metrics, and the long-run endpoint, with the synthetic-data warning visible |
| `02_long_run_volatility.ipynb` | `numpy`, `pandas` only | Recomputes the headline long-run statistics and a bootstrap interval directly from the locally built CSV, independent of `backend/app` |

## Run

```bash
.venv/bin/python -m pip install jupyter requests
.venv/bin/jupyter lab examples/
```

Notebook 1 assumes the API is running:

```bash
cd backend && ../.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Notebook 2 runs offline once you build the optional historical snapshot locally.

## Honesty notes

- `QLX-*` prices are synthetic. Backtest output in notebook 1 demonstrates the
  software, not a market edge.
- The long-run series is a fixed, revision-prone snapshot; results are descriptive
  and not a forecast.
- The notebooks contain no stored outputs; run them rather than trusting a
  checked-in number.
