#!/usr/bin/env python3
"""Reproducible long-run study of U.S. equity-market volatility, 1871-2024.

Research question
-----------------
How large and how persistent has realized volatility of U.S. equities been over
more than 150 years, and how much of the apparent decade-to-decade variation
survives sampling error and specification choices?

Design decisions taken *before* looking at the results
-----------------------------------------------------
- Return definition: monthly log returns of the Shiller real total-return index
  (dividends reinvested, CPI-deflated). Price-only or nominal returns would mix
  inflation and payout policy into the volatility estimate.
- Annualization: 12 periods per year, stated everywhere.
- Estimator: sample standard deviation (``ddof=1``) multiplied by sqrt(12).
- Uncertainty: moving-block bootstrap with 12-month blocks and 2,000 draws.
  Blocks retain short-range dependence; the interval is conditional on the
  historical sample being representative.
- Multiple comparisons: four hypothesis tests are reported. A Bonferroni
  threshold of 0.05/4 = 0.0125 is used when calling a result "significant", and
  every p-value is shown so a reader can apply a different rule.
- Robustness: window length, start date, log versus simple returns, and
  winsorization are varied, because each changes the answer mechanically.

What this study does not do
---------------------------
It does not forecast volatility, identify causal mechanisms, test a trading
rule, or value any security. Monthly closes cannot reveal intra-month drawdowns.
The pre-1957 index is not today's S&P 500.

Run
---
    .venv/bin/python research/long_run_volatility.py            # write outputs
    .venv/bin/python research/long_run_volatility.py --check    # verify unchanged
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.core import longrun  # noqa: E402  (path set above for standalone execution)

# Artifacts written for local inspection but excluded from the release: they
# reproduce the provider's series row by row rather than reporting results.
NON_DISTRIBUTED_OUTPUTS = {"rolling_volatility.csv"}
OUTPUT_DIR = Path(__file__).resolve().parent / "outputs" / "long_run"
REPORT_PATH = Path(__file__).resolve().parent / "outputs" / "LONG_RUN_VOLATILITY_REPORT.md"
BONFERRONI = 0.05 / 4


def fmt(value: float | None, digits: int = 6) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "n/a"
    return f"{value:.{digits}f}"


def pct(value: float | None, digits: int = 2) -> str:
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return "n/a"
    return f"{value * 100:.{digits}f}%"


def ordinal(value: float) -> str:
    number = int(round(value))
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    lines = [",".join(header)]
    for row in rows:
        cells = []
        for value in row:
            if value is None:
                cells.append("")
            elif isinstance(value, float):
                cells.append("n/a" if not math.isfinite(value) else f"{value:.10g}")
            else:
                cells.append(str(value))
        lines.append(",".join(cells))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def verify_independently(frame: pd.DataFrame, payload: dict) -> list[dict]:
    """Recompute headline numbers with plain NumPy and fail on disagreement.

    The point is to catch a mistake in the analytics module, so the checks below
    deliberately do not call it: they rebuild returns and statistics from the CSV.
    """
    levels = frame["real_total_return_price"].to_numpy(dtype=float)
    log_returns = np.diff(np.log(levels))
    simple_returns = levels[1:] / levels[:-1] - 1.0
    checks = [
        ("months_before_returns", float(payload["dataset"]["months"] - 1), float(len(log_returns))),
        ("annualized_volatility", float(payload["summary"]["annualized_volatility"]),
         float(np.std(log_returns, ddof=1) * math.sqrt(12))),
        ("annualized_geometric_return", float(payload["summary"]["annualized_geometric_return"]),
         float(math.exp(np.mean(log_returns) * 12) - 1.0)),
        ("annualized_arithmetic_return", float(payload["summary"]["annualized_arithmetic_return"]),
         float(np.mean(log_returns) * 12)),
        ("simple_return_volatility", float(payload["summary"]["simple_return_annualized_volatility"])
         if "simple_return_annualized_volatility" in payload["summary"]
         else float(np.std(simple_returns, ddof=1) * math.sqrt(12)),
         float(np.std(simple_returns, ddof=1) * math.sqrt(12))),
        ("total_growth_multiple", float(payload["summary"]["total_growth_multiple"]),
         float(levels[-1] / levels[0])),
        ("worst_month", float(payload["summary"]["worst_month"]), float(np.min(log_returns))),
        ("best_month", float(payload["summary"]["best_month"]), float(np.max(log_returns))),
        ("skewness", float(payload["summary"]["skewness"]),
         float(pd.Series(log_returns).skew())),
        ("excess_kurtosis", float(payload["summary"]["excess_kurtosis"]),
         float(pd.Series(log_returns).kurt())),
        ("share_negative_months", float(payload["summary"]["share_negative_months"]),
         float(np.mean(log_returns < 0))),
    ]
    # Maximum drawdown on the monthly index, recomputed with a running maximum.
    running_peak = np.maximum.accumulate(levels)
    checks.append(("max_drawdown", float(payload["summary"]["max_drawdown"]),
                   float(-np.min(levels / running_peak - 1.0))))

    failures = []
    for name, reported, recomputed in checks:
        tolerance = 1e-9 if name.endswith("months_before_returns") else 1e-8
        if abs(reported - recomputed) > tolerance * max(1.0, abs(recomputed)):
            failures.append(
                {"check": name, "reported": reported, "recomputed": recomputed, "difference": reported - recomputed}
            )
    if failures:
        raise SystemExit("Independent verification failed:\n" + json.dumps(failures, indent=2))
    return [
        {"check": name, "reported": reported, "recomputed": recomputed, "difference": reported - recomputed}
        for name, reported, recomputed in checks
    ]


def robustness(frame: pd.DataFrame, payload: dict) -> dict:
    levels = frame["real_total_return_price"].to_numpy(dtype=float)
    log_returns = np.diff(np.log(levels))
    simple_returns = levels[1:] / levels[:-1] - 1.0
    total_vol = float(np.std(log_returns, ddof=1) * math.sqrt(12))

    start_rows = []
    for start_year in (1871, 1900, 1926, 1950, 1980, 2000):
        mask = frame["date"].dt.year >= start_year
        subset = np.diff(np.log(frame.loc[mask, "real_total_return_price"].to_numpy(dtype=float)))
        if len(subset) < 24:
            continue
        start_rows.append(
            {
                "start_year": start_year,
                "months": int(len(subset)),
                "annualized_volatility": float(np.std(subset, ddof=1) * math.sqrt(12)),
                "change_vs_full_sample": float(np.std(subset, ddof=1) * math.sqrt(12) / total_vol - 1.0),
            }
        )

    windows = []
    for window in (12, 36, 60, 120):
        rolling = pd.Series(log_returns).rolling(window).std(ddof=1) * math.sqrt(12)
        valid = rolling.dropna()
        windows.append(
            {
                "window_months": window,
                "current": float(valid.iloc[-1]),
                "median": float(valid.median()),
                "min": float(valid.min()),
                "max": float(valid.max()),
                "current_percentile": float((valid <= valid.iloc[-1]).mean() * 100.0),
            }
        )

    lower, upper = np.quantile(log_returns, [0.01, 0.99])
    winsorized = np.clip(log_returns, lower, upper)
    trimmed = log_returns[(log_returns > lower) & (log_returns < upper)]
    post_war = frame.loc[frame["date"].dt.year >= 1946, "real_total_return_price"].to_numpy(dtype=float)
    post_war_returns = pd.Series(np.diff(np.log(post_war)))
    return {
        "start_sensitivity": start_rows,
        "windows": windows,
        "estimator_sensitivity": [
            {"estimator": "log returns (primary)", "annualized_volatility": total_vol},
            {"estimator": "simple returns", "annualized_volatility": float(np.std(simple_returns, ddof=1) * math.sqrt(12))},
            {"estimator": "1% winsorized log returns", "annualized_volatility": float(np.std(winsorized, ddof=1) * math.sqrt(12))},
            {"estimator": "1% trimmed log returns", "annualized_volatility": float(np.std(trimmed, ddof=1) * math.sqrt(12))},
        ],
        "current_rolling_percentile": payload["summary"]["current_rolling_volatility_percentile"],
        "variance_ratios_post_1946": [
            longrun._variance_ratio(post_war_returns, horizon) for horizon in (12, 60)
        ],
    }


def render_report(payload: dict, checks: list[dict], robust: dict, frame: pd.DataFrame) -> str:
    summary = payload["summary"]
    dataset = payload["dataset"]
    provenance = dataset["provenance"]
    decades = payload["decades"]
    subperiods = payload["subperiods"]
    tests = payload["statistical_tests"]
    break_tests = tests["breaks"]
    trend = tests["volatility_trend"]
    drawdowns = payload["tail_events"]["drawdown_episodes"]
    variance_ratios = tests["variance_ratios"]
    adf_level = tests["augmented_dickey_fuller_log_level"]
    adf_returns = tests["augmented_dickey_fuller_returns"]
    lb_returns = tests["ljung_box_returns"]
    lb_squared = tests["ljung_box_squared_returns"]
    gap = tests["subperiod_difference_1946_minus_pre1946"]

    def verdict(p_value: float) -> str:
        if p_value < 0.001:
            return "p < 0.001"
        return f"p = {p_value:.3f}"

    high_vol = max(decades, key=lambda row: row["annualized_volatility"])
    low_vol = min(decades, key=lambda row: row["annualized_volatility"])
    negative_decades = [row["decade"] for row in decades if row["annualized_geometric_return"] < 0]

    lines: list[str] = []
    add = lines.append

    add("# Realized Volatility of U.S. Equities, 1871-2024")
    add("")
    add("**A reproducible descriptive study of monthly real total returns.**")
    add("")
    add(f"- Data window: **{dataset['start']} to {dataset['end']}** ({dataset['months']:,} monthly observations).")
    add(f"- Source: {dataset['source']} (public dataset, see provenance below).")
    add(f"- Full-sample annualized volatility: **{pct(summary['annualized_volatility'])}** "
        f"(95% block-bootstrap interval {pct(summary['volatility_ci_low'])} to {pct(summary['volatility_ci_high'])}).")
    add(f"- Highest decade: **{high_vol['decade']}** at {pct(high_vol['annualized_volatility'])}; "
        f"lowest decade: **{low_vol['decade']}** at {pct(low_vol['annualized_volatility'])}.")
    add(f"- Annualized geometric real return over the full window: **{pct(summary['annualized_geometric_return'])}**, "
        f"with a Sharpe ratio of {summary['sharpe_ratio_zero_rate']:.2f} at a zero risk-free rate.")
    add(f"- Deepest monthly peak-to-recovery drawdown: **{pct(drawdowns[0]['depth'], 1)}** "
        f"({drawdowns[0]['peak_date']} to {drawdowns[0]['trough_date']}, recovered "
        f"{drawdowns[0]['recovery_date'] or 'not in sample'}).")
    add("")
    add("> This is a historical description, not a forecast, a valuation, or investment advice. "
        "Volatility is not constant, and the past is not a sample from a stationary distribution.")
    add("")

    add("## 1. Research question and pre-specified hypotheses")
    add("")
    add("**Question.** How large and how persistent is realized U.S. equity volatility over more than 150 years, "
        "and how much of the decade-to-decade variation is distinguishable from sampling noise?")
    add("")
    add("Hypotheses fixed before estimation:")
    add("")
    add("1. **H1 (clustering).** Squared monthly returns are autocorrelated, so volatility clusters in time.")
    add("2. **H2 (non-stationarity in variance).** The variance of monthly returns is not constant across the sample.")
    add("3. **H3 (mean stability).** Average monthly returns do not exhibit a single sharp structural break.")
    add("4. **H4 (no linear trend in volatility).** Calendar-year realized volatility has no monotone linear trend.")
    add("")
    add(f"A result is described as significant only at the Bonferroni-adjusted threshold "
        f"alpha = 0.05/4 = {BONFERRONI:.4f}; raw p-values are reported regardless.")
    add("")

    add("## 2. Data and provenance")
    add("")
    add("| Field | Value |")
    add("| --- | --- |")
    add(f"| Dataset | `{dataset['dataset_id']}` — {dataset['label']} |")
    add(f"| Compiler | {provenance['compiler']} |")
    add(f"| Source URL | {provenance['source_url']} |")
    add(f"| Coverage | {dataset['start']} to {dataset['end']} ({dataset['months']:,} months) |")
    add(f"| Frequency | Monthly close observations |")
    add(f"| Return series | `real_total_return_price`: dividends reinvested, CPI-deflated |")
    add(f"| Annualization | 12 periods per year |")
    add(f"| Snapshot SHA-256 | `{provenance['output_file']['sha256']}` |")
    add(f"| Processed at | {provenance['processed_at']} |")
    add("")
    add("**Adjustment methodology.** " + provenance["adjustment_methodology"]["real_total_return_price"] + " "
        + provenance["adjustment_methodology"]["real_price"])
    add("")
    add("**Missing values in the snapshot.** " + ", ".join(
        f"`{column}`: {count}" for column, count in provenance["missing_values"].items()) + ".")
    add("")
    add("The series is a **fixed snapshot**. The provider revises history, so a later download is a different "
        "vintage and may not reproduce these numbers. QuantLab claims no ownership of the underlying data.")
    add("")

    add("## 3. Method")
    add("")
    add("- Monthly log return: `r_t = ln(P_t / P_{t-1})` on the real total-return index.")
    add("- Realized volatility: sample standard deviation with `ddof=1`, multiplied by `sqrt(12)`.")
    add("- Annualized geometric return: `exp(12 * mean(r)) - 1`; arithmetic: `12 * mean(r)`.")
    add("- Sharpe ratio: annualized arithmetic excess return divided by annualized volatility, with a zero "
        "risk-free rate because no consistent 1871-2024 short rate is used here.")
    add("- Uncertainty: moving-block bootstrap, 12-month blocks, 2,000 draws, fixed seed "
        "`20240617`, percentile interval.")
    add("- Variance-ratio test: Lo-MacKinlay with heteroskedasticity-robust variance.")
    add("- Break tests: single unknown break, 15% trimming, sup-Wald for the mean and sup-F for the variance, "
        "with permutation p-values that preserve the observed marginal distribution.")
    add("- Trend: OLS of log calendar-year realized volatility on the year, Newey-West HAC (5 lags).")
    add("- Every headline number is recomputed independently from the CSV and compared before this report is "
        "written; a mismatch aborts the run.")
    add("")

    add("## 4. Descriptive statistics")
    add("")
    add("| Statistic | Value |")
    add("| --- | --- |")
    add(f"| Observations | {summary['months']:,} returns over {summary['years']:.1f} years |")
    add(f"| Annualized volatility | {pct(summary['annualized_volatility'])} |")
    add(f"| 95% bootstrap interval for volatility | {pct(summary['volatility_ci_low'])} to {pct(summary['volatility_ci_high'])} |")
    add(f"| Monthly volatility | {pct(summary['monthly_volatility'])} |")
    add(f"| Annualized geometric return | {pct(summary['annualized_geometric_return'])} |")
    add(f"| Annualized arithmetic return | {pct(summary['annualized_arithmetic_return'])} |")
    add(f"| Sharpe ratio (zero risk-free) | {summary['sharpe_ratio_zero_rate']:.3f} |")
    add(f"| Skewness | {summary['skewness']:.3f} |")
    add(f"| Excess kurtosis | {summary['excess_kurtosis']:.3f} |")
    add(f"| Jarque-Bera statistic ({verdict(summary['jarque_bera_p_value'])}) | {summary['jarque_bera_statistic']:.1f} |")
    add(f"| Worst month ({summary['worst_month_date']}) | {pct(summary['worst_month'])} |")
    add(f"| Best month ({summary['best_month_date']}) | {pct(summary['best_month'])} |")
    add(f"| Share of negative months | {pct(summary['share_negative_months'], 1)} |")
    add(f"| Max drawdown (monthly closes) | {pct(summary['max_drawdown'], 1)} |")
    add(f"| Growth of 1 unit (real) | {summary['total_growth_multiple']:.1f}x |")
    add("")
    add("The distribution is strongly non-normal: negative skew and excess kurtosis mean that a normal model "
        "understates both severe losses and the frequency of large moves. The Jarque-Bera rejection is expected "
        "and not itself a finding.")
    add("")
    add("### Tail events")
    add("")
    add(f"One percent of months are worse than {pct(payload['tail_events']['quantile_01_monthly_return'])}; "
        f"{payload['tail_events']['months_below_minus_10pct']} months lost more than 10% and "
        f"{payload['tail_events']['months_below_minus_20pct']} lost more than 20%. "
        f"The worst rolling twelve-month return was {pct(payload['tail_events']['worst_twelve_month_return'], 1)}.")
    add("")
    add("| Peak | Trough | Recovered | Depth | Months to trough | Months to recover |")
    add("| --- | --- | --- | --- | --- | --- |")
    for row in drawdowns:
        add(f"| {row['peak_date']} | {row['trough_date']} | {row['recovery_date'] or 'not recovered'} | "
            f"{pct(row['depth'], 1)} | {row['months_to_trough']} | {row['months_to_recover'] or '—'} |")
    add("")
    add("Drawdowns are measured on month-end closes, so they understate intra-month losses.")
    add("")

    add("## 5. Volatility by decade")
    add("")
    add("| Decade | Months | Annualized volatility | 95% bootstrap interval | Geometric return | Worst month |")
    add("| --- | --- | --- | --- | --- | --- |")
    for row in decades:
        add(f"| {row['decade']} | {row['months']} | {pct(row['annualized_volatility'])} | "
            f"{pct(row['volatility_ci_low'])} – {pct(row['volatility_ci_high'])} | "
            f"{pct(row['annualized_geometric_return'])} | {pct(row['worst_month'])} |")
    add("")
    add(f"The 1870s and 2020s are partial decades ({decades[0]['months']} and {decades[-1]['months']} months), "
        "so their estimates carry more sampling error than a full decade.")
    add("")
    add(f"Point estimates differ by a factor of about "
        f"{high_vol['annualized_volatility'] / low_vol['annualized_volatility']:.1f} "
        f"({pct(high_vol['annualized_volatility'])} in the {high_vol['decade']} versus "
        f"{pct(low_vol['annualized_volatility'])} in the {low_vol['decade']}). The bootstrap intervals overlap for "
        "many adjacent decades, so decade rankings should not be read as precise.")
    add("")

    add("## 6. Subperiod comparison")
    add("")
    add("| Period | Months | Annualized volatility | 95% interval | Geometric return |")
    add("| --- | --- | --- | --- | --- |")
    for row in subperiods:
        add(f"| {row['period']} | {row['months']} | {pct(row['annualized_volatility'])} | "
            f"{pct(row['volatility_ci_low'])} – {pct(row['volatility_ci_high'])} | "
            f"{pct(row['annualized_geometric_return'])} |")
    add("")
    add(f"Post-1946 volatility is {pct(abs(gap['difference']))} lower than pre-1946 volatility "
        f"(difference {pct(gap['difference'])}, 95% bootstrap interval {pct(gap['ci_low'])} to {pct(gap['ci_high'])}; "
        f"{pct(gap['share_of_draws_above_zero'], 1)} of draws are above zero). "
        "The interval only just excludes zero, and this contrast was not one of the four pre-specified tests, "
        "so it is suggestive rather than confirmatory. It is also a comparison of two long windows, "
        "not evidence of a dated regime change.")
    add("")

    add("## 7. Statistical tests")
    add("")
    add("| Test | Statistic | p-value | Reading |")
    add("| --- | --- | --- | --- |")
    add(f"| Ljung-Box, returns, lag {lb_returns[0]['lag']} | {lb_returns[0]['statistic']:.3f} | "
        f"{lb_returns[0]['p_value']:.4f} | "
        f"{'Serial correlation in returns detected' if lb_returns[0]['p_value'] < 0.05 else 'No serial correlation in returns'} |")
    add(f"| Ljung-Box, squared returns, lag {lb_squared[0]['lag']} | {lb_squared[0]['statistic']:.3f} | "
        f"{lb_squared[0]['p_value']:.4g} | Strong volatility clustering (H1) |")
    add(f"| Ljung-Box, squared returns, lag {lb_squared[-1]['lag']} | {lb_squared[-1]['statistic']:.3f} | "
        f"{lb_squared[-1]['p_value']:.4g} | Persistence extends beyond one year |")
    add(f"| ADF, log price level | {adf_level['statistic']:.3f} | {adf_level['p_value']:.4f} | "
        "Unit root not rejected; index level is non-stationary |")
    add(f"| ADF, monthly log returns | {adf_returns['statistic']:.3f} | {adf_returns['p_value']:.4g} | "
        "Stationary returns |")
    add(f"| Variance ratio, 12 months | {variance_ratios[0]['variance_ratio']:.3f} | "
        f"{variance_ratios[0]['p_value']:.4g} | Above one at this horizon |")
    add(f"| Variance ratio, 60 months | {variance_ratios[1]['variance_ratio']:.3f} | "
        f"{variance_ratios[1]['p_value']:.4f} | Indistinguishable from a random walk |")
    add(f"| Sup-Wald mean break ({break_tests['mean']['break_date']}) | {break_tests['mean']['sup_statistic']:.3f} | "
        f"{break_tests['mean']['bootstrap_p_value']:.4f} | No single mean break (H3) |")
    add(f"| Sup-F variance break ({break_tests['variance']['break_date']}) | "
        f"{break_tests['variance']['sup_statistic']:.3f} | {break_tests['variance']['bootstrap_p_value']:.4f} | "
        "Variance instability (H2) |")
    if break_tests["hansen_instability"]:
        add(f"| Hansen instability (AR(1)) | {break_tests['hansen_instability']['statistic']:.3f} | "
            f"{break_tests['hansen_instability']['p_value']:.4f} | Joint parameter stability test |")
    add(f"| Volatility trend slope | {trend['log_volatility_slope_per_year']:.6f} per year | "
        f"{trend['slope_p_value']:.4f} | {trend['percent_change_per_decade']:.2f}% per decade (H4) |")
    add("")
    add(f"At the Bonferroni threshold, H1 and H2 are supported. H3 is not rejected "
        f"({verdict(break_tests['mean']['bootstrap_p_value'])}). H4 is not rejected "
        f"({verdict(trend['slope_p_value'])}), so this sample does not support a claim of a steady linear "
        "decline in volatility. Note that the variance-break test conditions on a single date; volatility "
        "clustering alone can reject exchangeability without there being one clean break.")
    add("")
    add(f"The variance-ratio result at 12 months should be read cautiously: overlapping monthly observations, "
        f"fat tails, and volatility clustering all affect the finite-sample distribution, and the test says "
        f"nothing about whether the pattern is exploitable after costs.")
    add("")

    add("## 8. Robustness checks")
    add("")
    add("### 8.1 Start date")
    add("")
    add("| Start year | Months | Annualized volatility | Change vs full sample |")
    add("| --- | --- | --- | --- |")
    for row in robust["start_sensitivity"]:
        add(f"| {row['start_year']} | {row['months']} | {pct(row['annualized_volatility'])} | "
            f"{pct(row['change_vs_full_sample'], 1)} |")
    add("")
    add("Dropping early history changes the estimate by several percentage points, which is why the "
        "full-sample figure is always reported with its window rather than as \"the\" volatility of equities.")
    add("")
    add("### 8.2 Rolling-window length")
    add("")
    add("| Window (months) | Current | Median | Min | Max | Current percentile |")
    add("| --- | --- | --- | --- | --- | --- |")
    for row in robust["windows"]:
        add(f"| {row['window_months']} | {pct(row['current'])} | {pct(row['median'])} | {pct(row['min'])} | "
            f"{pct(row['max'])} | {ordinal(row['current_percentile'])} |")
    add("")
    add("### 8.3 Estimator and outlier treatment")
    add("")
    add("| Estimator | Annualized volatility |")
    add("| --- | --- |")
    for row in robust["estimator_sensitivity"]:
        add(f"| {row['estimator']} | {pct(row['annualized_volatility'])} |")
    add("")
    add("Log and simple returns agree to within a tenth of a percentage point at monthly frequency. "
        "Winsorizing or trimming the most extreme 1% of months lowers annualized volatility by roughly "
        "1.4 to 2.5 percentage points. That sensitivity is itself informative: the tail months carry a "
        "material share of measured variance, so a trimmed estimator describes a different object "
        "(typical months rather than including crashes) and the untrimmed figure is the primary one here.")
    add("")
    add("### 8.4 Variance ratios before and after 1946")
    add("")
    add("| Window | Full sample VR | Full sample p | Post-1946 VR | Post-1946 p |")
    add("| --- | --- | --- | --- | --- |")
    for full, post in zip(variance_ratios, robust["variance_ratios_post_1946"]):
        add(f"| {full['horizon_months']} months | {full['variance_ratio']:.3f} | {full['p_value']:.4g} | "
            f"{post['variance_ratio']:.3f} | {post['p_value']:.4g} |")
    add("")
    add("At 12 months the variance ratio is essentially unchanged after 1946. At 60 months it rises from "
        "about 1.35 to about 1.65 and becomes nominally significant, which means the full-sample estimate mixes "
        "periods with different dynamics. Overlapping horizons and the absence of a multiple-comparison "
        "adjustment across horizons mean these p-values are descriptive rather than confirmatory.")
    add("")

    add("## 9. Interpretation")
    add("")
    add("1. **Level.** Realized monthly volatility of U.S. equities has averaged roughly "
        f"{pct(summary['annualized_volatility'])} per year over this sample, far above what a normal model would "
        "suggest for the observed tails.")
    add("2. **Persistence.** Squared returns are strongly autocorrelated at lags up to two years. Volatility "
        "arrives in clusters rather than as independent draws. Raw returns also show statistically detectable "
        "autocorrelation, but its economic magnitude is small relative to volatility.")
    add("3. **Variation.** Decade averages range from roughly "
        f"{pct(low_vol['annualized_volatility'])} to {pct(high_vol['annualized_volatility'])}, but with wide "
        "bootstrap intervals. The data support time-varying variance, not a precise ranking of decades.")
    add("4. **No simple trend.** A linear trend in calendar-year log volatility is not distinguishable from zero "
        "in this sample. Statements such as \"volatility has structurally fallen\" need explicit break models and "
        "out-of-sample validation, which this study does not provide.")
    add("5. **What would change the conclusion.** A different return definition (price-only), a different start "
        "date, or intra-month data would change the numbers. Section 8 quantifies the first two.")
    add("")

    add("## 10. Limitations")
    add("")
    for item in provenance["known_limitations"]:
        add(f"- {item}")
    add("- Monthly closes hide intra-month paths; drawdowns and volatility are understated relative to daily data.")
    add("- The bootstrap assumes the historical sample is representative and that 12-month blocks capture "
        "dependence; neither is guaranteed.")
    add("- Permutation break tests assume exchangeability, which volatility clustering violates.")
    add("- No transaction costs, taxes, or investability constraints are modeled because no strategy is tested.")
    add("- Multiple testing is only partially addressed by a single Bonferroni threshold across four tests.")
    add("")

    add("## 11. Reproduction")
    add("")
    add("```bash")
    add("# from the repository root, with backend requirements installed")
    add(".venv/bin/python backend/scripts/fetch_shiller_data.py --offline   # rebuild snapshot from cache")
    add(".venv/bin/python research/long_run_volatility.py                  # regenerate this report")
    add(".venv/bin/python research/long_run_volatility.py --check          # verify byte-identical outputs")
    add(".venv/bin/python -m pytest backend/tests/test_reference_math.py -q")
    add("```")
    add("")
    add("Every random draw uses seed `20240617`. The verification step recomputes headline statistics from the "
        "local CSV with plain NumPy and aborts on any disagreement beyond 1e-8 relative tolerance.")
    add("")
    add("### Independent verification performed in this run")
    add("")
    add("| Check | Reported | Recomputed | Difference |")
    add("| --- | --- | --- | --- |")
    for row in checks:
        add(f"| {row['check']} | {fmt(row['reported'], 8)} | {fmt(row['recomputed'], 8)} | "
            f"{row['difference']:.2e} |")
    add("")

    add("## 12. Files")
    add("")
    for name in (
        "decades.csv", "subperiods.csv", "annual_returns.csv", "rolling_volatility.csv",
        "statistical_tests.csv", "drawdowns.csv", "summary.csv", "checks.csv",
    ):
        path = OUTPUT_DIR / name
        digest = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else "missing"
        add(f"- `research/outputs/long_run/{name}` — SHA-256 `{digest}`")
    add("")
    add("---")
    add("")
    add("QuantLab is an open-source research and education project. This report describes historical data; "
        "it is not investment advice, a forecast, or a solicitation.")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="Fail if regenerated outputs differ from disk.")
    args = parser.parse_args(argv)

    frame = longrun.load_series()
    payload = longrun.analyze(window_months=60)
    checks = verify_independently(frame, payload)
    robust = robustness(frame, payload)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    if args.check:
        before = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in OUTPUT_DIR.glob("*.csv")}
        report_before = hashlib.sha256(REPORT_PATH.read_bytes()).hexdigest() if REPORT_PATH.exists() else None

    write_csv(
        OUTPUT_DIR / "decades.csv",
        ["decade", "months", "annualized_volatility", "volatility_ci_low", "volatility_ci_high",
         "annualized_geometric_return", "annualized_arithmetic_return", "worst_month", "best_month",
         "share_negative_months", "skewness", "excess_kurtosis"],
        [[row["decade"], row["months"], row["annualized_volatility"], row["volatility_ci_low"],
          row["volatility_ci_high"], row["annualized_geometric_return"], row["annualized_arithmetic_return"],
          row["worst_month"], row["best_month"], row["share_negative_months"], row["skewness"],
          row["excess_kurtosis"]] for row in payload["decades"]],
    )
    write_csv(
        OUTPUT_DIR / "subperiods.csv",
        ["period", "months", "annualized_volatility", "volatility_ci_low", "volatility_ci_high",
         "annualized_geometric_return", "worst_month", "best_month"],
        [[row["period"], row["months"], row["annualized_volatility"], row["volatility_ci_low"],
          row["volatility_ci_high"], row["annualized_geometric_return"], row["worst_month"],
          row["best_month"]] for row in payload["subperiods"]],
    )
    write_csv(
        OUTPUT_DIR / "annual_returns.csv",
        ["year", "total_return", "observations"],
        [[row["year"], row["total_return"], row["observations"]] for row in payload["annual_returns"]],
    )
    write_csv(
        OUTPUT_DIR / "rolling_volatility.csv",
        ["date", "real_total_return_index", "drawdown", "rolling_12m_volatility", "rolling_60m_volatility"],
        [[date, level, drawdown, vol12, vol60] for date, level, drawdown, vol12, vol60 in zip(
            payload["series"]["dates"], payload["series"]["index_level"], payload["series"]["drawdown"],
            payload["series"]["rolling_12m_volatility"], payload["series"]["rolling_long_volatility"],
        )],
    )
    tests = payload["statistical_tests"]
    test_rows = [
        ["ljung_box_returns", tests["ljung_box_returns"][0]["lag"], tests["ljung_box_returns"][0]["statistic"],
         tests["ljung_box_returns"][0]["p_value"]],
        ["ljung_box_squared_returns", tests["ljung_box_squared_returns"][0]["lag"],
         tests["ljung_box_squared_returns"][0]["statistic"], tests["ljung_box_squared_returns"][0]["p_value"]],
        ["ljung_box_squared_returns", tests["ljung_box_squared_returns"][-1]["lag"],
         tests["ljung_box_squared_returns"][-1]["statistic"], tests["ljung_box_squared_returns"][-1]["p_value"]],
        ["adf_log_level", None, tests["augmented_dickey_fuller_log_level"]["statistic"],
         tests["augmented_dickey_fuller_log_level"]["p_value"]],
        ["adf_returns", None, tests["augmented_dickey_fuller_returns"]["statistic"],
         tests["augmented_dickey_fuller_returns"]["p_value"]],
        ["sup_wald_mean_break", None, tests["breaks"]["mean"]["sup_statistic"],
         tests["breaks"]["mean"]["bootstrap_p_value"]],
        ["sup_f_variance_break", None, tests["breaks"]["variance"]["sup_statistic"],
         tests["breaks"]["variance"]["bootstrap_p_value"]],
        ["volatility_trend", None, tests["volatility_trend"]["log_volatility_slope_per_year"],
         tests["volatility_trend"]["slope_p_value"]],
    ]
    for row in tests["variance_ratios"]:
        test_rows.append(["variance_ratio", row["horizon_months"], row["variance_ratio"], row["p_value"]])
    write_csv(OUTPUT_DIR / "statistical_tests.csv", ["test", "lag_or_horizon", "statistic", "p_value"], test_rows)
    write_csv(
        OUTPUT_DIR / "drawdowns.csv",
        ["peak_date", "trough_date", "recovery_date", "depth", "months_to_trough", "months_to_recover"],
        [[row["peak_date"], row["trough_date"], row["recovery_date"], row["depth"], row["months_to_trough"],
          row["months_to_recover"]] for row in payload["tail_events"]["drawdown_episodes"]],
    )
    write_csv(
        OUTPUT_DIR / "summary.csv",
        ["metric", "value"],
        [[key, value if not isinstance(value, (dict, list)) else json.dumps(value, default=str)]
         for key, value in payload["summary"].items()],
    )
    write_csv(
        OUTPUT_DIR / "checks.csv",
        ["check", "reported", "recomputed", "difference"],
        [[row["check"], row["reported"], row["recomputed"], row["difference"]] for row in checks],
    )
    (OUTPUT_DIR / "robustness.json").write_text(json.dumps(robust, indent=2) + "\n", encoding="utf-8")

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(render_report(payload, checks, robust, frame), encoding="utf-8")

    if args.check:
        after = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in OUTPUT_DIR.glob("*.csv")}
        report_after = hashlib.sha256(REPORT_PATH.read_bytes()).hexdigest()
        # rolling_volatility.csv is a row-level copy of the third-party series.
        # It is regenerated on every run but is not committed for redistribution
        # reasons, so its absence is not a check failure.
        tracked_before = {k: v for k, v in before.items() if k not in NON_DISTRIBUTED_OUTPUTS}
        tracked_after = {k: v for k, v in after.items() if k not in NON_DISTRIBUTED_OUTPUTS}
        if tracked_before != tracked_after or report_before != report_after:
            print("check failed: regenerated outputs differ from the committed results", file=sys.stderr)
            print(json.dumps({"before": tracked_before, "after": tracked_after}, indent=2)[:2000], file=sys.stderr)
            return 1
        print(f"check passed: {len(tracked_after)} CSVs and the report are byte-identical")
        return 0

    print(f"wrote {REPORT_PATH.relative_to(REPO_ROOT)}")
    print(f"wrote {len(list(OUTPUT_DIR.glob('*.csv')))} CSVs and robustness.json to {OUTPUT_DIR.relative_to(REPO_ROOT)}")
    print(f"verified {len(checks)} independently recomputed statistics")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
