"""Risk engine: Sharpe, Sortino, drawdowns, historical VaR/CVaR, beta, correlations."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.stats import norm

from . import data as data_module
from . import metrics


def _label(value) -> str:
    return str(value.date()) if hasattr(value, "date") else str(value)


def analyze(
    ticker: str,
    benchmark: str | None = None,
    start=None,
    end=None,
    risk_free: float = 0.02,
    confidences: tuple[float, ...] = (0.95, 0.99),
    corr_tickers: list[str] | None = None,
) -> dict:
    benchmark = benchmark or data_module.benchmark_ticker()
    returns = data_module.load_returns(ticker, start, end, min_obs=60)
    bench_returns = data_module.load_returns(benchmark, start, end, min_obs=60)
    joined = pd.concat([returns, bench_returns], axis=1, join="inner").dropna()
    joined.columns = [str(ticker).upper(), str(benchmark).upper()]
    r = joined.iloc[:, 0]
    b = joined.iloc[:, 1]

    equity = metrics.equity_curve(r)
    dd = metrics.drawdown_series(equity)
    bench_equity = metrics.equity_curve(b)
    summary = metrics.summarize_returns(r, b, risk_free)

    tail_rows = []
    parametric_rows = []
    mu_daily = float(r.mean())
    sigma_daily = float(r.std(ddof=1))
    for c in confidences:
        z = float(norm.ppf(1.0 - c))
        var_normal = max(0.0, -(mu_daily + z * sigma_daily))
        cvar_normal = max(0.0, -mu_daily + sigma_daily * float(norm.pdf(z)) / (1.0 - c))
        tail_rows.append(
            {
                "confidence": c,
                "var_historical": metrics.historical_var(r, c),
                "cvar_historical": metrics.historical_cvar(r, c),
                "benchmark_var_historical": metrics.historical_var(b, c),
                "benchmark_cvar_historical": metrics.historical_cvar(b, c),
            }
        )
        parametric_rows.append(
            {
                "confidence": c,
                "var_normal": float(var_normal),
                "cvar_normal": float(cvar_normal),
                "ten_day_var_normal": float(var_normal * math.sqrt(10)),
                "annualized_mean": float(mu_daily * metrics.TRADING_DAYS),
                "annualized_volatility": float(sigma_daily * math.sqrt(metrics.TRADING_DAYS)),
            }
        )

    requested = [str(t).upper() for t in (corr_tickers or [])]
    tickers = list(dict.fromkeys([str(ticker).upper(), str(benchmark).upper(), *requested]))[:10]
    corr_frame = {}
    for t in tickers:
        try:
            corr_frame[t] = data_module.load_returns(t, start, end, min_obs=60)
        except Exception:
            continue
    corr = pd.DataFrame(corr_frame).dropna() if corr_frame else pd.DataFrame()
    correlation = {
        "tickers": list(corr.columns),
        "matrix": corr.corr().round(10).to_numpy().tolist() if not corr.empty else [],
        "observations": int(len(corr)),
    }

    yearly = metrics.calendar_year_returns(r, b)
    start_label = joined.index[0]
    end_label = joined.index[-1]
    if hasattr(start_label, "date"):
        start_label = start_label.date()
    if hasattr(end_label, "date"):
        end_label = end_label.date()
    stats = {
        "annualized_volatility": metrics.annualized_volatility(r),
        "downside_deviation": metrics.downside_deviation(r, risk_free),
        "beta": metrics.beta(r, b),
        "alpha_annualized": metrics.alpha_annualized(r, b, risk_free),
        "correlation_to_benchmark": float(joined.corr().iloc[0, 1]),
        "tracking_error": metrics.tracking_error(r, b),
        "information_ratio": metrics.information_ratio(r, b),
        "upside_capture": _capture(r, b, upside=True),
        "downside_capture": _capture(r, b, upside=False),
    }

    return {
        "ticker": str(ticker).upper(),
        "benchmark_ticker": str(benchmark).upper(),
        "risk_free": risk_free,
        "dataset": {
            "ticker": str(ticker).upper(),
            "is_synthetic": data_module.is_synthetic_ticker(str(ticker).upper()),
            "start": str(start_label),
            "end": str(end_label),
            "observations": int(len(joined)),
        },
        "summary": summary,
        "statistics": {k: (None if isinstance(v, float) and not np.isfinite(v) else v) for k, v in stats.items()},
        "tail_risk": tail_rows,
        "parametric_tail_risk": {
            "rows": parametric_rows,
            "assumption": (
                "Daily returns are independent and identically distributed normal with constant mean and volatility. "
                "Fat tails, skew, volatility clustering, and serial dependence violate this assumption; historical VaR is preferred for observed tails."
            ),
            "ten_day_note": "The 10-day normal VaR scales one-day VaR by sqrt(10), assuming iid returns and no mean drift.",
        },
        "scenarios": _scenarios(r),
        "stress_periods": _stress_periods(r, b),
        "rolling_correlation": _rolling_correlation(r, b, window=63),
        "correlation": correlation,
        "series": {
            "dates": [_label(ts) for ts in joined.index],
            "equity": [float(v) for v in equity.reindex(joined.index).to_numpy()],
            "benchmark_equity": [float(v) for v in bench_equity.reindex(joined.index).to_numpy()],
            "drawdown": [float(v) for v in dd.reindex(joined.index).to_numpy()],
            "benchmark_drawdown": [
                float(v) for v in metrics.drawdown_series(bench_equity).reindex(joined.index).to_numpy()
            ],
            "returns_histogram": _returns_histogram(r),
        },
        "yearly": [
            {"year": y.year, "strategy_return": y.strategy_return, "benchmark_return": y.benchmark_return}
            for y in yearly
        ],
        "notes": [
            "Historical VaR/CVaR are empirical quantiles of the selected sample, not model forecasts.",
            "VaR and CVaR are reported as positive loss magnitudes (e.g. 0.02 = 2% one-day loss).",
            "Beta and alpha use daily excess returns versus the benchmark over the same window.",
            "Parametric VaR assumes normal iid returns; historical VaR makes no distributional assumption beyond the sample.",
            "Stress episodes are identified from benchmark drawdowns in this sample, so they are in-sample and selection-biased.",
            "Past sample statistics do not persist and are not investment recommendations.",
        ],
        "data_notice": data_module.notice_for(str(ticker).upper()),
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }


def _scenarios(returns: pd.Series) -> dict:
    """Hypothetical one-day shocks anchored to observed quantiles and sigma moves."""
    r = returns.dropna()
    sigma = float(r.std(ddof=1))
    shocks = [
        ("worst_observed_day", float(r.min())),
        ("best_observed_day", float(r.max())),
        ("historical_5th_percentile", float(r.quantile(0.05))),
        ("historical_1st_percentile", float(r.quantile(0.01))),
        ("minus_2_sigma", -2.0 * sigma),
        ("plus_2_sigma", 2.0 * sigma),
    ]
    rows = []
    for name, shock in shocks:
        rows.append(
            {
                "scenario": name,
                "return_shock": shock,
                "value_change_per_1_unit": shock,
                "loss_per_1_unit": max(0.0, -shock),
            }
        )
    return {
        "rows": rows,
        "method": "One-day hypothetical shocks applied to current value; no rebalancing or second-order effects.",
        "caveats": [
            "Scenarios are descriptive historical/sigma anchors, not forecasts or stress-test capital requirements.",
            "Applying a single-day shock ignores volatility changes, correlations, liquidity, and nonlinear exposures.",
        ],
    }


def _stress_periods(returns: pd.Series, benchmark: pd.Series, limit: int = 5) -> list[dict]:
    """Five deepest non-overlapping benchmark drawdown episodes."""
    eq = metrics.equity_curve(benchmark)
    peak = eq.cummax()
    dd = eq / peak - 1.0
    episodes: list[dict] = []
    in_episode = False
    start = None
    trough = None
    prior_peak = None
    for ts, value in dd.items():
        if not in_episode and value < -1e-12:
            in_episode = True
            start = ts
            prior_peak = eq.loc[:ts].idxmax()
            trough = ts
        elif in_episode:
            if value < dd.loc[trough]:
                trough = ts
            if value >= -1e-12:
                episodes.append(_stress_row(returns, benchmark, prior_peak, trough, ts))
                in_episode = False
                start = None
                trough = None
    if in_episode and prior_peak is not None and trough is not None:
        episodes.append(_stress_row(returns, benchmark, prior_peak, trough, None))
    episodes.sort(key=lambda row: row["benchmark_drawdown"], reverse=True)
    return episodes[:limit]


def _stress_row(returns: pd.Series, benchmark: pd.Series, peak, trough, recovery) -> dict:
    def compounded(series: pd.Series, start, end) -> float:
        # Returns strictly after the start close through the end close.
        window = series.loc[(series.index > start) & (series.index <= end)]
        return float((1.0 + window).prod() - 1.0)

    return {
        "peak_date": _label(peak),
        "trough_date": _label(trough),
        "recovery_date": _label(recovery) if recovery is not None else None,
        "benchmark_drawdown": float(1.0 - (1.0 + compounded(benchmark, peak, trough))),
        "asset_return_peak_to_trough": compounded(returns, peak, trough),
        "benchmark_return_peak_to_trough": compounded(benchmark, peak, trough),
        "asset_return_through_recovery": compounded(returns, peak, recovery) if recovery is not None else None,
        "trading_days": int(len(returns.loc[peak:trough])),
        "ongoing": recovery is None,
    }


def _rolling_correlation(returns: pd.Series, benchmark: pd.Series, window: int = 63) -> dict:
    rolling = returns.rolling(window, min_periods=max(20, window // 2)).corr(benchmark)
    valid = rolling.dropna()
    return {
        "window": window,
        "dates": [_label(ts) for ts in rolling.index],
        "values": [None if not np.isfinite(v) else float(v) for v in rolling.to_numpy()],
        "mean": float(valid.mean()) if not valid.empty else None,
        "min": float(valid.min()) if not valid.empty else None,
        "max": float(valid.max()) if not valid.empty else None,
        "observations": int(len(valid)),
    }


def _capture(returns: pd.Series, benchmark: pd.Series, *, upside: bool) -> float | None:
    mask = benchmark > 0 if upside else benchmark < 0
    if mask.sum() < 2:
        return None
    port = (1 + returns[mask]).prod() ** (1 / mask.sum()) - 1
    bench = (1 + benchmark[mask]).prod() ** (1 / mask.sum()) - 1
    if bench == 0:
        return None
    return float(port / bench)


def _returns_histogram(returns: pd.Series, bins: int = 40) -> dict:
    counts, edges = np.histogram(returns.dropna().to_numpy(), bins=bins)
    centers = (edges[:-1] + edges[1:]) / 2
    return {
        "bin_centers": [float(c) for c in centers],
        "counts": [int(c) for c in counts],
    }
