"""Performance and risk metrics with explicit annualization conventions.

Conventions
-----------
- Returns are simple (discrete) decimal returns unless a caller passes logs.
- Annualization factor defaults to 252 trading days.
- ``max_drawdown`` is a positive magnitude (e.g. 0.25 for a 25% drawdown).
- ``sharpe``/``sortino`` are annualized using sqrt(252).
- VaR/CVaR are returned as positive loss magnitudes at the requested confidence.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

TRADING_DAYS = 252
# Floating-point tolerance for "no dispersion". A constant series has a sample
# standard deviation around 1e-19 rather than exactly zero, and dividing by that
# residue produces astronomically large Sharpe/beta values. Ratios are therefore
# treated as undefined (reported as 0.0) when dispersion is numerically nil.
DEGENERATE_TOLERANCE = 1e-15


def _degenerate(value: float) -> bool:
    return not np.isfinite(value) or abs(value) <= DEGENERATE_TOLERANCE


def _clean(returns: pd.Series) -> pd.Series:
    return pd.Series(returns, dtype=float).replace([np.inf, -np.inf], np.nan).dropna()


def equity_curve(returns: pd.Series, initial: float = 1.0) -> pd.Series:
    r = _clean(returns)
    return initial * (1.0 + r).cumprod()


def drawdown_series(equity: pd.Series) -> pd.Series:
    peak = equity.cummax()
    return equity / peak - 1.0


def max_drawdown(equity: pd.Series) -> float:
    if len(equity) < 2:
        return 0.0
    dd = drawdown_series(equity)
    return float(-dd.min())


def _label(index_value) -> str:
    if isinstance(index_value, (pd.Timestamp, np.datetime64)):
        return str(pd.Timestamp(index_value).date())
    return str(index_value)


def max_drawdown_details(equity: pd.Series) -> dict:
    if len(equity) < 2:
        return {"max_drawdown": 0.0, "peak_date": None, "trough_date": None, "recovery_date": None, "duration_days": 0}
    dd = drawdown_series(equity)
    trough = dd.idxmin()
    peak = equity.loc[:trough].idxmax()
    after = equity.loc[trough:]
    recovery_candidates = after[after >= equity.loc[peak]]
    recovery = recovery_candidates.index[0] if len(recovery_candidates) else None
    if isinstance(equity.index, pd.DatetimeIndex):
        duration = int((pd.Timestamp(recovery) - pd.Timestamp(peak)).days) if recovery is not None else int((equity.index[-1] - pd.Timestamp(peak)).days)
    else:
        positions = {label: pos for pos, label in enumerate(equity.index)}
        duration = abs(positions[recovery] - positions[peak]) if recovery is not None else abs(len(equity) - 1 - positions[peak])
    return {
        "max_drawdown": float(-dd.min()),
        "peak_date": _label(peak),
        "trough_date": _label(trough),
        "recovery_date": _label(recovery) if recovery is not None else None,
        "duration_days": duration,
    }


def annualized_return(returns: pd.Series, periods: int = TRADING_DAYS) -> float:
    """Geometric annualized return derived from the compounded equity curve."""
    r = _clean(returns)
    if r.empty:
        return 0.0
    growth = float((1.0 + r).prod())
    years = len(r) / periods
    if growth <= 0 or years <= 0:
        return 0.0
    return growth ** (1.0 / years) - 1.0


def annualized_volatility(returns: pd.Series, periods: int = TRADING_DAYS) -> float:
    r = _clean(returns)
    if len(r) < 2:
        return 0.0
    std = float(r.std(ddof=1))
    if _degenerate(std):
        return 0.0
    return float(std * math.sqrt(periods))


def sharpe_ratio(returns: pd.Series, risk_free: float = 0.0, periods: int = TRADING_DAYS) -> float:
    r = _clean(returns)
    if len(r) < 2:
        return 0.0
    excess = r - risk_free / periods
    std = float(excess.std(ddof=1))
    if _degenerate(std):
        return 0.0
    return float(excess.mean() / std * math.sqrt(periods))


def downside_deviation(returns: pd.Series, mar: float = 0.0, periods: int = TRADING_DAYS) -> float:
    """Annualized root-mean-square of shortfalls below the minimum acceptable return."""
    r = _clean(returns) - mar / periods
    downside = np.minimum(r.to_numpy(), 0.0)
    if len(downside) < 2:
        return 0.0
    return float(math.sqrt(np.mean(downside**2)) * math.sqrt(periods))


def sortino_ratio(returns: pd.Series, risk_free: float = 0.0, periods: int = TRADING_DAYS) -> float:
    r = _clean(returns)
    if len(r) < 2:
        return 0.0
    excess_mean = (r.mean() - risk_free / periods) * periods
    dd = downside_deviation(r, risk_free, periods)
    if _degenerate(dd):
        return 0.0
    return float(excess_mean / dd)


def calmar_ratio(returns: pd.Series, periods: int = TRADING_DAYS) -> float:
    eq = equity_curve(returns)
    mdd = max_drawdown(eq)
    if mdd == 0:
        return 0.0
    return float(annualized_return(returns, periods) / mdd)


def historical_var(returns: pd.Series, confidence: float = 0.95) -> float:
    """Historical VaR as a positive loss magnitude: -q_{1-confidence}."""
    r = _clean(returns)
    if len(r) < 2:
        return 0.0
    if not 0.5 < confidence < 1.0:
        raise ValueError("confidence must be between 0.5 and 1.0")
    q = float(np.quantile(r, 1.0 - confidence))
    return float(max(-q, 0.0))


def historical_cvar(returns: pd.Series, confidence: float = 0.95) -> float:
    """Mean of losses at/beyond the VaR threshold, as a positive magnitude."""
    r = _clean(returns)
    if len(r) < 2:
        return 0.0
    q = float(np.quantile(r, 1.0 - confidence))
    tail = r[r <= q]
    if tail.empty:
        return 0.0
    return float(max(-tail.mean(), 0.0))


def beta(returns: pd.Series, benchmark: pd.Series) -> float:
    joined = pd.concat([_clean(returns), _clean(benchmark)], axis=1, join="inner").dropna()
    if len(joined) < 2:
        return 0.0
    cov = np.cov(joined.iloc[:, 0], joined.iloc[:, 1], ddof=1)
    var_b = float(cov[1, 1])
    if _degenerate(var_b):
        return 0.0
    return float(cov[0, 1] / var_b)


def alpha_annualized(returns: pd.Series, benchmark: pd.Series, risk_free: float = 0.0) -> float:
    """CAPM Jensen's alpha (annualized) from a daily OLS intercept."""
    joined = pd.concat([_clean(returns), _clean(benchmark)], axis=1, join="inner").dropna()
    if len(joined) < 3:
        return 0.0
    y = joined.iloc[:, 0].to_numpy() - risk_free / TRADING_DAYS
    x = joined.iloc[:, 1].to_numpy() - risk_free / TRADING_DAYS
    x_var = float(np.var(x, ddof=1))
    if _degenerate(x_var):
        return 0.0
    b = np.cov(y, x, ddof=1)[0, 1] / x_var
    a = y.mean() - b * x.mean()
    return float(a * TRADING_DAYS)


