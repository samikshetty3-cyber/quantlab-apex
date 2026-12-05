"""Long-run U.S. equity analytics on a locally built Shiller monthly snapshot.

Scope and conventions
---------------------
This module is deliberately separate from :mod:`app.core.metrics`, which
annualizes with 252 trading days. The long-run series is **monthly**, so every
statistic here states and uses 12 periods per year. Mixing the two conventions
would silently overstate or understate annualized figures.

- Returns are log returns of ``real_total_return_price`` (dividends reinvested,
  CPI-deflated), i.e. real total returns.
- Annualized volatility is the sample standard deviation (``ddof=1``) of monthly
  log returns times sqrt(12). It is a *backward-looking realized* measure.
- Annualized geometric return is ``exp(12 * mean(log return)) - 1``.
- Sharpe ratios divide annualized arithmetic excess return by annualized
  volatility and are not adjusted for the fact that the risk-free rate is not
  observable before 1871.
- Bootstrap intervals use a moving-block bootstrap so serial dependence in
  volatility is not assumed away. Seeds are fixed, so results are reproducible.

Nothing in this module is a forecast, a trading record, or investment advice.
"""

from __future__ import annotations

import copy
import json
import math
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox, breaks_hansen
from statsmodels.tsa.stattools import adfuller

from . import data as data_module
from .errors import DataError, InsufficientDataError

PERIODS_PER_YEAR = 12
BOOTSTRAP_REPS = 2000
BOOTSTRAP_BLOCK = 12
BOOTSTRAP_SEED = 20240617
MIN_MONTHS = 240

REAL_DIR = Path(os.getenv("QUANTLAB_REAL_DATA_DIR", data_module.DATA_DIR / "real"))
SERIES_FILE = REAL_DIR / "sp500_monthly.csv"
PROVENANCE_FILE = REAL_DIR / "provenance.json"


@lru_cache(maxsize=4)
def _read_series_cached(path: str, mtime: float) -> pd.DataFrame:
    frame = pd.read_csv(path, parse_dates=["date"])
    required = {"date", "sp500_nominal", "real_total_return_price", "cpi"}
    missing = required - set(frame.columns)
    if missing:
        raise DataError(f"Long-run dataset is missing column(s): {', '.join(sorted(missing))}.")
    frame = frame.dropna(subset=["date", "real_total_return_price"]).sort_values("date")
    frame = frame.drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)
    if len(frame) < MIN_MONTHS:
        raise InsufficientDataError(
            f"Long-run dataset has only {len(frame)} monthly observations; at least {MIN_MONTHS} are required.",
            required=MIN_MONTHS,
            available=len(frame),
        )
    if (frame["real_total_return_price"] <= 0).any():
        raise DataError("Long-run price index contains non-positive values.")
    # Dates are sorted and de-duplicated immediately above, so ordering and
    # duplicate checks would be unreachable; only continuity is validated here.
    gaps = frame["date"].diff().dt.days.dropna()
    if (gaps > 40).any():
        raise DataError("Long-run dataset contains a gap larger than one month.")
    return frame


def load_series() -> pd.DataFrame:
    if not SERIES_FILE.exists():
        raise DataError(
            "The long-run dataset is missing (it is not redistributed with this "
            "repository). Run `python backend/scripts/fetch_shiller_data.py` to build it."
        )
    return _read_series_cached(str(SERIES_FILE), SERIES_FILE.stat().st_mtime).copy()


def provenance() -> dict:
    if not PROVENANCE_FILE.exists():
        raise DataError("Long-run provenance file is missing; rebuild the dataset.")
    return json.loads(PROVENANCE_FILE.read_text(encoding="utf-8"))


def _returns(frame: pd.DataFrame) -> pd.Series:
    series = np.log(frame["real_total_return_price"]).diff().dropna()
    series.index = pd.DatetimeIndex(frame["date"].iloc[1:])
    series.name = "real_log_return"
    return series


def _annualized_vol(returns: pd.Series | np.ndarray) -> float:
    values = np.asarray(returns, dtype=float)
    if len(values) < 2:
        return 0.0
    return float(np.std(values, ddof=1) * math.sqrt(PERIODS_PER_YEAR))


