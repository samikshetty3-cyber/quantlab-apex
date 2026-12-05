"""Backtest timing, costs, and no-look-ahead behavior."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.core import backtest
from app.core.errors import DataError

DATES = pd.bdate_range("2020-01-01", periods=90)


def _patch_prices(monkeypatch, close: pd.Series) -> None:
    monkeypatch.setattr(backtest.data_module, "load_close", lambda *a, **k: close.copy())
    monkeypatch.setattr(backtest.data_module, "benchmark_ticker", lambda: "QLX-BENCH")
    monkeypatch.setattr(
        backtest.data_module,
        "dataset_notice",
        lambda: {"label": "test", "is_synthetic": True},
    )
    monkeypatch.setattr(
        backtest.data_module,
        "is_synthetic_ticker",
        lambda ticker: True,
    )


def test_ma_position_is_lagged_one_bar(monkeypatch):
    close = pd.Series(np.linspace(100, 190, len(DATES)), index=DATES)
    _patch_prices(monkeypatch, close)
    result = backtest.run_backtest(
        "QLX-ALPHA",
        cfg=backtest.BacktestConfig(strategy="ma_crossover", fast_window=3, slow_window=5, cost_bps=0),
    ).payload
    signal, _ = backtest.generate_signal(close, backtest.BacktestConfig(strategy="ma_crossover", fast_window=3, slow_window=5))
    first_signal = int(np.argmax(signal.to_numpy() == 1.0))
    positions = np.array(result["position"])
    # The signal bar itself is flat; the position is established the following bar.
    assert positions[first_signal] == 0.0
    assert positions[first_signal + 1] == 1.0
    # No return can be earned before the signal exists.
    assert np.all(positions[:first_signal] == 0.0)


def test_signal_shift_prevents_same_bar_return_capture(monkeypatch):
    close = pd.Series(np.geomspace(100, 220, len(DATES)), index=DATES)
    _patch_prices(monkeypatch, close)
    cfg = backtest.BacktestConfig(strategy="momentum", lookback=5, cost_bps=0)
    result = backtest.run_backtest("QLX-ALPHA", cfg=cfg)
    signal, _ = backtest.generate_signal(close, cfg)
    positions = result.payload["position"]
    expected = signal.shift(1).fillna(0.0)
    assert positions == pytest.approx(expected.to_list())
    gross = pd.Series(positions, index=DATES) * close.pct_change().fillna(0)
    assert result.returns.to_numpy() == pytest.approx(gross.to_numpy())


def test_costs_are_charged_on_entry_and_exit(monkeypatch):
    close = pd.Series(np.full(len(DATES), 100.0), index=DATES)
    _patch_prices(monkeypatch, close)
    result = backtest.run_backtest(
        "QLX-ALPHA",
        cfg=backtest.BacktestConfig(strategy="buy_hold", cost_bps=10),
    ).payload
    # One 10bp entry charge, no price movement afterwards.
    assert result["metrics"]["total_return"] == pytest.approx(-0.001)
    assert result["equity"]["strategy"][0] == pytest.approx(0.999)
    assert result["turnover"]["total"] == pytest.approx(1.0)
    # The one-off cost compounds into a small negative annualized return, so the
    # reported drag equals the gap between the (flat) gross CAGR and net CAGR.
    net_cagr = result["metrics"]["annualized_return"]
    assert result["cost_drag_annualized"] == pytest.approx(-net_cagr, rel=1e-9)
    assert result["cost_drag_annualized"] > 0


def test_mean_reversion_entry_exit_state_machine(monkeypatch):
    # Flat, sharp drop, partial recovery, flat: the strategy should enter on the
    # drop bar (executed next bar) and exit when z recovers.
    values = [100.0] * 30 + [95.0, 90.0, 80.0, 85.0, 95.0, 100.0] + [100.0] * 40
    close = pd.Series(values, index=pd.bdate_range("2020-01-01", periods=len(values)))
    _patch_prices(monkeypatch, close)
    cfg = backtest.BacktestConfig(
        strategy="mean_reversion", ma_window=20, entry_z=1.0, exit_z=0.0, cost_bps=0
    )
    result = backtest.run_backtest("QLX-ALPHA", cfg=cfg).payload
    entries = [t for t in result["trades"] if t.get("exit_date") is not None]
    assert len(entries) >= 1
    assert result["exposure"] > 0


def test_validation_rejects_bad_fast_slow_relationship(monkeypatch):
    close = pd.Series(np.linspace(100, 200, len(DATES)), index=DATES)
    _patch_prices(monkeypatch, close)
    with pytest.raises(DataError, match="fast_window"):
        backtest.run_backtest(
            "QLX-ALPHA",
            cfg=backtest.BacktestConfig(strategy="ma_crossover", fast_window=50, slow_window=20),
        )


def test_validation_rejects_window_larger_than_sample(monkeypatch):
    close = pd.Series(np.linspace(100, 200, 60), index=pd.bdate_range("2020-01-01", periods=60))
    _patch_prices(monkeypatch, close)
    with pytest.raises(DataError, match="observations"):
        backtest.run_backtest(
            "QLX-ALPHA",
            cfg=backtest.BacktestConfig(strategy="momentum", lookback=100),
        )


def test_trade_log_dates_match_execution_closes(monkeypatch):
    close = pd.Series(np.linspace(100, 190, len(DATES)), index=DATES)
    _patch_prices(monkeypatch, close)
    cfg = backtest.BacktestConfig(strategy="ma_crossover", fast_window=3, slow_window=5, cost_bps=0)
    result = backtest.run_backtest("QLX-ALPHA", cfg=cfg).payload
    signal, _ = backtest.generate_signal(close, cfg)
    first_signal = int(np.argmax(signal.to_numpy() == 1.0))
    trade = result["trades"][0]
    # The position first exists at first_signal + 1, so execution was at the
    # close of first_signal. The prior implementation recorded the next bar.
    assert trade["entry_date"] == str(DATES[first_signal].date())
    assert trade["entry_price"] == pytest.approx(float(close.iloc[first_signal]))
    assert trade["open"] is True
    assert trade["exit_date"] is None
    assert trade["gross_return"] == pytest.approx(float(close.iloc[-1] / close.iloc[first_signal] - 1))


def test_benchmark_and_equity_lengths_align(monkeypatch):
    close = pd.Series(np.geomspace(100, 150, len(DATES)), index=DATES)
    _patch_prices(monkeypatch, close)
    result = backtest.run_backtest("QLX-ALPHA", cfg=backtest.BacktestConfig(strategy="buy_hold", cost_bps=0)).payload
    n = len(result["dates"])
    assert len(result["equity"]["strategy"]) == n
    assert len(result["equity"]["benchmark"]) == n
    assert len(result["drawdown"]["strategy"]) == n
    assert result["metrics"]["observations"] == n
    assert result["exposure"] == pytest.approx(1.0)