def correlation_matrix(returns: pd.DataFrame) -> pd.DataFrame:
    return returns.dropna(how="all").corr(method="pearson")


def tracking_error(returns: pd.Series, benchmark: pd.Series, periods: int = TRADING_DAYS) -> float:
    joined = pd.concat([_clean(returns), _clean(benchmark)], axis=1, join="inner").dropna()
    if len(joined) < 2:
        return 0.0
    diff = joined.iloc[:, 0] - joined.iloc[:, 1]
    std = float(diff.std(ddof=1))
    if _degenerate(std):
        return 0.0
    return float(std * math.sqrt(periods))


def information_ratio(returns: pd.Series, benchmark: pd.Series, periods: int = TRADING_DAYS) -> float:
    te = tracking_error(returns, benchmark, periods)
    if _degenerate(te):
        return 0.0
    joined = pd.concat([_clean(returns), _clean(benchmark)], axis=1, join="inner").dropna()
    active = (joined.iloc[:, 0] - joined.iloc[:, 1]).mean() * periods
    return float(active / te)


@dataclass
class CalendarYear:
    year: int
    strategy_return: float
    benchmark_return: float


def calendar_year_returns(returns: pd.Series, benchmark: pd.Series | None = None) -> list[CalendarYear]:
    out: list[CalendarYear] = []
    df = pd.DataFrame({"strategy": _clean(returns)})
    if benchmark is not None:
        df["benchmark"] = _clean(benchmark).reindex(df.index)
    if not isinstance(df.index, pd.DatetimeIndex):
        return out
    for year, group in df.groupby(df.index.year):
        if group["strategy"].empty:
            continue
        strat = float((1.0 + group["strategy"].dropna()).prod() - 1.0)
        bench = (
            float((1.0 + group["benchmark"].dropna()).prod() - 1.0)
            if "benchmark" in group and not group["benchmark"].dropna().empty
            else 0.0
        )
        out.append(CalendarYear(int(year), strat, bench))
    return out