def _annualized_geometric(returns: pd.Series | np.ndarray) -> float:
    values = np.asarray(returns, dtype=float)
    if len(values) == 0:
        return 0.0
    return float(math.exp(values.mean() * PERIODS_PER_YEAR) - 1.0)


def _annualized_arithmetic(returns: pd.Series | np.ndarray) -> float:
    values = np.asarray(returns, dtype=float)
    if len(values) == 0:
        return 0.0
    return float(values.mean() * PERIODS_PER_YEAR)


def _drawdown(index_levels: pd.Series) -> pd.Series:
    return index_levels / index_levels.cummax() - 1.0


def _drawdown_episodes(index_levels: pd.Series, limit: int = 5) -> list[dict]:
    """Deepest non-overlapping peak-to-recovery episodes at monthly resolution."""
    peak_value = index_levels.iloc[0]
    peak_date = index_levels.index[0]
    trough_value = peak_value
    trough_date = peak_date
    episodes: list[dict] = []
    for ts, value in index_levels.items():
        if value >= peak_value:
            if trough_value < peak_value:
                episodes.append(
                    {
                        "peak_date": str(peak_date.date()),
                        "trough_date": str(trough_date.date()),
                        "recovery_date": str(ts.date()),
                        "depth": float(1.0 - trough_value / peak_value),
                        "months_to_trough": int(
                            (trough_date.year - peak_date.year) * 12 + (trough_date.month - peak_date.month)
                        ),
                        "months_to_recover": int(
                            (ts.year - peak_date.year) * 12 + (ts.month - peak_date.month)
                        ),
                    }
                )
            peak_value, peak_date = value, ts
            trough_value, trough_date = value, ts
        elif value < trough_value:
            trough_value, trough_date = value, ts
    if trough_value < peak_value:
        episodes.append(
            {
                "peak_date": str(peak_date.date()),
                "trough_date": str(trough_date.date()),
                "recovery_date": None,
                "depth": float(1.0 - trough_value / peak_value),
                "months_to_trough": int(
                    (trough_date.year - peak_date.year) * 12 + (trough_date.month - peak_date.month)
                ),
                "months_to_recover": None,
            }
        )
    episodes.sort(key=lambda row: row["depth"], reverse=True)
    return episodes[:limit]


