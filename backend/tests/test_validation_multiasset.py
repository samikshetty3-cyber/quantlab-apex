"""Leakage, reproducibility, and accounting tests for validation and multi-asset."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.core import multiasset, validation


def _series(n: int = 1600, seed: int = 5) -> pd.Series:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2015-01-01", periods=n)
    returns = rng.normal(0.0003, 0.011, n)
    close = 100 * np.cumprod(1 + returns)
    return pd.Series(close, index=dates, name="QLX-ALPHA")


def _patch_validation(monkeypatch, close: pd.Series) -> None:
    monkeypatch.setattr(validation.data_module, "load_close", lambda *a, **k: close.copy())
    monkeypatch.setattr(validation.data_module, "notice_for", lambda *a, **k: {"label": "test"})
    monkeypatch.setattr(validation.data_module, "benchmark_ticker", lambda: "QLX-BENCH")


def test_walk_forward_folds_do_not_overlap_and_respect_embargo(monkeypatch):
    close = _series()
    _patch_validation(monkeypatch, close)
    out = validation.walk_forward(
        "QLX-ALPHA",
        strategy="ma_crossover",
        train_days=500,
        test_days=150,
        embargo_days=7,
        fast_grid=[5, 10],
        slow_grid=[50, 100],
    )
    assert len(out["folds"]) >= 3
    positions = {str(ts.date()): value for ts, value in zip(close.index, close.index)}
    for fold in out["folds"]:
        train_end = pd.Timestamp(fold["train_end"])
        test_start = pd.Timestamp(fold["test_start"])
        # The next 7 business observations after train end are excluded.
        after = close.index[close.index > train_end][:7]
        assert test_start > after[-1]
        assert fold["embargo_days"] == 7
        assert fold["selected_params"]["fast_window"] < fold["selected_params"]["slow_window"]
    assert out["coverage"]["observations"] == len(out["returns"])
    assert out["dates"] == sorted(out["dates"])
    assert 0.0 <= float(np.mean(out["position"])) <= 1.0


def test_walk_forward_is_deterministic(monkeypatch):
    _patch_validation(monkeypatch, _series())
    kwargs = dict(
        strategy="momentum",
        train_days=500,
        test_days=150,
        embargo_days=3,
        lookback_grid=[21, 63, 126],
    )
    first = validation.walk_forward("QLX-ALPHA", **kwargs)
    second = validation.walk_forward("QLX-ALPHA", **kwargs)
    assert first["folds"] == second["folds"]
    assert first["returns"] == second["returns"]
    assert first["selection_stability"] == second["selection_stability"]


def test_block_bootstrap_seed_and_ordering(monkeypatch):
    close = _series(1200)
    _patch_validation(monkeypatch, close)
    returns = close.pct_change().dropna()
    first = validation.block_bootstrap(returns, simulations=300, block_size=15, seed=11)
    second = validation.block_bootstrap(returns, simulations=300, block_size=15, seed=11)
    assert first["intervals"] == second["intervals"]
    for interval in first["intervals"].values():
        assert interval["low"] <= interval["median"] <= interval["high"]
    assert 0.0 <= first["probability_sharpe_below_zero"] <= 1.0


def test_deflated_sharpe_falls_with_more_trials():
    rng = np.random.default_rng(9)
    returns = pd.Series(rng.normal(0.0004, 0.01, 750))
    one = validation.deflated_sharpe(returns)
    many = validation.deflated_sharpe(returns, trial_sharpes=[0.1, 0.4, 0.8, 1.2, 1.8, 2.4])
    assert one["trials"] == 1
    assert many["trials"] == 6
    assert many["deflated_sharpe_ratio"] <= one["deflated_sharpe_ratio"] + 1e-12
    assert 0.0 <= many["deflated_sharpe_ratio"] <= 1.0


def _closes(n: int = 420) -> pd.DataFrame:
    rng = np.random.default_rng(33)
    dates = pd.bdate_range("2018-01-01", periods=n)
    common = rng.normal(0.0003, 0.009, n)
    data = {}
    for i, (ticker, beta, vol) in enumerate(
        [("QLX-ALPHA", 1.0, 0.006), ("QLX-BRAVO", 0.5, 0.008), ("QLX-CHARLIE", 1.3, 0.005)]
    ):
        data[ticker] = 100 * np.cumprod(1 + beta * common + rng.normal(0, vol, n))
    return pd.DataFrame(data, index=dates)


def _patch_multi(monkeypatch, closes: pd.DataFrame) -> None:
    monkeypatch.setattr(multiasset.data_module, "align_closes", lambda *a, **k: closes.copy())
    monkeypatch.setattr(multiasset.data_module, "notice_for_many", lambda *a, **k: {"label": "test"})


def test_multiasset_weights_and_cash_accounting(monkeypatch):
    _patch_multi(monkeypatch, _closes())
    out = multiasset.simulate(
        ["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE"],
        mode="risk_parity",
        rebalance_days=40,
        lookback=80,
        cost_bps=5,
        slippage_bps=1,
        max_weight=0.8,
    )
    assert out["assets"] == ["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE"]
    assert len(out["dates"]) == len(out["equity"]["strategy"])
    for row in out["weights_history"]:
        total = sum(row["weights"].values()) + row["cash_weight"]
        assert total == pytest.approx(1.0, abs=1e-6)
        assert row["cash_weight"] >= 0
        assert all(0 <= w <= 0.8 + 1e-9 for w in row["weights"].values())
    assert all(value > 0 for value in out["equity"]["strategy"])
    assert out["total_cost"] > 0
    assert out["trades"][0]["date"] >= out["dates"][0]


def test_multiasset_costs_reduce_equity_and_delay_changes_trade_dates(monkeypatch):
    _patch_multi(monkeypatch, _closes())
    base = dict(
        mode="equal",
        rebalance_days=30,
        lookback=80,
        slippage_bps=0,
        execution_delay=1,
    )
    free = multiasset.simulate(["QLX-ALPHA", "QLX-BRAVO"], cost_bps=0, **base)
    costly = multiasset.simulate(["QLX-ALPHA", "QLX-BRAVO"], cost_bps=50, **base)
    assert costly["equity"]["strategy"][-1] < free["equity"]["strategy"][-1]
    immediate = multiasset.simulate(["QLX-ALPHA", "QLX-BRAVO"], cost_bps=5, **{**base, "execution_delay": 0})
    assert immediate["weights_history"][0]["decision_date"] == immediate["weights_history"][0]["execution_date"]
    assert free["weights_history"][0]["decision_date"] != free["weights_history"][0]["execution_date"]


def test_equal_weight_constant_prices_is_flat(monkeypatch):
    dates = pd.bdate_range("2020-01-01", periods=300)
    closes = pd.DataFrame({"QLX-ALPHA": 100.0, "QLX-BRAVO": 50.0}, index=dates)
    _patch_multi(monkeypatch, closes)
    out = multiasset.simulate(
        ["QLX-ALPHA", "QLX-BRAVO"],
        mode="equal",
        rebalance_days=30,
        lookback=60,
        cost_bps=0,
        execution_delay=0,
        risk_free=0.0,
    )
    assert out["equity"]["strategy"][-1] == pytest.approx(out["equity"]["strategy"][0])
    assert out["total_cost"] == pytest.approx(0.0)