def summarize_returns(
    returns: pd.Series,
    benchmark: pd.Series | None = None,
    risk_free: float = 0.0,
    periods: int = TRADING_DAYS,
) -> dict:
    r = _clean(returns)
    eq = equity_curve(r)
    dd = max_drawdown_details(eq)
    summary = {
        "observations": int(len(r)),
        "start": str(pd.Timestamp(r.index[0]).date()) if len(r) else None,
        "end": str(pd.Timestamp(r.index[-1]).date()) if len(r) else None,
        "total_return": float(eq.iloc[-1] - 1.0) if len(eq) else 0.0,
        "annualized_return": annualized_return(r, periods),
        "annualized_volatility": annualized_volatility(r, periods),
        "sharpe_ratio": sharpe_ratio(r, risk_free, periods),
        "sortino_ratio": sortino_ratio(r, risk_free, periods),
        "calmar_ratio": calmar_ratio(r, periods),
        "max_drawdown": dd["max_drawdown"],
        "max_drawdown_peak": dd["peak_date"],
        "max_drawdown_trough": dd["trough_date"],
        "max_drawdown_recovery": dd["recovery_date"],
        "max_drawdown_duration_days": dd["duration_days"],
        "daily_win_rate": float((r > 0).sum() / max((r != 0).sum(), 1)) if len(r) else 0.0,
        "flat_day_share": float((r == 0).mean()) if len(r) else 0.0,
        "best_day": float(r.max()) if len(r) else 0.0,
        "worst_day": float(r.min()) if len(r) else 0.0,
        "var_95": historical_var(r, 0.95),
        "var_99": historical_var(r, 0.99),
        "cvar_95": historical_cvar(r, 0.95),
        "cvar_99": historical_cvar(r, 0.99),
    }
    if benchmark is not None:
        joined = pd.concat([r, _clean(benchmark)], axis=1, join="inner").dropna()
        if not joined.empty:
            b = joined.iloc[:, 1]
            summary["benchmark"] = {
                "ticker": str(b.name) if b.name else None,
                "total_return": float((1.0 + b).prod() - 1.0),
                "annualized_return": annualized_return(b, periods),
                "annualized_volatility": annualized_volatility(b, periods),
                "sharpe_ratio": sharpe_ratio(b, risk_free, periods),
                "max_drawdown": max_drawdown(equity_curve(b)),
            }
            summary["beta"] = beta(r, b)
            summary["alpha_annualized"] = alpha_annualized(r, b, risk_free)
            summary["correlation"] = float(joined.corr().iloc[0, 1])
            summary["tracking_error"] = tracking_error(r, b, periods)
            summary["information_ratio"] = information_ratio(r, b, periods)
    return {k: (None if isinstance(v, float) and not np.isfinite(v) else v) for k, v in summary.items()}
