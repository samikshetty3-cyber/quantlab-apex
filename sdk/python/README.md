# QuantLab Python SDK

`quantlab-apex` is a dependency-free, typed HTTP client and CLI for the QuantLab
research API. All mathematics runs on the backend; the package transports
requests, validates connection behavior, and raises typed errors.

## Install

From the repository root:

```bash
python3 -m venv .venv
.venv/bin/pip install -e sdk/python
.venv/bin/python -m pytest sdk/python/tests -q
```

Requires Python ≥3.10. No runtime dependencies. Version 0.2.0; candidate distribution name quantlab-apex, not published to PyPI. Import name remains quantlab_sdk.

## Quick start

```python
from quantlab_sdk import QuantLabClient

client = QuantLabClient("http://127.0.0.1:8000")

print(client.health()["dataset"]["label"])

result = client.backtest(
    "QLX-ALPHA",
    strategy="ma_crossover",
    start="2015-01-01",
    fast_window=20,
    slow_window=100,
    cost_bps=10,
)
print(result["metrics"]["sharpe_ratio"], result["turnover"]["annualized"])

mc = client.monte_carlo("QLX-ALPHA", simulations=2000, horizon_days=252, seed=42)
print(mc["terminal"]["median"])
```

## Research workflow

```python
from quantlab_sdk import QuantLabClient

client = QuantLabClient()

project = client.create_project(
    "Volatility persistence",
    "Realized volatility clusters in the synthetic sample.",
    assumptions=["Returns are synthetic and non-stationary."],
    limitations=["No intraday data; results do not generalize."],
)
run = client.run_project(
    project["id"], "volatility", name="Baseline", ticker="QLX-ALPHA"
)
print(run["metrics"])

# Artifacts are generated server-side and streamed to disk.
client.download_run(run["id"], "manifest", "manifest.json")
client.download_run(run["id"], "report", "report.md")
client.download_run(run["id"], "results", "results.csv")
client.download_project_bundle(project["id"], "project.zip")
```

Supported structured methods: `backtest`, `volatility`, `risk`, `portfolio`. No
user code is sent or executed.

## Errors

```python
from quantlab_sdk import (
    QuantLabAPIError,
    QuantLabConnectionError,
    QuantLabValidationError,
)

try:
    client.backtest("QLX-ALPHA", fast_window=200, slow_window=100)
except QuantLabValidationError as exc:
    print(exc.status, exc.payload)       # 422 and structured detail
except QuantLabAPIError as exc:
    print(exc.status, exc.payload)       # other 4xx/5xx
except QuantLabConnectionError:
    print("Start the FastAPI backend on port 8000")
```

`QuantLabValidationError` is a subclass of `QuantLabAPIError`. Non-JSON error
bodies are preserved as text. Downloads reject path traversal in server-provided
filenames.

## Methods

| Group | Methods |
| --- | --- |
| System | `health`, `metadata`, `macro_status` |
| Data | `datasets`, `dataset`, `quality`, `prices`, `compare`, `upload_dataset` |
| Macro | `macro_dashboard`, `macro_series` |
| Backtest | `backtest`, `strategies`, `walk_forward`, `diagnostics`, `multi_asset` |
| Analytics | `volatility`, `risk`, `portfolio`, `factors` |
| Simulation | `monte_carlo`, `advanced_monte_carlo`, `option` |
| ML | `ml` |
| Research | `create_project`, `list_projects`, `get_project`, `research_methods`, `run_project`, `research_run`, `compare_runs`, `download_run`, `download_project_bundle` |
| Legacy | `create_experiment`, `list_experiments`, `get_experiment` |
| Files | `download` |

All analytical methods accept keyword parameters and return parsed JSON
dictionaries. The server enforces bounds; the SDK does not duplicate schemas.

## CLI

```bash
quantlab health
quantlab datasets
quantlab quality QLX-ALPHA
quantlab prices QLX-ALPHA --start 2020-01-01
quantlab backtest QLX-ALPHA --strategy ma_crossover --cost-bps 10
quantlab walk-forward QLX-ALPHA --train-days 756 --test-days 252
quantlab risk QLX-ALPHA --benchmark QLX-BENCH
quantlab volatility QLX-ALPHA --windows 21,63
quantlab portfolio QLX-ALPHA QLX-BRAVO QLX-CHARLIE
quantlab factors QLX-ALPHA
quantlab monte-carlo QLX-ALPHA --simulations 2000 --seed 42
quantlab option --spot 100 --strike 100 --volatility 0.2
quantlab ml QLX-ALPHA --task direction
quantlab macro --series CPIAUCSL,UNRATE
quantlab research list
quantlab research run PROJECT_ID --method risk --params '{"ticker":"QLX-ALPHA"}'
quantlab research export RUN_ID --kind report --out report.md
```

Set `QUANTLAB_API_URL` instead of passing `--url` repeatedly. Use `--json` for
compact output where supported. Exit status is non-zero on connection, API, or
validation failure.

## Notes

- Local API has no authentication; use it on loopback or behind a gateway.
- Bundled prices are synthetic; inspect `data_notice` before drawing conclusions.
- Macro is a fixed current-vintage snapshot, not a live feed.
- The SDK performs no client-side quantitative calculations.
