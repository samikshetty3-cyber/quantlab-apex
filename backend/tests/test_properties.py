"""Property-based invariants for financial mathematics.

These tests do not assert that a model is empirically true. They assert that
implementations preserve mathematical identities across a wide input space
(put-call parity, drawdown bounds, monotonic option prices).
"""

from __future__ import annotations

import math

import pandas as pd
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.core import metrics, options

SETTINGS = settings(max_examples=30, deadline=None, suppress_health_check=[HealthCheck.too_slow])


@SETTINGS
@given(
    returns=st.lists(st.floats(min_value=-0.6, max_value=0.6, allow_nan=False, allow_infinity=False), min_size=5, max_size=60)
)
def test_drawdown_is_bounded_and_equity_compounds(returns: list[float]) -> None:
    series = pd.Series(returns)
    equity = metrics.equity_curve(series)
    drawdown = metrics.max_drawdown(equity)
    assert 0.0 <= drawdown <= 1.0
    assert equity.iloc[-1] == pytest.approx(math.prod(1 + value for value in returns))
    summary = metrics.summarize_returns(series)
    assert -1.0 <= summary["total_return"] <= 1e6
    assert summary["observations"] == len(returns)


@SETTINGS
@given(
    spot=st.floats(20, 300),
    strike=st.floats(20, 300),
    time_years=st.floats(0.02, 5),
    rate=st.floats(-0.05, 0.15),
    volatility=st.floats(0.01, 1.5),
)
def test_put_call_parity_holds_for_valid_inputs(
    spot: float, strike: float, time_years: float, rate: float, volatility: float
) -> None:
    call = options.price(spot=spot, strike=strike, time_years=time_years, rate=rate, volatility=volatility, option_type="call")
    put = options.price(spot=spot, strike=strike, time_years=time_years, rate=rate, volatility=volatility, option_type="put")
    assert call["put_call_parity"]["difference"] == pytest.approx(0.0, abs=1e-9)
    assert call["price"] >= max(0.0, spot - strike * math.exp(-rate * time_years)) - 1e-9
    assert put["price"] >= max(0.0, strike * math.exp(-rate * time_years) - spot) - 1e-9


@SETTINGS
@given(
    spot=st.floats(50, 150),
    strike=st.floats(50, 150),
    time_years=st.floats(0.1, 3),
    rate=st.floats(0.0, 0.08),
    low_vol=st.floats(0.05, 0.4),
    high_vol=st.floats(0.45, 1.2),
)
def test_call_price_is_monotone_in_volatility(
    spot: float, strike: float, time_years: float, rate: float, low_vol: float, high_vol: float
) -> None:
    low = options.price(spot=spot, strike=strike, time_years=time_years, rate=rate, volatility=low_vol)
    high = options.price(spot=spot, strike=strike, time_years=time_years, rate=rate, volatility=high_vol)
    assert high["price"] >= low["price"] - 1e-10
    assert 0.0 <= low["greeks"]["delta"] <= 1.0
    assert low["greeks"]["gamma"] >= 0.0
    assert low["greeks"]["vega_per_1_00_vol"] >= 0.0


@SETTINGS
@given(
    values=st.lists(st.floats(min_value=0.1, max_value=1000, allow_nan=False, allow_infinity=False), min_size=2, max_size=40)
)
def test_max_drawdown_matches_bruteforce_definition(values: list[float]) -> None:
    equity = pd.Series(values)
    peak = equity.cummax()
    expected = float(((peak - equity) / peak).max())
    assert metrics.max_drawdown(equity) == pytest.approx(expected)
