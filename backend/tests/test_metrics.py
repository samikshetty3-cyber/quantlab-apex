"""Metrics verified against closed-form/independently computed expectations."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from app.core import metrics


def test_total_return_max_drawdown_and_annualization():
    returns = pd.Series(
        [0.10, -0.05, 0.02, 0.00],
        index=pd.bdate_range("2024-01-01", periods=4),
    )
    equity = (1 + returns).cumprod()
    assert equity.iloc[-1] == pytest.approx(1.1 * 0.95 * 1.02)
    assert metrics.equity_curve(returns).iloc[-1] == pytest.approx(1.0659)
    assert metrics.max_drawdown(metrics.equity_curve(returns)) == pytest.approx(0.05)
    assert metrics.annualized_return(returns) == pytest.approx(1.0659 ** (252 / 4) - 1)
    expected_vol = returns.std(ddof=1) * math.sqrt(252)
    assert metrics.annualized_volatility(returns) == pytest.approx(expected_vol)


def test_sharpe_and_sortino_formulas():
    returns = pd.Series([0.01, -0.02, 0.015, 0.004, -0.006, 0.0])
    rf = 0.02
    excess = returns - rf / 252
    expected_sharpe = excess.mean() / excess.std(ddof=1) * math.sqrt(252)
    assert metrics.sharpe_ratio(returns, rf) == pytest.approx(expected_sharpe)

    downside = np.minimum(returns.to_numpy() - rf / 252, 0.0)
    expected_dd = math.sqrt(np.mean(downside**2)) * math.sqrt(252)
    assert metrics.downside_deviation(returns, rf) == pytest.approx(expected_dd)
    assert metrics.sortino_ratio(returns, rf) == pytest.approx(
        (returns.mean() - rf / 252) * 252 / expected_dd
    )


def test_historical_var_cvar_match_quantiles():
    rng = np.random.default_rng(5)
    returns = pd.Series(rng.normal(0.0003, 0.012, 1000))
    q95 = np.quantile(returns, 0.05)
    q99 = np.quantile(returns, 0.01)
    assert metrics.historical_var(returns, 0.95) == pytest.approx(max(-q95, 0.0))
    assert metrics.historical_var(returns, 0.99) == pytest.approx(max(-q99, 0.0))
    tail95 = returns[returns <= q95]
    assert metrics.historical_cvar(returns, 0.95) == pytest.approx(-tail95.mean())
    with pytest.raises(ValueError):
        metrics.historical_var(returns, 0.4)


def test_beta_and_correlation_are_exact_for_linear_relationship():
    bench = pd.Series([0.01, -0.005, 0.02, 0.0, -0.01, 0.015])
    asset = 2.0 * bench
    assert metrics.beta(asset, bench) == pytest.approx(2.0)
    joined = pd.concat([asset, bench], axis=1)
    assert joined.corr().iloc[0, 1] == pytest.approx(1.0)


def test_calendar_year_compounding_is_geometric():
    index = pd.to_datetime(
        ["2022-12-30", "2023-01-03", "2023-01-04", "2023-12-29", "2024-01-02"]
    )
    returns = pd.Series([0.0, 0.10, -0.10, 0.05, 0.02], index=index)
    rows = metrics.calendar_year_returns(returns)
    assert rows[0].year == 2022
    year_2023 = next(r for r in rows if r.year == 2023)
    assert year_2023.strategy_return == pytest.approx(1.10 * 0.90 * 1.05 - 1)


def test_drawdown_details_identify_peak_trough_and_recovery():
    index = pd.bdate_range("2024-01-01", periods=6)
    equity = pd.Series([1.0, 1.2, 0.9, 1.0, 1.25, 1.3], index=index)
    details = metrics.max_drawdown_details(equity)
    assert details["max_drawdown"] == pytest.approx(0.25)
    assert details["peak_date"] == "2024-01-02"
    assert details["trough_date"] == "2024-01-03"
    assert details["recovery_date"] == "2024-01-05"


def test_summary_win_rate_excludes_flat_days():
    returns = pd.Series([0.01, 0.0, -0.01, 0.0, 0.02])
    summary = metrics.summarize_returns(returns)
    assert summary["daily_win_rate"] == pytest.approx(2 / 3)
    assert summary["flat_day_share"] == pytest.approx(2 / 5)

    empty = metrics.summarize_returns(pd.Series([], dtype=float))
    assert empty["observations"] == 0
    assert empty["total_return"] == 0.0
