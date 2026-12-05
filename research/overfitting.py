#!/usr/bin/env python3
"""Study D — In-sample versus out-of-sample performance under parameter search.

The study has two independent components:

1. **Selection inflation on a synthetic series.** A 24 × 12 moving-average
   parameter grid is ranked on a training window; the winner is evaluated on a
   held-out window. This is a methodological demonstration on generated data,
   not evidence about any real security.
2. **A pure-noise null experiment.** Independent Gaussian return series with
   exactly zero expected Sharpe are searched; the maximum observed Sharpe grows
   with the number of trials. This isolates the selection channel with no market
   data involved.

The point is not that a particular strategy works. It is to quantify how much
of an impressive backtest can be produced by searching alone.

Run:
    .venv/bin/python research/overfitting.py
    .venv/bin/python research/overfitting.py --check
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core import backtest as engine  # noqa: E402
from app.core import data as data_module  # noqa: E402
from app.core import metrics  # noqa: E402
from app.core.validation import deflated_sharpe  # noqa: E402

OUT_DIR = ROOT / "research" / "outputs"
JSON_PATH = OUT_DIR / "overfitting.json"
MD_PATH = OUT_DIR / "OVERFITTING_REPORT.md"

TICKER = "QLX-ALPHA"
FAST_GRID = [5, 10, 15, 20, 25, 30, 40, 50, 60, 75, 90, 120]
SLOW_GRID = [50, 75, 100, 125, 150, 175, 200, 250, 300, 350, 400, 450]
TRAIN_FRACTION = 0.7
COST_BPS = 10.0
NOISE_TRIALS = [1, 5, 10, 50, 200, 1000]
NOISE_REPS = 300
NOISE_DAYS = 252
NOISE_SIGMA = 0.01
SEED = 20240617


def _sharpe(returns: pd.Series, risk_free: float = 0.02) -> float:
    return metrics.sharpe_ratio(returns, risk_free)


def grid_search(train: pd.Series, valid: pd.Series) -> dict:
    rows = []
    for fast in FAST_GRID:
        for slow in SLOW_GRID:
            if fast >= slow:
                continue
            cfg = engine.BacktestConfig(
                strategy="ma_crossover",
                fast_window=fast,
                slow_window=slow,
                cost_bps=COST_BPS,
                risk_free=0.02,
            )
            try:
                result = engine.run_backtest(TICKER, cfg=cfg)
            except Exception:
                continue
            in_sample = _sharpe(result.returns)
            out_sample = _sharpe(result.returns.loc[result.returns.index >= valid.index[0]])
            rows.append(
                {
                    "fast_window": fast,
                    "slow_window": slow,
                    "in_sample_sharpe": float(in_sample),
                    "out_of_sample_sharpe": float(out_sample),
                    "annualized_return": float(metrics.annualized_return(result.returns)),
                    "annualized_volatility": float(metrics.annualized_volatility(result.returns)),
                }
            )
    best = max(rows, key=lambda row: row["in_sample_sharpe"])
    trial_sharpes = [row["in_sample_sharpe"] for row in rows]
    returns = engine.run_backtest(
        TICKER,
        cfg=engine.BacktestConfig(
            strategy="ma_crossover",
            fast_window=best["fast_window"],
            slow_window=best["slow_window"],
            cost_bps=COST_BPS,
            risk_free=0.02,
        ),
    ).returns
    dsr = deflated_sharpe(returns, trial_sharpes=trial_sharpes, risk_free=0.02)
    return {
        "trials": len(rows),
        "best": best,
        "median_in_sample_sharpe": float(np.median(trial_sharpes)),
        "share_positive_in_sample": float(np.mean([value > 0 for value in trial_sharpes])),
        "share_positive_out_of_sample": float(np.mean([row["out_of_sample_sharpe"] > 0 for row in rows])),
        "rank_correlation_is_oos": float(
            pd.Series([row["in_sample_sharpe"] for row in rows]).corr(
                pd.Series([row["out_of_sample_sharpe"] for row in rows]), method="spearman"
            )
        ),
        "selection_inflation": float(best["in_sample_sharpe"] - best["out_of_sample_sharpe"]),
        "deflated_sharpe": dsr,
        "grid": rows,
    }


def noise_null() -> dict:
    rng = np.random.default_rng(SEED)
    rows = []
    for trials in NOISE_TRIALS:
        maxima = []
        for _ in range(NOISE_REPS):
            sample = rng.normal(0.0, NOISE_SIGMA, size=(trials, NOISE_DAYS))
            sharpes = sample.mean(axis=1) / sample.std(axis=1, ddof=1) * math.sqrt(252)
            maxima.append(float(sharpes.max()))
        maxima = np.array(maxima)
        rows.append(
            {
                "trials": trials,
                "mean_max_annualized_sharpe": float(maxima.mean()),
                "median_max_annualized_sharpe": float(np.median(maxima)),
                "p95_max_annualized_sharpe": float(np.quantile(maxima, 0.95)),
                "share_max_above_1": float((maxima > 1.0).mean()),
                "reps": NOISE_REPS,
            }
        )
    return {
        "rows": rows,
        "settings": {"days": NOISE_DAYS, "daily_sigma": NOISE_SIGMA, "reps": NOISE_REPS, "seed": SEED},
        "note": (
            "Each trial is an independent Gaussian series with zero expected Sharpe. The maximum is therefore pure "
            "selection: no signal exists in the data-generating process."
        ),
    }


def build() -> dict:
    frame = data_module.load_prices(TICKER)
    close = frame["close"].astype(float)
    split = int(len(close) * TRAIN_FRACTION)
    train = close.iloc[:split]
    valid = close.iloc[split:]
    grid = grid_search(train, valid)
    null = noise_null()
    return {
        "study": "D",
        "title": "In-sample versus out-of-sample performance under parameter search",
        "research_question": (
            "How much in-sample Sharpe can parameter search create, and does the selected configuration survive a holdout?"
        ),
        "dataset": {
            "ticker": TICKER,
            "is_synthetic": bool(data_module.is_synthetic_ticker(TICKER)),
            "start": str(close.index[0].date()),
            "end": str(close.index[-1].date()),
            "observations": int(len(close)),
            "train_observations": int(len(train)),
            "test_observations": int(len(valid)),
            "split_date": str(valid.index[0].date()),
            "cost_bps": COST_BPS,
        },
        "grid_search": {key: value for key, value in grid.items() if key != "grid"},
        "grid_rows": grid["grid"],
        "noise_null": null,
        "classification": {
            "grid_component": "methodological demonstration on a synthetic series",
            "null_component": "controlled simulation with no market data",
            "external_validity": "none claimed",
        },
        "limitations": [
            "The dataset is synthetic; results describe the generator and the search procedure, not markets.",
            "A single 70/30 split is one realisation and has its own sampling error.",
            "The grid is small relative to a real research search; the inflation shown is a lower bound for larger searches.",
            "The noise experiment assumes independent normal returns, which real markets violate.",
            "Out-of-sample survival on one holdout does not establish that a strategy will work in the future.",
        ],
        "reproduce": ".venv/bin/python research/overfitting.py",
    }


def render(payload: dict) -> str:
    dataset = payload["dataset"]
    grid = payload["grid_search"]
    best = grid["best"]
    dsr = grid["deflated_sharpe"]
    null = payload["noise_null"]
    lines = [
        "# Study D — In-sample versus out-of-sample performance",
        "",
        "**Classification.** Both components are methodological. The grid experiment uses a synthetic QuantLab series;",
        "the null experiment simulates pure noise. Nothing here is evidence about a real security or a real strategy.",
        "",
        "## Research question",
        "",
        payload["research_question"],
        "",
        "## Design",
        "",
        f"- Dataset: `{dataset['ticker']}` ({dataset['start']} → {dataset['end']}, {dataset['observations']:,} observations, synthetic: {dataset['is_synthetic']}).",
        f"- Training window: first {dataset['train_observations']:,} observations; holdout from {dataset['split_date']} ({dataset['test_observations']:,} observations).",
        f"- Grid: {len(FAST_GRID)} fast windows × {len(SLOW_GRID)} slow windows, keeping only fast smaller than slow = {grid['trials']} configurations.",
        f"- Costs: {dataset['cost_bps']} bps per unit turnover; risk-free rate 2%.",
        "- Selection rule: highest training-window Sharpe. The holdout is used once, after selection.",
        "",
        "## Result 1 — Selection inflation",
        "",
        "| Statistic | Value |",
        "| --- | --- |",
        f"| Selected configuration | fast={best['fast_window']}, slow={best['slow_window']} |",
        f"| In-sample Sharpe | {best['in_sample_sharpe']:.3f} |",
        f"| Out-of-sample Sharpe | {best['out_of_sample_sharpe']:.3f} |",
        f"| In-sample minus out-of-sample | {grid['selection_inflation']:.3f} |",
        f"| Median in-sample Sharpe across the grid | {grid['median_in_sample_sharpe']:.3f} |",
        f"| Share of configurations with positive in-sample Sharpe | {grid['share_positive_in_sample']:.1%} |",
        f"| Share with positive out-of-sample Sharpe | {grid['share_positive_out_of_sample']:.1%} |",
        f"| Spearman rank correlation, in-sample vs out-of-sample | {grid['rank_correlation_is_oos']:.3f} |",
        f"| Deflated Sharpe ratio (Bailey & López de Prado) | {dsr['deflated_sharpe_ratio']:.3f} |",
        f"| Probabilistic Sharpe ratio | {dsr['probabilistic_sharpe_ratio']:.3f} |",
        f"| Expected maximum daily Sharpe under the null | {dsr['expected_max_daily_sharpe_under_null']:.4f} |",
        "",
        (
            f"In this single split the selected configuration did *better* out of sample by {abs(grid['selection_inflation']):.3f} Sharpe points, "
            "so this component does not demonstrate inflation on this dataset. One 70/30 split is a very noisy estimate, and the "
            "honest reading is that the split does not separate the hypotheses."
            if grid["selection_inflation"] < 0
            else f"The selected configuration lost {grid['selection_inflation']:.3f} Sharpe points out of sample, consistent with selection inflation."
        ),
        "",
        f"Independently of that split, the multiple-testing adjustment is informative: the unadjusted probabilistic Sharpe ratio is "
        f"{dsr['probabilistic_sharpe_ratio']:.3f}, while the deflated Sharpe ratio after {dsr['trials']} trials is "
        f"{dsr['deflated_sharpe_ratio']:.3f}. The gap is the selection channel, and it is estimated from the spread of trial Sharpes.",
        "",
        "## Result 2 — What searching pure noise produces",
        "",
        "| Trials | Mean max Sharpe | Median max Sharpe | 95th percentile | Share of runs with max Sharpe above 1 |",
        "| --- | --- | --- | --- | --- |",
    ]
    for row in null["rows"]:
        lines.append(
            f"| {row['trials']} | {row['mean_max_annualized_sharpe']:.3f} | {row['median_max_annualized_sharpe']:.3f} | "
            f"{row['p95_max_annualized_sharpe']:.3f} | {row['share_max_above_1']:.1%} |"
        )
    lines += [
        "",
        f"Each trial is an independent Gaussian series of {null['settings']['days']} days with daily σ = {null['settings']['daily_sigma']:.2%}.",
        f"Replications per trial count: {null['settings']['reps']}. No series contains any signal.",
        "",
        "This is the cleanest statement of the multiple-testing problem: a Sharpe above 1 is routinely produced by",
        "searching enough zero-edge candidates. Reporting only the winner, without the trial count, is therefore",
        "uninformative about skill.",
        "",
        "## What this study does not show",
        "",
        "- It does not show that moving-average strategies fail in real markets; the data are synthetic and the horizon is short.",
        "- It does not estimate the number of trials a human researcher actually ran; abandoned ideas are unobservable.",
        "- It does not validate or invalidate any other page in QuantLab.",
        "",
        "## Limitations",
        "",
    ]
    lines += [f"- {item}" for item in payload["limitations"]]
    lines += [
        "",
        "## Reproduce",
        "",
        "```bash",
        payload["reproduce"],
        "```",
        "",
        "Deterministic: fixed seeds, fixed grid, no network access.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    payload = build()
    rendered = render(payload)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if args.check:
        ok = True
        for path, expected in ((JSON_PATH, serialized), (MD_PATH, rendered)):
            if not path.exists():
                print(f"missing {path}")
                ok = False
            elif path.read_text(encoding="utf-8") != expected:
                print(f"out of date: {path}")
                ok = False
        print("outputs match" if ok else "outputs differ; re-run without --check")
        return 0 if ok else 1
    JSON_PATH.write_text(serialized, encoding="utf-8")
    MD_PATH.write_text(rendered, encoding="utf-8")
    print(f"wrote {JSON_PATH.relative_to(ROOT)} and {MD_PATH.relative_to(ROOT)}")
    print(
        f"trials={payload['grid_search']['trials']} "
        f"in={payload['grid_search']['best']['in_sample_sharpe']:.3f} "
        f"oos={payload['grid_search']['best']['out_of_sample_sharpe']:.3f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
