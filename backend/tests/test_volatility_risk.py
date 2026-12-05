"""Volatility and risk analytics against controlled return series."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from app.core import risk, volatility


def _patch(monkeypatch, module, close: pd.Series) -> None:
    monkeypatch.setattr(module.data_module, "load_close", lambda *a, **k: close.copy())
    monkeypatch.setattr(module.data_module, "load_returns", lambda *a, **k: close.pct_change().dropna())
    monkeypatch.setattr(module.data_module, "benchmark_ticker", lambda: "QLX-BENCH")
    monkeypatch.setattr(module.data_module, "dataset_notice", lambda: {"label": "test"})
    monkeypatch.setattr(module.data_module, "is_synthetic_ticker", lambda t: True)


def _alternating_close(n: int = 300) -> pd.Series:
    dates = pd.bdate_range("2020-01-01", periods=n)
    log_returns = np.array([0.01 if i % 2 == 0 else -0.01 for i in range(n - 1)])
    return pd.Series(100 * np.exp(np.concatenate([[0.0], np.cumsum(log_returns)])), index=dates)


def test_rolling_volatility_matches_closed_form(monkeypatch):
    close = _alternating_close()
    _patch(monkeypatch, volatility, close)
    out = volatility.analyze("QLX-ALPHA", windows=(21, 63))
    # Alternating +/-1% log returns have sample std ~= 1% -> ~15.87% annualized.
    expected = 0.01 * math.sqrt(252)
    assert out["summary"]["annualized_volatility"] == pytest.approx(expected, rel=2e-3)
    log_returns = np.log(close).diff().dropna()
    expected_21 = log_returns.rolling(21).std(ddof=1).mul(math.sqrt(252)).mean()
    expected_63 = log_returns.rolling(63).std(ddof=1).mul(math.sqrt(252)).mean()
    assert out["windows"]["21"]["annualized_mean"] == pytest.approx(expected_21)
    assert out["windows"]["63"]["annualized_mean"] == pytest.approx(expected_63)
    assert all(v is None or v >= 0 for v in out["rolling_payload"]["rolling"]["21"])
    assert len(out["rolling_payload"]["dates"]) == len(close) - 1


def test_regimes_partition_the_sample(monkeypatch):
    close = _alternating_close()
    _patch(monkeypatch, volatility, close)
    out = volatility.analyze("QLX-ALPHA", windows=(21, 63))
    regimes = out["regimes"]
    assert regimes["available"] is True
    assert sum(r["days"] for r in regimes["rows"]) == sum(
        1 for v in regimes["series"]["regime"] if v is not None
    )
    assert 0.30 < sum(r["share"] for r in regimes["rows"]) <= 1.0000001
    assert regimes["thresholds"]["low_upper"] <= regimes["thresholds"]["mid_upper"]


def test_extreme_counts_are_deterministic(monkeypatch):
    close = _alternating_close(400)
    _patch(monkeypatch, volatility, close)
    out = volatility.analyze("QLX-ALPHA", windows=(21,))
    # Alternating 1% moves with ~1% sigma: essentially no 3-sigma events.
    assert out["extremes"]["rows"][0]["threshold_sigma"] == 2
    counts = [row["observed_count"] for row in out["extremes"]["rows"]]
    assert counts == sorted(counts, reverse=True)
    assert out["extremes"]["absolute_5pct_count"] == 0


def test_variance_swap_beta_and_alpha(monkeypatch):
    dates = pd.bdate_range("2020-01-01", periods=300)
    bench = pd.Series(np.random.default_rng(3).normal(0.0004, 0.01, 300), index=dates)
    asset = 1.5 * bench
    returns = pd.DataFrame({"QLX-ALPHA": asset, "QLX-BENCH": bench})
    _patch(monkeypatch, risk, pd.Series(100.0, index=dates))
    monkeypatch.setattr(risk.data_module, "load_returns", lambda ticker, *a, **k: returns[str(ticker).upper()].copy())
    monkeypatch.setattr(risk.data_module, "load_close", lambda ticker, *a, **k: (100 * (1 + returns[str(ticker).upper()]).cumprod()))
    out = risk.analyze("QLX-ALPHA", risk_free=0.0, corr_tickers=["QLX-BENCH"])
    assert out["statistics"]["beta"] == pytest.approx(1.5)
    assert out["statistics"]["correlation_to_benchmark"] == pytest.approx(1.0)
    assert out["summary"]["alpha_annualized"] == pytest.approx(0.0, abs=1e-10)
    assert out["correlation"]["matrix"][0][1] == pytest.approx(1.0)


def test_tail_risk_direction(monkeypatch):
    rng = np.random.default_rng(9)
    values = rng.normal(0.0, 0.01, 500)
    index = pd.bdate_range("2020-01-01", periods=500)
    returns = pd.DataFrame({"QLX-ALPHA": values, "QLX-BENCH": values * 0.5})
    _patch(monkeypatch, risk, pd.Series(100.0, index=index))
    monkeypatch.setattr(risk.data_module, "load_returns", lambda ticker, *a, **k: returns[str(ticker).upper()].copy())
    out = risk.analyze("QLX-ALPHA", risk_free=0.0, confidences=(0.90, 0.95, 0.99))
    rows = out["tail_risk"]
    assert [r["confidence"] for r in rows] == [0.90, 0.95, 0.99]
    assert rows[0]["var_historical"] <= rows[1]["var_historical"] <= rows[2]["var_historical"]
    assert rows[2]["cvar_historical"] >= rows[2]["var_historical"]
    assert out["statistics"]["beta"] == pytest.approx(2.0)
