#!/usr/bin/env python3
"""Reproducible example research study for QuantLab.

Research questions
------------------
1. Within the bundled synthetic universe, how do the four built-in strategies
   compare with buy-and-hold after a 10 bps turnover cost?
2. How does annualized volatility differ across assets and volatility regimes?
3. How persistent is GARCH(1,1) conditional variance for each asset?
4. What range of one-year outcomes does a seeded GBM simulation produce?

This script calls the running QuantLab REST API and writes every result it
obtains to research/outputs/. It does not compute or hardcode any performance
number itself. The bundled dataset is synthetic; conclusions are about software
reproducibility, not real markets.

Usage (API must be running on port 8000):
    .venv/bin/python research/example_study.py
"""

from __future__ import annotations

import csv
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "research" / "outputs"
sys.path.insert(0, str(ROOT / "sdk" / "python"))

from quantlab_sdk import QuantLabClient, QuantLabConnectionError  # noqa: E402

CONFIG: dict[str, Any] = {
    "study_id": "synthetic-strategy-volatility-v1",
    "description": (
        "Descriptive study of built-in strategies, volatility regimes, GARCH persistence, "
        "and seeded Monte Carlo dispersion on QuantLab's synthetic demonstration universe."
    ),
    "api_url": os.environ.get("QUANTLAB_API_URL", "http://127.0.0.1:8000"),
    "start": "2005-01-03",
    "end": "2024-12-31",
    "cost_bps": 10.0,
    "risk_free": 0.02,
    "strategies": ["buy_hold", "ma_crossover", "momentum", "mean_reversion"],
    "ma_fast": 20,
    "ma_slow": 100,
    "momentum_lookback": 126,
    "mean_reversion_window": 20,
    "entry_z": 1.0,
    "exit_z": 0.0,
    "monte_carlo": {
        "horizon_days": 252,
        "simulations": 5000,
        "base_seed": 20240617,
        "seed_rule": "base_seed + index of ticker in the study universe",
    },
    "percentiles": [5, 25, 50, 75, 95],
}


def fmt_pct(value: Any, digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{float(value) * 100:.{digits}f}%"


def fmt_num(value: Any, digits: int = 3) -> str:
    if value is None:
        return "—"
    return f"{float(value):.{digits}f}"


def write_csv(path: Path, fieldnames: Sequence[str], rows: Iterable[dict[str, Any]]) -> None:
    rows = list(rows)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    key: (round(value, 10) if isinstance(value, float) else value)
                    for key, value in row.items()
                }
            )


def md_table(headers: Sequence[str], rows: Iterable[Sequence[Any]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def mean(values: Iterable[float]) -> float | None:
    values = [float(value) for value in values if value is not None]
    return sum(values) / len(values) if values else None


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    client = QuantLabClient(CONFIG["api_url"])

    try:
        health = client.health()
        meta = client.metadata()
        universe = client.datasets()
    except QuantLabConnectionError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    assets = [
        asset
        for asset in universe["assets"]
        if asset["is_synthetic"] and asset["sector"] != "Index"
    ]
    if not assets:
        print("ERROR: no synthetic demonstration assets found.", file=sys.stderr)
        return 2

    tickers = [asset["ticker"] for asset in assets]
    generated_at = datetime.now(timezone.utc).isoformat()
    run_config = {
        **CONFIG,
        "generated_at": generated_at,
        "api_version": health.get("version"),
        "dataset": health.get("dataset"),
        "universe": tickers,
    }
    (OUT_DIR / "config.json").write_text(json.dumps(run_config, indent=2) + "\n", encoding="utf-8")

    strategy_rows: list[dict[str, Any]] = []
    risk_rows: list[dict[str, Any]] = []
    regime_rows: list[dict[str, Any]] = []
    decade_rows: list[dict[str, Any]] = []
    monte_carlo_rows: list[dict[str, Any]] = []
    backtest_payloads: dict[tuple[str, str], dict[str, Any]] = {}

    print(f"QuantLab study · {len(tickers)} assets · {CONFIG['start']} → {CONFIG['end']}")
    print(f"API: {CONFIG['api_url']} · dataset: {health['dataset']['label']}")

    for index, ticker in enumerate(tickers):
        print(f"\n[{index + 1}/{len(tickers)}] {ticker}")

        for strategy in CONFIG["strategies"]:
            params: dict[str, Any] = {
                "ticker": ticker,
                "strategy": strategy,
                "start": CONFIG["start"],
                "end": CONFIG["end"],
                "cost_bps": CONFIG["cost_bps"],
                "risk_free": CONFIG["risk_free"],
                "fast_window": CONFIG["ma_fast"],
                "slow_window": CONFIG["ma_slow"],
                "lookback": CONFIG["momentum_lookback"],
                "ma_window": CONFIG["mean_reversion_window"],
                "entry_z": CONFIG["entry_z"],
                "exit_z": CONFIG["exit_z"],
            }
            result = client.backtest(**params)
            backtest_payloads[(ticker, strategy)] = result
            metrics = result["metrics"]
            strategy_rows.append(
                {
                    "ticker": ticker,
                    "strategy": strategy,
                    "total_return": metrics["total_return"],
                    "annualized_return": metrics["annualized_return"],
                    "annualized_volatility": metrics["annualized_volatility"],
                    "sharpe_ratio": metrics["sharpe_ratio"],
                    "sortino_ratio": metrics["sortino_ratio"],
                    "max_drawdown": metrics["max_drawdown"],
                    "beta": metrics.get("beta"),
                    "alpha_annualized": metrics.get("alpha_annualized"),
                    "information_ratio": metrics.get("information_ratio"),
                    "num_trades": result["num_trades"],
                    "exposure": result["exposure"],
                    "annualized_turnover": result["turnover"]["annualized"],
                    "annualized_cost_drag": result["cost_drag_annualized"],
                    "benchmark_total_return": (metrics.get("benchmark") or {}).get("total_return"),
                }
            )
            print(
                f"  {strategy:<15} CAGR {fmt_pct(metrics['annualized_return']):>9} "
                f"Sharpe {fmt_num(metrics['sharpe_ratio']):>7} "
                f"MaxDD {fmt_pct(metrics['max_drawdown']):>8}"
            )

        risk = client.risk(ticker, start=CONFIG["start"], end=CONFIG["end"], risk_free=CONFIG["risk_free"])
        risk_rows.append(
            {
                "ticker": ticker,
                "annualized_return": risk["summary"]["annualized_return"],
                "annualized_volatility": risk["statistics"]["annualized_volatility"],
                "sharpe_ratio": risk["summary"]["sharpe_ratio"],
                "sortino_ratio": risk["summary"]["sortino_ratio"],
                "max_drawdown": risk["summary"]["max_drawdown"],
                "var_95": risk["summary"]["var_95"],
                "cvar_95": risk["summary"]["cvar_95"],
                "var_99": risk["summary"]["var_99"],
                "cvar_99": risk["summary"]["cvar_99"],
                "beta": risk["statistics"]["beta"],
                "alpha_annualized": risk["statistics"]["alpha_annualized"],
                "correlation_to_benchmark": risk["statistics"]["correlation_to_benchmark"],
            }
        )

        volatility = client.volatility(ticker, start=CONFIG["start"], end=CONFIG["end"], windows=(21, 63))
        garch = volatility["garch"]
        for regime in volatility["regimes"].get("rows", []):
            regime_rows.append(
                {
                    "ticker": ticker,
                    "regime": regime["regime"],
                    "days": regime["days"],
                    "share": regime["share"],
                    "average_annualized_volatility": regime["average_annualized_vol"],
                    "mean_daily_log_return": regime["mean_daily_log_return"],
                    "worst_day": regime["worst_day"],
                    "best_day": regime["best_day"],
                    "garch_persistence": garch.get("persistence"),
                    "garch_last_conditional_vol": garch.get("last_conditional_annualized_volatility"),
                    "garch_forecast_vol": garch.get("forecast_average_annualized_volatility"),
                }
            )
        for decade in volatility["decades"]:
            decade_rows.append(
                {
                    "ticker": ticker,
                    "decade": decade["decade"],
                    "observations": decade["observations"],
                    "annualized_volatility": decade["annualized_volatility"],
                    "annualized_mean_return": decade["annualized_mean_return"],
                    "worst_day": decade["worst_day"],
                    "skewness": decade["skewness"],
                    "excess_kurtosis": decade["excess_kurtosis"],
                }
            )

        seed = CONFIG["monte_carlo"]["base_seed"] + index
        simulation = client.monte_carlo(
            ticker,
            start=CONFIG["start"],
            end=CONFIG["end"],
            horizon_days=CONFIG["monte_carlo"]["horizon_days"],
            simulations=CONFIG["monte_carlo"]["simulations"],
            seed=seed,
        )
        terminal = simulation["terminal"]["percentiles"]
        monte_carlo_rows.append(
            {
                "ticker": ticker,
                "seed": seed,
                "simulations": simulation["simulations"],
                "horizon_days": simulation["horizon_days"],
                "initial_value": simulation["initial_value"],
                "mu_annualized": simulation["parameters"]["mu"],
                "sigma_annualized": simulation["parameters"]["sigma"],
                "median_terminal": simulation["terminal"]["median"],
                "p05_terminal": terminal.get("5"),
                "p25_terminal": terminal.get("25"),
                "p75_terminal": terminal.get("75"),
                "p95_terminal": terminal.get("95"),
                "prob_loss": simulation["probabilities"]["prob_loss"],
                "var_95_terminal_loss": simulation["risk"]["var_95_terminal_loss"],
                "cvar_95_terminal_loss": simulation["risk"]["cvar_95_terminal_loss"],
            }
        )

    write_csv(
        OUT_DIR / "strategy_results.csv",
        [
            "ticker",
            "strategy",
            "total_return",
            "annualized_return",
            "annualized_volatility",
            "sharpe_ratio",
            "sortino_ratio",
            "max_drawdown",
            "beta",
            "alpha_annualized",
            "information_ratio",
            "num_trades",
            "exposure",
            "annualized_turnover",
            "annualized_cost_drag",
            "benchmark_total_return",
        ],
        strategy_rows,
    )
    write_csv(
        OUT_DIR / "risk_metrics.csv",
        [
            "ticker",
            "annualized_return",
            "annualized_volatility",
            "sharpe_ratio",
            "sortino_ratio",
            "max_drawdown",
            "var_95",
            "cvar_95",
            "var_99",
            "cvar_99",
            "beta",
            "alpha_annualized",
            "correlation_to_benchmark",
        ],
        risk_rows,
    )
    write_csv(
        OUT_DIR / "volatility_regimes.csv",
        [
            "ticker",
            "regime",
            "days",
            "share",
            "average_annualized_volatility",
            "mean_daily_log_return",
            "worst_day",
            "best_day",
            "garch_persistence",
            "garch_last_conditional_vol",
            "garch_forecast_vol",
        ],
        regime_rows,
    )
    write_csv(
        OUT_DIR / "decade_volatility.csv",
        [
            "ticker",
            "decade",
            "observations",
            "annualized_volatility",
            "annualized_mean_return",
            "worst_day",
            "skewness",
            "excess_kurtosis",
        ],
        decade_rows,
    )
    write_csv(
        OUT_DIR / "monte_carlo.csv",
        [
            "ticker",
            "seed",
            "simulations",
            "horizon_days",
            "initial_value",
            "mu_annualized",
            "sigma_annualized",
            "median_terminal",
            "p05_terminal",
            "p25_terminal",
            "p75_terminal",
            "p95_terminal",
            "prob_loss",
            "var_95_terminal_loss",
            "cvar_95_terminal_loss",
        ],
        monte_carlo_rows,
    )

    # Aggregate tables for the report. Arithmetic cross-sectional means over the
    # five synthetic assets; not a statistical test and not generalizable.
    strategy_summary = []
    for strategy in CONFIG["strategies"]:
        subset = [row for row in strategy_rows if row["strategy"] == strategy]
        strategy_summary.append(
            [
                strategy,
                fmt_pct(mean(row["annualized_return"] for row in subset)),
                fmt_pct(mean(row["annualized_volatility"] for row in subset)),
                fmt_num(mean(row["sharpe_ratio"] for row in subset)),
                fmt_pct(mean(row["max_drawdown"] for row in subset)),
                fmt_num(mean(row["num_trades"] for row in subset), 1),
            ]
        )

    per_asset_strategy = []
    for ticker in tickers:
        buy_hold = next(row for row in strategy_rows if row["ticker"] == ticker and row["strategy"] == "buy_hold")
        ma = next(row for row in strategy_rows if row["ticker"] == ticker and row["strategy"] == "ma_crossover")
        per_asset_strategy.append(
            [
                ticker,
                fmt_pct(buy_hold["annualized_return"]),
                fmt_pct(buy_hold["max_drawdown"]),
                fmt_pct(ma["annualized_return"]),
                fmt_pct(ma["max_drawdown"]),
                fmt_num(ma["sharpe_ratio"]),
                str(ma["num_trades"]),
            ]
        )

    risk_table = [
        [
            row["ticker"],
            fmt_pct(row["annualized_return"]),
            fmt_pct(row["annualized_volatility"]),
            fmt_num(row["sharpe_ratio"]),
            fmt_pct(row["max_drawdown"]),
            fmt_pct(row["var_95"]),
            fmt_pct(row["cvar_95"]),
            fmt_num(row["beta"]),
        ]
        for row in risk_rows
    ]

    regime_table = []
    for ticker in tickers:
        subset = [row for row in regime_rows if row["ticker"] == ticker]
        high = next((row for row in subset if row["regime"] == "high"), None)
        persistence = next((row["garch_persistence"] for row in subset if row["garch_persistence"] is not None), None)
        regime_table.append(
            [
                ticker,
                fmt_pct(high["share"]) if high else "—",
                fmt_pct(high["average_annualized_volatility"]) if high else "—",
                fmt_num(persistence),
            ]
        )

    mc_table = [
        [
            row["ticker"],
            fmt_num(row["initial_value"], 2),
            fmt_num(row["median_terminal"], 2),
            fmt_num(row["p05_terminal"], 2),
            fmt_num(row["p95_terminal"], 2),
            fmt_pct(row["prob_loss"]),
            str(row["seed"]),
        ]
        for row in monte_carlo_rows
    ]

    highest_prob_loss = max(monte_carlo_rows, key=lambda row: row["prob_loss"])
    best_sharpe = max(strategy_rows, key=lambda row: row["sharpe_ratio"] or float("-inf"))

    report = f"""# Quantitative Study: Strategies, Volatility, and Simulated Dispersion

**Study ID:** `{CONFIG['study_id']}`  
**Generated (UTC):** {generated_at}  
**Generated by:** `research/example_study.py` calling the QuantLab REST API  
**Data:** {health['dataset']['label']} — **synthetic, not real market history**  
**Coverage:** {CONFIG['start']} → {CONFIG['end']} · {len(tickers)} synthetic equities  
**Cost assumption:** {CONFIG['cost_bps']:.0f} bps per unit turnover; risk-free {fmt_pct(CONFIG['risk_free'])}  
**API version:** {health.get('version')} · License: {meta.get('license')}

> This study is a reproducibility demonstration. It evaluates built-in software
> behavior on simulated data. It does not establish that any strategy generates
> real-world alpha, and none of the figures below are investment recommendations.

## 1. Research questions

1. Within this synthetic sample, how do buy-and-hold, moving-average crossover,
   time-series momentum, and mean reversion compare after costs?
2. How do realized volatility and relative volatility regimes differ by asset?
3. How persistent is GARCH(1,1) conditional variance, and what volatility does it
   forecast?
4. What terminal-value dispersion does a seeded one-year GBM simulation imply?

## 2. Data provenance

- Dataset label: **{health['dataset']['label']}**
- Synthetic: **{health['dataset']['is_synthetic']}**
- Deterministic generator seed: 20240617 (`backend/scripts/generate_demo_data.py`)
- Observations per series: {health['dataset']['observations_per_series']}
- Source shown by API: {universe['data_notice']['source']}
- Disclaimer: {universe['data_notice']['disclaimer']}
- Universe: {', '.join(f'`{ticker}`' for ticker in tickers)}

## 3. Method

All calculations were performed by the API; this script only orchestrates calls
and serializes responses.

- Backtests: `POST /api/v1/backtest/run` with one-bar-lagged signals, long-only
  0/1 positions, and `{CONFIG['cost_bps']:.0f}` bps turnover costs.
- Risk: `POST /api/v1/risk/analyze` with historical VaR/CVaR and CAPM beta/alpha.
- Volatility: `POST /api/v1/volatility/analyze` with 21/63-day rolling windows,
  in-sample volatility terciles, decade grouping, and GARCH(1,1).
- Monte Carlo: `POST /api/v1/montecarlo/simulate`, GBM, {CONFIG['monte_carlo']['simulations']:,} paths,
  {CONFIG['monte_carlo']['horizon_days']} trading days, seeds {CONFIG['monte_carlo']['base_seed']} + asset index.
- Annualization: 252 trading days. VaR/CVaR are positive loss magnitudes.

## 4. Strategy results

Cross-sectional arithmetic means across the {len(tickers)} synthetic assets.
These are descriptive only; no confidence intervals or significance tests are
claimed.

{md_table(["Strategy", "Mean CAGR", "Mean vol", "Mean Sharpe", "Mean max DD", "Mean trades"], strategy_summary)}

### Buy-and-hold vs moving-average crossover

{md_table(["Asset", "B&H CAGR", "B&H max DD", "MA CAGR", "MA max DD", "MA Sharpe", "MA trades"], per_asset_strategy)}

In this simulated sample, the highest observed strategy-level Sharpe is
`{best_sharpe['strategy']}` on `{best_sharpe['ticker']}` at
{fmt_num(best_sharpe['sharpe_ratio'])}. That is a single in-sample maximum, not
evidence of a repeatable edge.

## 5. Risk metrics

{md_table(["Asset", "Ann. return", "Ann. vol", "Sharpe", "Max DD", "VaR 95%", "CVaR 95%", "Beta"], risk_table)}

## 6. Volatility regimes & GARCH

High-volatility regime share and realized high-regime volatility, plus GARCH(1,1)
persistence:

{md_table(["Asset", "High-regime share", "High-regime vol", "GARCH persistence"], regime_table)}

Regimes are in-sample terciles of 63-day rolling volatility, not ex-ante
predictions. Gaussian GARCH understates fat tails and is estimated in-sample.

## 7. Seeded Monte Carlo (one year)

{md_table(["Asset", "Initial", "Median terminal", "5th pct", "95th pct", "P(loss)", "Seed"], mc_table)}

The largest simulated probability of loss in this run is
{fmt_pct(highest_prob_loss['prob_loss'])} for `{highest_prob_loss['ticker']}`
(seed {highest_prob_loss['seed']}). GBM assumes constant parameters and normal,
independent log returns; these are simulation artifacts, not forecasts.

## 8. What this study does and does not show

**Shows:** the pipeline runs end-to-end, the seed reproduces the same Monte Carlo
results, every exported number is traceable to an API response, and the strategy
comparison is computed under the stated cost and timing assumptions.

**Does not show:** real-market performance, statistical significance, robustness
to parameter choice, out-of-sample persistence, or causality. The universe is
synthetic, fixed, and survivorship-biased by construction. Results are in-sample.
No multiple-testing correction was applied.

## 9. Reproduce

```bash
# terminal 1
cd backend && ../.venv/bin/uvicorn app.main:app --port 8000

# terminal 2, from the repository root
.venv/bin/python research/example_study.py
```

Identical API inputs produce identical backtest, risk, and volatility outputs.
Monte Carlo outputs are identical for the recorded seeds. The run timestamp and
generated report differ.

## 10. Artifacts

- `research/outputs/config.json` — exact parameters and dataset metadata
- `research/outputs/strategy_results.csv` — per-asset, per-strategy metrics
- `research/outputs/risk_metrics.csv` — risk and tail-risk metrics
- `research/outputs/volatility_regimes.csv` — regime and GARCH summaries
- `research/outputs/decade_volatility.csv` — decade-level volatility
- `research/outputs/monte_carlo.csv` — seeded terminal distributions
- `research/outputs/REPORT.md` — this document

---

*QuantLab is an educational research platform. Nothing here is investment advice.
Bundled data is synthetic. Statistics are in-sample and subject to look-ahead
controls, but also to survivorship, selection, cost-model, and parameter-
uncertainty limitations documented in `docs/METHODOLOGY.md`.*
"""
    (OUT_DIR / "REPORT.md").write_text(report, encoding="utf-8")
    print(f"\nWrote {len(strategy_rows)} strategy rows, {len(risk_rows)} risk rows, "
          f"{len(regime_rows)} regime rows, {len(decade_rows)} decade rows, "
          f"{len(monte_carlo_rows)} Monte Carlo rows.")
    print(f"Artifacts: {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