def _decade_table(returns: pd.Series) -> list[dict]:
    frame = pd.DataFrame({"ret": returns})
    frame["decade"] = (frame.index.year // 10) * 10
    rows = []
    for decade, group in frame.groupby("decade"):
        r = group["ret"].to_numpy()
        low, high = _bootstrap_vol_interval(r, reps=600)
        rows.append(
            {
                "decade": f"{int(decade)}s",
                "months": int(len(r)),
                "annualized_volatility": _annualized_vol(r),
                "volatility_ci_low": low,
                "volatility_ci_high": high,
                "annualized_geometric_return": _annualized_geometric(r),
                "annualized_arithmetic_return": _annualized_arithmetic(r),
                "worst_month": float(r.min()),
                "best_month": float(r.max()),
                "share_negative_months": float(np.mean(r < 0)),
                "skewness": float(stats.skew(r, bias=False)),
                "excess_kurtosis": float(stats.kurtosis(r, fisher=True, bias=False)),
            }
        )
    return rows


def _moving_block_sample(values: np.ndarray, rng: np.random.Generator, block: int) -> np.ndarray:
    n = len(values)
    block = max(1, min(block, n))
    count = math.ceil(n / block)
    starts = rng.integers(0, n, size=count)
    offsets = np.arange(block)
    indices = (starts[:, None] + offsets[None, :]) % n
    return values[indices.reshape(-1)[:n]]


def _bootstrap_vol_interval(returns: np.ndarray, *, reps: int = BOOTSTRAP_REPS, seed: int = BOOTSTRAP_SEED) -> tuple[float, float]:
    """95% moving-block bootstrap interval for annualized realized volatility."""
    rng = np.random.default_rng(seed)
    values = np.asarray(returns, dtype=float)
    if len(values) < 12:
        vol = _annualized_vol(values)
        return vol, vol
    draws = np.empty(reps)
    for i in range(reps):
        draws[i] = _annualized_vol(_moving_block_sample(values, rng, BOOTSTRAP_BLOCK))
    low, high = np.percentile(draws, [2.5, 97.5])
    return float(low), float(high)


def _bootstrap_difference_interval(
    first: np.ndarray, second: np.ndarray, *, reps: int = BOOTSTRAP_REPS, seed: int = BOOTSTRAP_SEED
) -> dict:
    """Bootstrap interval for the difference in annualized volatility (second - first)."""
    rng = np.random.default_rng(seed)
    first = np.asarray(first, dtype=float)
    second = np.asarray(second, dtype=float)
    observed = _annualized_vol(second) - _annualized_vol(first)
    draws = np.empty(reps)
    for i in range(reps):
        draws[i] = _annualized_vol(_moving_block_sample(second, rng, BOOTSTRAP_BLOCK)) - _annualized_vol(
            _moving_block_sample(first, rng, BOOTSTRAP_BLOCK)
        )
    low, high = np.percentile(draws, [2.5, 97.5])
    return {
        "difference": float(observed),
        "ci_low": float(low),
        "ci_high": float(high),
        "share_of_draws_above_zero": float(np.mean(draws > 0)),
    }


def _sup_statistics(values: np.ndarray) -> tuple[float, float, float, int, int]:
    """Sup-Wald style statistics for one unknown break in the mean and the variance.

    Returns ``(mean_stat, variance_stat, split_share, mean_index, variance_index)``.
    The candidate set trims 15% at each end, following Andrews (1993).
    """
    n = len(values)
    low = max(2, int(round(n * 0.15)))
    high = min(n - 2, int(round(n * 0.85)))
    if high <= low:
        return 0.0, 0.0, 0.0, low, low
    cumulative = np.cumsum(values)
    cumulative_sq = np.cumsum(values**2)
    split = np.arange(low, high + 1)
    n1 = split
    n2 = n - split
    sum1 = cumulative[split - 1]
    sum2 = cumulative[-1] - sum1
    mean1 = sum1 / n1
    mean2 = sum2 / n2
    ss1 = cumulative_sq[split - 1] - sum1**2 / n1
    ss2 = cumulative_sq[-1] - cumulative_sq[split - 1] - sum2**2 / n2
    var1 = np.maximum(ss1 / (n1 - 1), 0.0)
    var2 = np.maximum(ss2 / (n2 - 1), 0.0)
    denom = np.sqrt(var1 / n1 + var2 / n2)
    with np.errstate(divide="ignore", invalid="ignore"):
        mean_stat = np.where(denom > 1e-18, (mean1 - mean2) ** 2 / denom**2, 0.0)
        ratio = np.where((var2 > 1e-24), var1 / var2, np.inf)
        variance_stat = np.maximum(ratio, 1.0 / np.where(ratio > 0, ratio, np.inf))
    mean_stat = np.nan_to_num(mean_stat, nan=0.0, posinf=0.0)
    variance_stat = np.nan_to_num(variance_stat, nan=0.0, posinf=0.0)
    return (
        float(mean_stat.max()),
        float(variance_stat.max()),
        float(split[int(variance_stat.argmax())] / n),
        int(split[int(mean_stat.argmax())]),
        int(split[int(variance_stat.argmax())]),
    )


def _break_tests(returns: pd.Series, *, reps: int = 1000, seed: int = BOOTSTRAP_SEED) -> dict:
    """Single-break sup-Wald tests with permutation p-values.

    Permuting the observed returns preserves their marginal distribution (fat
    tails included), so the p-values do not rely on normality. The null is still
    exchangeability: volatility clustering can therefore produce a rejection
    that is not a one-off structural break. Rejecting stability does not identify
    a cause, and multiple changes require a Bai-Perron style procedure that this
    project does not implement.
    """
    values = returns.to_numpy()
    dates = returns.index
    mean_stat, variance_stat, split_share, mean_index, variance_index = _sup_statistics(values)
    rng = np.random.default_rng(seed)
    null_mean = np.empty(reps)
    null_var = np.empty(reps)
    for i in range(reps):
        shuffled = rng.permutation(values)
        null_mean[i], null_var[i] = _sup_statistics(shuffled)[:2]

    mean_p = float((np.sum(null_mean >= mean_stat) + 1) / (reps + 1))
    variance_p = float((np.sum(null_var >= variance_stat) + 1) / (reps + 1))

    hansen = None
    try:
        # Test instability of a constant and an AR(1) coefficient: a minimal,
        # interpretable dynamic model rather than a regression on a time trend.
        y = values[1:]
        design = sm.add_constant(values[:-1])
        fit = sm.OLS(y, design).fit()
        statistic, pvalue, _ = breaks_hansen(fit)
        hansen = {"statistic": float(statistic), "p_value": float(pvalue)}
    except Exception:  # pragma: no cover - defensive; statsmodels API drift
        hansen = None

    return {
        "mean": {
            "sup_statistic": mean_stat,
            "bootstrap_p_value": mean_p,
            "break_date": str(dates[min(mean_index, len(dates)) - 1].date()) if 0 < mean_index <= len(dates) else None,
            "note": "Sup-Wald test for one unknown break in the mean, 15% trimming, permutation null.",
        },
        "variance": {
            "sup_statistic": variance_stat,
            "bootstrap_p_value": variance_p,
            "break_date": str(dates[min(variance_index, len(dates)) - 1].date()) if 0 < variance_index <= len(dates) else None,
            "split_share": split_share,
            "note": "Sup-F test for one unknown break in the variance (max of the variance ratio and its reciprocal), permutation null.",
        },
        "hansen_instability": hansen,
        "caveats": [
            "Every test conditions on a single break; gradual or repeated regime changes are invisible to it.",
            "Permutation nulls assume exchangeable observations; volatility clustering can reject without a single break.",
            "Rejecting stability describes the sample; it does not forecast the next regime.",
        ],
    }


def _variance_ratio(returns: pd.Series, horizon: int) -> dict:
    """Lo-MacKinlay variance-ratio test with a heteroskedasticity-robust z-statistic."""
    values = returns.to_numpy()
    n = len(values)
    if horizon < 2 or horizon >= n // 2:
        raise DataError("Variance-ratio horizon is out of range for this sample.")
    mu = values.mean()
    demeaned = values - mu
    variance_1 = float(np.sum(demeaned**2) / (n - 1))
    aggregated = np.convolve(values, np.ones(horizon), mode="valid")
    variance_q = float(np.sum((aggregated - horizon * mu) ** 2) / (horizon * (n - horizon + 1)))
    ratio = variance_q / variance_1 if variance_1 > 0 else float("nan")

    # Lo-MacKinlay (1988) heteroskedasticity-consistent variance of the ratio.
    delta = 0.0
    denominator = float(np.sum(demeaned**2)) ** 2
    if denominator > 0:
        for lag in range(1, horizon):
            weight = (2.0 * (horizon - lag) / horizon) ** 2
            numerator = float(np.sum((demeaned[:-lag] ** 2) * (demeaned[lag:] ** 2)))
            delta += weight * numerator / denominator
    z_stat = (ratio - 1.0) / math.sqrt(delta) if delta > 0 else float("nan")
    p_value = float(2 * (1 - stats.norm.cdf(abs(z_stat)))) if np.isfinite(z_stat) else None
    return {
        "horizon_months": int(horizon),
        "variance_ratio": float(ratio),
        "z_statistic": float(z_stat) if np.isfinite(z_stat) else None,
        "p_value": p_value,
        "interpretation": (
            "A ratio below one indicates mean reversion at this horizon; above one indicates momentum. "
            "The test is a joint null of a random walk with heteroskedasticity-robust errors."
        ),
    }


def _yearly_volatility_trend(returns: pd.Series) -> dict:
    frame = pd.DataFrame({"ret": returns})
    frame["year"] = frame.index.year
    yearly = frame.groupby("year")["ret"].agg(["count", "std"]).dropna()
    yearly = yearly[yearly["count"] >= 10]
    if len(yearly) < 20:
        return {"available": False, "reason": "At least 20 complete calendar years are required."}
    log_vol = np.log(yearly["std"].to_numpy() * math.sqrt(PERIODS_PER_YEAR))
    years = yearly.index.to_numpy(dtype=float)
    design = sm.add_constant(years)
    fit = sm.OLS(log_vol, design).fit(cov_type="HAC", cov_kwds={"maxlags": 5})
    slope = float(fit.params[1])
    ci_low, ci_high = (float(x) for x in fit.conf_int()[1])
    spearman = stats.spearmanr(years, log_vol)
    return {
        "available": True,
        "years": int(len(yearly)),
        "first_year": int(years[0]),
        "last_year": int(years[-1]),
        "log_volatility_slope_per_year": slope,
        "percent_change_per_decade": float((math.exp(slope * 10) - 1.0) * 100.0),
        "slope_ci_low": ci_low,
        "slope_ci_high": ci_high,
        "slope_p_value": float(fit.pvalues[1]),
        "spearman_rho": float(spearman.statistic),
        "spearman_p_value": float(spearman.pvalue),
        "method": "OLS of log(calendar-year realized volatility) on the year with Newey-West HAC (5 lags).",
        "caveat": (
            "Annual volatility is treated as independent observations; the slope cannot separate sampling noise, "
            "clustering, or regime change, and a near-zero slope does not show volatility is constant."
        ),
        "rows": [
            {"year": int(year), "realized_volatility": float(row["std"] * math.sqrt(PERIODS_PER_YEAR))}
            for year, row in yearly.iterrows()
        ],
    }


def _subperiod_rows(returns: pd.Series) -> list[dict]:
    windows = [
        ("1871-1945", "1871-01-01", "1945-12-31"),
        ("1946-1979", "1946-01-01", "1979-12-31"),
        ("1980-1999", "1980-01-01", "1999-12-31"),
        ("2000-2024", "2000-01-01", "2024-12-31"),
    ]
    rows = []
    for label, start, end in windows:
        subset = returns.loc[(returns.index >= pd.Timestamp(start)) & (returns.index <= pd.Timestamp(end))]
        if len(subset) < 60:
            continue
        low, high = _bootstrap_vol_interval(subset.to_numpy(), reps=600)
        rows.append(
            {
                "period": label,
                "months": int(len(subset)),
                "annualized_volatility": _annualized_vol(subset),
                "volatility_ci_low": low,
                "volatility_ci_high": high,
                "annualized_geometric_return": _annualized_geometric(subset),
                "worst_month": float(subset.min()),
                "best_month": float(subset.max()),
            }
        )
    return rows


def analyze(
    start=None,
    end=None,
    window_months: int = 60,
    *,
    bootstrap_reps: int = BOOTSTRAP_REPS,
) -> dict:
    """Analyze the locally built snapshot, caching by window and file identity.

    The dataset is a frozen public snapshot, so repeated requests for the same
    window need not recompute the bootstrap and break tests. The cache key
    includes the file's mtime and size, so replacing the CSV invalidates it.
    A deep copy is returned because callers may format the payload in place.
    """
    try:
        stat = SERIES_FILE.stat()
        stamp = (round(stat.st_mtime, 6), stat.st_size)
    except OSError:  # pragma: no cover - load_series raises a clearer error
        stamp = (0.0, 0)
    return copy.deepcopy(
        _analyze_cached(
            str(start) if start is not None else None,
            str(end) if end is not None else None,
            int(window_months),
            int(bootstrap_reps),
            stamp,
        )
    )


@lru_cache(maxsize=12)
def _analyze_cached(
    start,
    end,
    window_months: int,
    bootstrap_reps: int,
    stamp,
) -> dict:
    if window_months not in {12, 36, 60, 120}:
        raise DataError("window_months must be one of 12, 36, 60, or 120.")
    frame = load_series()
    if start is not None:
        frame = frame[frame["date"] >= pd.Timestamp(start)]
    if end is not None:
        frame = frame[frame["date"] <= pd.Timestamp(end)]
    frame = frame.reset_index(drop=True)
    if len(frame) < MIN_MONTHS:
        raise InsufficientDataError(
            f"The selected window has {len(frame)} months; at least {MIN_MONTHS} are required.",
            required=MIN_MONTHS,
            available=len(frame),
        )
    returns = _returns(frame)
    index_levels = pd.Series(
        frame["real_total_return_price"].to_numpy(dtype=float), index=pd.DatetimeIndex(frame["date"])
    )
    index_levels = index_levels / index_levels.iloc[0] * 100.0
    vol = _annualized_vol(returns)
    low, high = _bootstrap_vol_interval(returns.to_numpy(), reps=bootstrap_reps)
    drawdown = _drawdown(index_levels)
    simple_returns = np.expm1(returns.to_numpy())
    simple_vol = float(np.std(simple_returns, ddof=1) * math.sqrt(PERIODS_PER_YEAR)) if len(returns) > 1 else 0.0
    jb = stats.jarque_bera(returns)
    skew = float(stats.skew(returns, bias=False))
    kurt = float(stats.kurtosis(returns, fisher=True, bias=False))

    rolling_12 = returns.rolling(12, min_periods=12).std(ddof=1) * math.sqrt(PERIODS_PER_YEAR)
    rolling_long = returns.rolling(window_months, min_periods=window_months).std(ddof=1) * math.sqrt(PERIODS_PER_YEAR)
    current_long = rolling_long.dropna()
    latest_long = float(current_long.iloc[-1]) if len(current_long) else None
    percentile_of_latest = float((current_long <= latest_long).mean() * 100.0) if latest_long is not None else None

    lb_returns = acorr_ljungbox(returns, lags=[12, 24], return_df=True)
    lb_squared = acorr_ljungbox(returns**2, lags=[12, 24], return_df=True)
    adf_level = adfuller(np.log(frame["real_total_return_price"].to_numpy()), autolag="AIC", result_object=False)
    adf_returns = adfuller(returns.to_numpy(), autolag="AIC", result_object=False)

    first_half = returns.loc[returns.index < pd.Timestamp("1946-01-01")]
    second_half = returns.loc[returns.index >= pd.Timestamp("1946-01-01")]
    difference = _bootstrap_difference_interval(first_half.to_numpy(), second_half.to_numpy(), reps=bootstrap_reps)

    drawdown_episodes = _drawdown_episodes(index_levels, limit=5)
    annual_rows = [
        {"year": int(year), "total_return": float((1.0 + group).prod() - 1.0), "observations": int(len(group))}
        for year, group in pd.Series(np.expm1(returns)).groupby(returns.index.year)
    ]

    return {
        "dataset": {
            "dataset_id": "SHILLER-SP500-MONTHLY",
            "label": "U.S. S&P Composite, real total return (public long-run series)",
            "is_synthetic": False,
            "frequency": "monthly",
            "annualization": PERIODS_PER_YEAR,
            "start": str(frame["date"].iloc[0].date()),
            "end": str(frame["date"].iloc[-1].date()),
            "months": int(len(frame)),
            "source": "Robert J. Shiller, Irrational Exuberance dataset",
            "license": provenance()["license"],
            "provenance": provenance(),
        },
        "summary": {
            "months": int(len(frame)),
            "return_observations": int(len(returns)),
            "annualized_volatility": vol,
            "volatility_ci_low": low,
            "volatility_ci_high": high,
            "annualized_geometric_return": _annualized_geometric(returns),
            "annualized_arithmetic_return": _annualized_arithmetic(returns),
            "simple_return_annualized_volatility": simple_vol,
            "monthly_volatility": float(returns.std(ddof=1)),
            "mean_monthly_log_return": float(returns.mean()),
            "sharpe_ratio_zero_rate": float(
                returns.mean() * PERIODS_PER_YEAR / (returns.std(ddof=1) * math.sqrt(PERIODS_PER_YEAR))
            )
            if returns.std(ddof=1) > 0
            else 0.0,
            "skewness": skew,
            "excess_kurtosis": kurt,
            "jarque_bera_statistic": float(jb.statistic),
            "jarque_bera_p_value": float(jb.pvalue),
            "worst_month": float(returns.min()),
            "worst_month_date": str(returns.idxmin().date()),
            "best_month": float(returns.max()),
            "best_month_date": str(returns.idxmax().date()),
            "share_negative_months": float((returns < 0).mean()),
            "max_drawdown": float(-drawdown.min()),
            "max_drawdown_trough": str(drawdown.idxmin().date()),
            "current_rolling_volatility": latest_long,
            "current_rolling_window_months": int(window_months),
            "current_rolling_volatility_percentile": percentile_of_latest,
            "total_growth_multiple": float(index_levels.iloc[-1] / 100.0),
            "years": round(len(returns) / PERIODS_PER_YEAR, 2),
        },
        "series": {
            "dates": [str(ts.date()) for ts in index_levels.index],
            "index_level": [float(v) for v in index_levels.to_numpy()],
            "drawdown": [float(v) for v in drawdown.to_numpy()],
            "rolling_12m_volatility": [None if not np.isfinite(v) else float(v) for v in rolling_12.to_numpy()],
            "rolling_long_volatility": [None if not np.isfinite(v) else float(v) for v in rolling_long.to_numpy()],
            "rolling_long_window_months": int(window_months),
        },
        "annual_returns": annual_rows,
        "decades": _decade_table(returns),
        "subperiods": _subperiod_rows(returns),
        "tail_events": {
            "quantile_01_monthly_return": float(np.quantile(returns, 0.01)),
            "quantile_05_monthly_return": float(np.quantile(returns, 0.05)),
            "months_below_minus_10pct": int((returns < math.log(0.90)).sum()),
            "months_below_minus_20pct": int((returns < math.log(0.80)).sum()),
            "worst_twelve_month_return": float(np.expm1(min(np.convolve(returns.to_numpy(), np.ones(12), mode="valid")))),
            "drawdown_episodes": drawdown_episodes,
        },
        "statistical_tests": {
            "ljung_box_returns": [
                {"lag": int(lag), "statistic": float(row["lb_stat"]), "p_value": float(row["lb_pvalue"])}
                for lag, row in lb_returns.iterrows()
            ],
            "ljung_box_squared_returns": [
                {"lag": int(lag), "statistic": float(row["lb_stat"]), "p_value": float(row["lb_pvalue"])}
                for lag, row in lb_squared.iterrows()
            ],
            "augmented_dickey_fuller_log_level": {
                "statistic": float(adf_level[0]),
                "p_value": float(adf_level[1]),
                "used_lag": int(adf_level[2]),
                "nobs": int(adf_level[3]),
                "critical_values": {key: float(value) for key, value in adf_level[4].items()},
                "interpretation": "A high p-value fails to reject a unit root in the log price index, as expected for a growing index.",
            },
            "augmented_dickey_fuller_returns": {
                "statistic": float(adf_returns[0]),
                "p_value": float(adf_returns[1]),
                "used_lag": int(adf_returns[2]),
                "nobs": int(adf_returns[3]),
                "critical_values": {key: float(value) for key, value in adf_returns[4].items()},
                "interpretation": "A low p-value rejects a unit root in monthly log returns, consistent with stationary returns.",
            },
            "variance_ratios": [_variance_ratio(returns, horizon) for horizon in (12, 60)],
            "breaks": _break_tests(returns),
            "subperiod_difference_1946_minus_pre1946": {
                **difference,
                "method": "Moving-block bootstrap (12-month blocks, 2000 draws) of each period's annualized volatility.",
            },
            "volatility_trend": _yearly_volatility_trend(returns),
        },
        "notes": [
            "Monthly real total returns from the locally built Shiller snapshot; annualization uses 12 periods, not 252 days.",
            "Volatility is realized and backward-looking; it is not a forecast or an implied volatility.",
            "Bootstrap intervals resample overlapping 12-month blocks, so they reflect serial dependence in volatility.",
            "The S&P Composite before 1957 is not today's S&P 500; index composition changes are not modeled.",
            "Break tests identify a single unknown date and cannot establish causation. Provider revisions change history.",
        ],
    }
