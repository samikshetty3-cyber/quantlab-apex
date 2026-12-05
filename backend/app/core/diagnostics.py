"""Deterministic research diagnostics.

This module inspects a dataset and a *declared* research protocol and reports
evidence-based findings. It is deliberately rule-based: no language model, no
external service, and no opaque score.

Two principles drive the design.

* Every finding quotes the statistic that triggered it and says what the
  diagnostic can and cannot establish.
* Passing the checks is not evidence that a result is valid. Several of the
  most important biases in quantitative research (survivorship, publication
  bias, unmodelled market impact, regime change) are not detectable from a
  single return series at all, and the report says so explicitly.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

from . import data as data_module
from . import metrics

SEVERITIES = ("critical", "high", "medium", "low", "info")
SEVERITY_RANK = {name: index for index, name in enumerate(SEVERITIES)}

CHECKS = {
    "sample_size": "Minimum observation count for the requested analysis",
    "missing_values": "Missing or non-finite observations",
    "degenerate_series": "Zero-variance or non-finite return series",
    "outliers": "Share of returns beyond four sample standard deviations",
    "normality": "Jarque–Bera test on daily returns",
    "autocorrelation": "Ljung–Box test on returns (lag 10)",
    "heteroskedasticity": "Ljung–Box test on squared returns (lag 10)",
    "stationarity_returns": "Augmented Dickey–Fuller test on returns",
    "stationarity_prices": "Augmented Dickey–Fuller test on price levels",
    "look_ahead": "Declared signal timing relative to the return it earns",
    "transaction_costs": "Declared transaction-cost assumption",
    "multiple_testing": "Declared number of parameter trials",
    "train_test_separation": "Declared train/test window separation",
    "provenance": "Dataset provenance and synthetic-data status",
    "effective_sample": "Autocorrelation-adjusted effective sample size",
}


def _finding(
    check: str,
    title: str,
    severity: str,
    category: str,
    evidence: str,
    interpretation: str,
    limitation: str,
    action: str,
    **extra,
) -> dict:
    return {
        "check": check,
        "title": title,
        "severity": severity,
        "category": category,
        "evidence": evidence,
        "interpretation": interpretation,
        "limitation": limitation,
        "action": action,
        **extra,
    }


def _adf(series: pd.Series) -> tuple[float, float]:
    from statsmodels.tsa.stattools import adfuller

    values = series.dropna().to_numpy(dtype=float)
    if len(values) < 30 or np.std(values) == 0:
        return float("nan"), float("nan")
    try:
        stat, pvalue, *_ = adfuller(values, autolag="AIC")
        return float(stat), float(pvalue)
    except Exception:  # pragma: no cover - numerical failure on pathological input
        return float("nan"), float("nan")


def _ljung_box(series: pd.Series, lag: int = 10) -> tuple[float, float]:
    from statsmodels.stats.diagnostic import acorr_ljungbox

    values = series.dropna()
    if len(values) <= lag + 2:
        return float("nan"), float("nan")
    frame = acorr_ljungbox(values, lags=[lag], return_df=True)
    return float(frame["lb_stat"].iloc[0]), float(frame["lb_pvalue"].iloc[0])


def _effective_sample(returns: pd.Series, max_lag: int = 10) -> tuple[float, float]:
    """n_eff = n / (1 + 2 * sum_k rho_k) using the sample autocorrelations."""
    r = returns.dropna().to_numpy(dtype=float)
    n = len(r)
    if n < 20:
        return float(n), 0.0
    centred = r - r.mean()
    denominator = float(np.dot(centred, centred))
    if denominator <= 0:
        return float(n), 0.0
    total = 0.0
    for lag in range(1, max_lag + 1):
        rho = float(np.dot(centred[:-lag], centred[lag:]) / denominator)
        total += rho
    factor = max(1.0, 1.0 + 2.0 * total)
    return float(n / factor), float(total)


def audit(
    *,
    ticker: str,
    start=None,
    end=None,
    strategy: str = "ma_crossover",
    cost_bps: float = 10.0,
    signal_lag: int = 1,
    parameter_trials: int = 1,
    trial_sharpes: list[float] | None = None,
    train_start=None,
    train_end=None,
    test_start=None,
    test_end=None,
    stated_out_of_sample: bool = False,
    risk_free: float = 0.02,
    minimum_observations: int = 252,
) -> dict:
    """Run every deterministic check and return findings plus a scorecard."""
    frame = data_module.load_prices(ticker, start, end)
    if frame.empty:
        raise ValueError("No observations in the requested window.")
    close = frame["close"].astype(float)
    returns = close.pct_change().dropna()
    n_obs = int(len(returns))
    findings: list[dict] = []
    check_rows: list[dict] = []

    def record(check: str, passed: bool, detail: str, severity: str) -> None:
        check_rows.append({"check": check, "label": CHECKS[check], "passed": passed, "detail": detail, "worst_severity": severity})

    # 1. Sample size -------------------------------------------------------
    if n_obs < minimum_observations:
        findings.append(
            _finding(
                "sample_size",
                "Insufficient observations",
                "high",
                "sample",
                f"{n_obs} returns available; the requested minimum is {minimum_observations}.",
                "With a short sample, Sharpe ratios, drawdowns, and regression coefficients have very wide sampling error. "
                "A backtest on a few months cannot distinguish skill from noise.",
                "The threshold is a convention, not a law: some questions need far more data, and a long sample can still be unrepresentative.",
                "Extend the sample or report confidence intervals that reflect the small sample.",
            )
        )
        record("sample_size", False, f"{n_obs} observations", "high")
    else:
        record("sample_size", True, f"{n_obs} observations", "info")

    # 2. Missing values ----------------------------------------------------
    missing = {column: int(frame[column].isna().sum()) for column in frame.columns}
    missing_total = int(sum(missing.values()))
    missing_share = missing_total / max(1, frame.size)
    if missing_total:
        severity = "high" if missing_share > 0.02 else "medium"
        findings.append(
            _finding(
                "missing_values",
                "Missing observations",
                severity,
                "data quality",
                f"{missing_total} missing cells ({missing_share:.2%} of the frame); per column: {missing}.",
                "Missing price observations distort returns at the gap boundary and can silently drop rows during alignment.",
                "Whether the gaps are random, weekend/holiday artefacts, or informative (suspensions, delistings) cannot be determined from the file alone.",
                "Document why values are missing and test whether results are sensitive to the imputation or drop rule.",
            )
        )
        record("missing_values", False, f"{missing_total} missing cells", severity)
    else:
        record("missing_values", True, "no missing cells", "info")

    # 3. Degenerate series -------------------------------------------------
    std = float(returns.std(ddof=1)) if n_obs > 1 else 0.0
    non_finite = int(np.sum(~np.isfinite(returns.to_numpy(dtype=float))))
    if not math.isfinite(std) or std <= 1e-15 or non_finite:
        findings.append(
            _finding(
                "degenerate_series",
                "Degenerate return series",
                "critical",
                "data quality",
                f"standard deviation={std:.3e}, non-finite returns={non_finite}.",
                "Volatility, Sharpe, and nearly every risk statistic are undefined or explode when returns have no variation.",
                "A constant price series is technically valid data; the problem is the analysis, not the file.",
                "Verify the price feed and remove or explain the flat segment before interpreting any ratio.",
            )
        )
        record("degenerate_series", False, f"std={std:.3e}", "critical")
    else:
        record("degenerate_series", True, f"std={std:.6f}", "info")

    # 4. Outliers ----------------------------------------------------------
    z = (returns - returns.mean()) / returns.std(ddof=1) if std > 0 else returns * 0
    outlier_share = float((z.abs() > 4).mean())
    if outlier_share > 0.01:
        findings.append(
            _finding(
                "outliers",
                "Heavy tail beyond four standard deviations",
                "medium",
                "distribution",
                f"{outlier_share:.2%} of returns exceed |z| > 4 (expected ~0.006% under normality).",
                "Extreme observations dominate cumulative returns and variance. A handful of days may drive the result.",
                "Outliers are not errors by definition; genuine crashes are exactly this large. Removing them would bias the study toward calm periods.",
                "Report results with and without the largest moves, and check whether the strategy's edge survives their removal.",
            )
        )
        record("outliers", False, f"{outlier_share:.2%} beyond 4σ", "medium")
    else:
        record("outliers", True, f"{outlier_share:.2%} beyond 4σ", "info")

    # 5. Normality ---------------------------------------------------------
    if n_obs >= 20 and std > 0:
        jb = stats.jarque_bera(returns.dropna().to_numpy(dtype=float))
        skew = float(stats.skew(returns.dropna(), bias=False))
        kurt = float(stats.kurtosis(returns.dropna(), fisher=False, bias=False))
        if float(jb.pvalue) < 0.05:
            findings.append(
                _finding(
                    "normality",
                    "Returns are not normally distributed",
                    "low",
                    "distribution",
                    f"Jarque–Bera={float(jb.statistic):.1f}, p={float(jb.pvalue):.3g}, skew={skew:.2f}, kurtosis={kurt:.2f}.",
                    "Normal-theory intervals, parametric VaR, and t-tests on means are unreliable here.",
                    "Rejecting normality does not tell you which distribution is correct, and with large samples the test rejects trivial departures.",
                    "Prefer empirical quantiles, bootstrap intervals, or heavy-tailed models, and report the departure rather than hiding it.",
                )
            )
            record("normality", False, "Jarque–Bera rejects normality", "low")
        else:
            record("normality", True, "no departure detected", "info")
    else:
        record("normality", True, "insufficient data to test", "info")

    # 6–7. Autocorrelation and heteroskedasticity --------------------------
    lb_stat, lb_p = _ljung_box(returns)
    if math.isfinite(lb_p) and lb_p < 0.05:
        findings.append(
            _finding(
                "autocorrelation",
                "Serial dependence in returns",
                "medium",
                "dependence",
                f"Ljung–Box lag 10: Q={lb_stat:.2f}, p={lb_p:.4f}.",
                "Observations are not independent, so standard errors are understated and the effective sample is smaller than the row count.",
                "The test does not identify the source: microstructure effects, stale prices, illiquidity, and genuine predictability all produce this pattern.",
                "Use HAC standard errors, block bootstrap, or Newey–West adjustments, and check whether the dependence survives at longer horizons.",
            )
        )
        record("autocorrelation", False, f"p={lb_p:.4f}", "medium")
    else:
        record("autocorrelation", True, "no dependence detected", "info")

    lb2_stat, lb2_p = _ljung_box(returns**2)
    if math.isfinite(lb2_p) and lb2_p < 0.05:
        findings.append(
            _finding(
                "heteroskedasticity",
                "Volatility clustering",
                "medium",
                "dependence",
                f"Ljung–Box on squared returns (lag 10): Q={lb2_stat:.2f}, p={lb2_p:.4f}.",
                "Variance is not constant. Constant-variance Sharpe standard errors and iid bootstrap schemes are invalid; risk changes with regime.",
                "Clustering is a feature of the data, not an error, and it does not by itself imply predictable returns.",
                "Model conditional variance (EWMA/GARCH), use block resampling, and report performance by volatility regime.",
            )
        )
        record("heteroskedasticity", False, f"p={lb2_p:.4f}", "medium")
    else:
        record("heteroskedasticity", True, "no clustering detected", "info")

    # 8–9. Stationarity ----------------------------------------------------
    price_stat, price_p = _adf(close)
    return_stat, return_p = _adf(returns)
    if math.isfinite(return_p) and return_p > 0.05:
        findings.append(
            _finding(
                "stationarity_returns",
                "Returns fail to reject a unit root",
                "high",
                "stationarity",
                f"ADF statistic={return_stat:.2f}, p={return_p:.3f}.",
                "The mean and variance of the series appear non-constant; averages and Sharpe ratios over the full sample may not be meaningful.",
                "Low power in short samples and structural breaks both produce this result, so a failure to reject is not proof of non-stationarity.",
                "Test subperiods, model the break explicitly, or restrict claims to the observed window.",
            )
        )
        record("stationarity_returns", False, f"p={return_p:.3f}", "high")
    else:
        record("stationarity_returns", True, "returns appear stationary", "info")
    record(
        "stationarity_prices",
        True,
        f"ADF on prices p={price_p:.3g} (non-stationary prices are expected and are not a defect)",
        "info",
    )

    # 10. Look-ahead -------------------------------------------------------
    if int(signal_lag) < 1:
        findings.append(
            _finding(
                "look_ahead",
                "Signal and return are simultaneous",
                "critical",
                "leakage",
                f"Declared signal lag is {signal_lag} bar(s).",
                "A signal computed from the close of bar t that earns the return from t-1 to t uses information that did not exist at execution time. "
                "This is the single most common way a backtest becomes fictional.",
                "A one-bar lag is necessary but not sufficient: revised fundamentals, restated index membership, and survivorship can still leak.",
                "Shift the signal by at least one bar, and document exactly when each input became available.",
            )
        )
        record("look_ahead", False, "signal lag < 1", "critical")
    else:
        record("look_ahead", True, f"signal lag {signal_lag} bar", "info")

    # 11. Transaction costs ------------------------------------------------
    if float(cost_bps) <= 0:
        findings.append(
            _finding(
                "transaction_costs",
                "Zero transaction costs declared",
                "high",
                "execution",
                f"cost_bps={cost_bps}.",
                "Any strategy that trades shows a better result at zero cost than at a realistic cost. High-turnover strategies can lose their entire edge.",
                "The correct cost is unknown and depends on size, venue, and market conditions; a single flat number is itself a simplification.",
                "Charge realistic commissions, spread, and impact, and report sensitivity across a range of cost assumptions.",
            )
        )
        record("transaction_costs", False, "cost_bps = 0", "high")
    else:
        record("transaction_costs", True, f"cost_bps={cost_bps}", "info")

    # 12. Multiple testing -------------------------------------------------
    trials = int(parameter_trials)
    selection = None
    if trials > 1:
        selection = {"trials": trials}
        psr = None
        try:
            from .validation import deflated_sharpe

            if trial_sharpes and len(trial_sharpes) > 1:
                ds = deflated_sharpe(returns, trial_sharpes=trial_sharpes, risk_free=risk_free)
                selection.update(
                    {
                        "annualized_sharpe": ds["annualized_sharpe"],
                        "probabilistic_sharpe_ratio": ds["probabilistic_sharpe_ratio"],
                        "deflated_sharpe_ratio": ds["deflated_sharpe_ratio"],
                        "expected_max_daily_sharpe_under_null": ds["expected_max_daily_sharpe_under_null"],
                        "method": ds["method"],
                        "caveats": ds["caveats"],
                    }
                )
                psr = ds["deflated_sharpe_ratio"]
            else:
                selection["note"] = (
                    "Supply the Sharpes actually observed across the parameter search to compute a deflated Sharpe ratio. "
                    "Without them the trial count is reported but no selection adjustment is estimated."
                )
        except Exception as exc:  # pragma: no cover - degenerate input
            selection["note"] = f"Selection adjustment unavailable: {exc}"
        severity = "high" if trials > 100 else "medium"
        findings.append(
            _finding(
                "multiple_testing",
                "Parameter search inflates apparent skill",
                severity,
                "selection",
                f"{trials} configurations were declared."
                + (f" Deflated Sharpe probability={psr:.3f}." if psr is not None else ""),
                f"With {trials} trials, the best in-sample Sharpe is biased upward even when every configuration has zero true edge. "
                "The more you search, the larger the best lucky result.",
                "The trial count you declare may understate the true search: abandoned ideas, data revisions, and prior research all consume degrees of freedom.",
                "Pre-register the grid, report every trial, and evaluate the selected configuration out of sample.",
            )
        )
        record("multiple_testing", False, f"{trials} trials", severity)
    else:
        record("multiple_testing", True, "single declared configuration", "info")

    # 13. Train/test separation -------------------------------------------
    overlap_message = None
    if train_start and train_end and test_start:
        train_end_ts = pd.Timestamp(train_end)
        test_start_ts = pd.Timestamp(test_start)
        if test_start_ts <= train_end_ts:
            overlap_message = (
                f"test_start={pd.Timestamp(test_start).date()} is not after train_end={train_end_ts.date()}."
            )
        elif (test_start_ts - train_end_ts).days < 1:
            overlap_message = "No gap between train and test windows."
    if overlap_message:
        findings.append(
            _finding(
                "train_test_separation",
                "Train and test windows overlap",
                "critical",
                "leakage",
                overlap_message,
                "Overlapping windows mean the out-of-sample claim is false: the test period was visible during model selection.",
                "Overlap detection only covers the dates you declare; it cannot see iterative peeking at the same test set across projects.",
                "Split strictly by time, keep an untouched holdout, and log every evaluation of that holdout.",
            )
        )
        record("train_test_separation", False, overlap_message, "critical")
    elif stated_out_of_sample and not (test_start and test_end):
        findings.append(
            _finding(
                "train_test_separation",
                "Out-of-sample claim without declared test dates",
                "high",
                "leakage",
                "stated_out_of_sample=true but test_start/test_end were not supplied.",
                "An out-of-sample claim that cannot be located in time cannot be audited.",
                "The dates alone would still not prove the holdout was untouched.",
                "Record the exact test window and every decision made after seeing it.",
            )
        )
        record("train_test_separation", False, "test window undeclared", "high")
    else:
        record("train_test_separation", True, "no overlap declared", "info")

    # 14. Provenance -------------------------------------------------------
    notice = data_module.notice_for(str(ticker).upper())
    if notice.get("is_synthetic"):
        findings.append(
            _finding(
                "provenance",
                "Synthetic demonstration data",
                "info",
                "provenance",
                f"Dataset `{ticker.upper()}` is synthetic ({notice.get('source')}).",
                "Results describe the generating process, not any real security or market. They cannot support claims about real-world performance.",
                "Synthetic data is legitimate for testing software and teaching method mechanics, and is labelled everywhere in QuantLab.",
                "Upload real data with documented provenance before drawing empirical conclusions.",
            )
        )
        record("provenance", True, "synthetic data is labelled", "info")
    else:
        record("provenance", True, notice.get("label", "declared source"), "info")

    # 15. Effective sample -------------------------------------------------
    n_eff, rho_sum = _effective_sample(returns)
    if n_eff < minimum_observations and n_obs >= minimum_observations:
        findings.append(
            _finding(
                "effective_sample",
                "Effective sample is smaller than the row count",
                "medium",
                "dependence",
                f"n={n_obs}, autocorrelation-adjusted n_eff≈{n_eff:.0f} (sum of first 10 autocorrelations={rho_sum:.3f}).",
                "Positive serial dependence means the sample contains less independent information than its length suggests.",
                "The adjustment assumes the dependence is captured by the first ten autocorrelations and is constant over time.",
                "Quote n_eff alongside n when interpreting standard errors.",
            )
        )
        record("effective_sample", False, f"n_eff≈{n_eff:.0f}", "medium")
    else:
        record("effective_sample", True, f"n_eff≈{n_eff:.0f}", "info")

    # Findings for undetectable risks are always reported as limitations.
    undetectable = [
        "Survivorship bias: the file contains only instruments that still exist.",
        "Publication and researcher degrees of freedom: only the trials you declare are counted.",
        "Look-ahead in fundamental data: restatements and revised macro series are not visible in a price file.",
        "Market impact and capacity: a flat cost parameter does not model size-dependent slippage.",
        "Regime change: a single sample cannot establish that the future resembles the past.",
        "Implementation risk: this audit reads declared parameters, not your execution code.",
    ]

    counts = {severity: sum(1 for row in findings if row["severity"] == severity) for severity in SEVERITIES}
    if counts["critical"]:
        verdict = "Blocking issues found"
        verdict_detail = "At least one critical issue invalidates the result as stated. Fix these before quoting any performance number."
    elif counts["high"]:
        verdict = "Review required"
        verdict_detail = "High-severity issues materially weaken the result. Address them or state them as limitations."
    elif counts["medium"]:
        verdict = "Caution advised"
        verdict_detail = "No critical issues were detected, but several medium-severity findings limit what the results can support."
    else:
        verdict = "No automated red flags"
        verdict_detail = "This means the declared inputs passed the checks below. It is not evidence that the research is valid."

    return {
        "ticker": str(ticker).upper(),
        "protocol": {
            "strategy": strategy,
            "cost_bps": float(cost_bps),
            "signal_lag": int(signal_lag),
            "parameter_trials": trials,
            "train_start": str(train_start) if train_start else None,
            "train_end": str(train_end) if train_end else None,
            "test_start": str(test_start) if test_start else None,
            "test_end": str(test_end) if test_end else None,
            "stated_out_of_sample": bool(stated_out_of_sample),
            "risk_free": float(risk_free),
            "minimum_observations": int(minimum_observations),
        },
        "dataset": {
            "ticker": str(ticker).upper(),
            "start": str(close.index[0].date()),
            "end": str(close.index[-1].date()),
            "observations": int(len(close)),
            "return_observations": n_obs,
            "is_synthetic": bool(notice.get("is_synthetic")),
        },
        "sample": {
            "observations": n_obs,
            "mean_daily_return": float(returns.mean()),
            "daily_volatility": float(std),
            "annualized_volatility": float(std * math.sqrt(metrics.TRADING_DAYS)),
            "annualized_sharpe_zero_rate": float(returns.mean() / std * math.sqrt(metrics.TRADING_DAYS)) if std > 0 else None,
            "skewness": float(stats.skew(returns, bias=False)) if n_obs > 2 else None,
            "excess_kurtosis": float(stats.kurtosis(returns, bias=False)) if n_obs > 3 else None,
            "effective_sample": float(n_eff),
            "max_abs_return": float(returns.abs().max()) if n_obs else None,
        },
        "findings": sorted(findings, key=lambda row: SEVERITY_RANK[row["severity"]]),
        "checks": check_rows,
        "scorecard": {
            "checks_run": len(check_rows),
            "checks_passed": sum(1 for row in check_rows if row["passed"]),
            "severity_counts": counts,
            "verdict": verdict,
            "verdict_detail": verdict_detail,
            "not_a_validation_score": (
                "This scorecard counts deterministic checks, not scientific credibility. A study can pass every check and still be wrong."
            ),
        },
        "selection": selection,
        "undetectable_risks": undetectable,
        "method": (
            "Rule-based checks on the requested window using Jarque–Bera, Ljung–Box (lag 10), augmented Dickey–Fuller with AIC lag selection, "
            "an autocorrelation-adjusted effective sample size, and the declared protocol fields. No machine learning or external service is involved."
        ),
        "data_notice": notice,
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }
