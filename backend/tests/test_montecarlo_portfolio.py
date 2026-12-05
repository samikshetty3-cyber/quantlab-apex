"""Monte Carlo reproducibility and portfolio optimizer correctness."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from app.core import montecarlo, portfolio


def _patch_close(monkeypatch, close: pd.Series) -> None:
    monkeypatch.setattr(montecarlo.data_module, "load_close", lambda *a, **k: close.copy())
    monkeypatch.setattr(montecarlo.data_module, "dataset_notice", lambda: {"label": "test"})


def test_gbm_reproducible_for_seed(monkeypatch):
    dates = pd.bdate_range("2020-01-01", periods=300)
    close = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.01, 300))), index=dates)
    _patch_close(monkeypatch, close)
    kwargs = dict(horizon_days=252, simulations=500, seed=7, mu=0.08, sigma=0.2, initial_value=100.0)
    first = montecarlo.simulate("QLX-ALPHA", **kwargs)
    second = montecarlo.simulate("QLX-ALPHA", **kwargs)
    another = montecarlo.simulate("QLX-ALPHA", **{**kwargs, "seed": 8})
    assert first["terminal"]["median"] == pytest.approx(second["terminal"]["median"])
    assert first["sample_paths"] == second["sample_paths"]
    assert first["terminal"]["median"] != pytest.approx(another["terminal"]["median"])
    assert first["dates"][0] == str(dates[-1].date())
    assert len(first["dates"]) == 253


def test_gbm_median_matches_lognormal_formula(monkeypatch):
    dates = pd.bdate_range("2020-01-01", periods=300)
    close = pd.Series(np.linspace(100, 120, 300), index=dates)
    _patch_close(monkeypatch, close)
    out = montecarlo.simulate(
        "QLX-ALPHA",
        horizon_days=252,
        simulations=20000,
        seed=123,
        mu=0.08,
        sigma=0.2,
        initial_value=100.0,
    )
    analytic_median = 100 * math.exp((0.08 - 0.5 * 0.2**2) * 1.0)
    assert out["terminal"]["median"] == pytest.approx(analytic_median, rel=0.01)
    assert out["parameters"]["mu_source"] == "user"
    assert out["parameters"]["sigma_source"] == "user"


def test_percentile_bands_are_ordered(monkeypatch):
    dates = pd.bdate_range("2020-01-01", periods=100)
    _patch_close(monkeypatch, pd.Series(np.linspace(100, 110, 100), index=dates))
    out = montecarlo.simulate("QLX-ALPHA", horizon_days=60, simulations=400, seed=3, percentiles=[5, 25, 50, 75, 95])
    bands = out["percentile_bands"]
    for i in range(61):
        values = [bands[p][i] for p in ["5", "25", "50", "75", "95"]]
        assert values == sorted(values)
    assert out["probabilities"]["prob_loss"] + out["probabilities"]["prob_gain_10pct"] <= 1.0000001


def test_simulation_seed_bounds(monkeypatch):
    dates = pd.bdate_range("2020-01-01", periods=100)
    _patch_close(monkeypatch, pd.Series(np.linspace(100, 110, 100), index=dates))
    with pytest.raises(Exception):
        montecarlo.simulate("QLX-ALPHA", simulations=100, seed=-1)


def test_min_variance_matches_two_asset_closed_form(monkeypatch):
    rng = np.random.default_rng(21)
    n = 500
    dates = pd.bdate_range("2020-01-01", periods=n)
    r1 = rng.normal(0.0005, 0.012, n)
    r2 = rng.normal(0.0002, 0.008, n)
    closes = pd.DataFrame(
        {
            "QLX-ALPHA": 100 * np.cumprod(1 + r1),
            "QLX-BRAVO": 50 * np.cumprod(1 + r2),
        },
        index=dates,
    )
    monkeypatch.setattr(portfolio.data_module, "align_closes", lambda *a, **k: closes.copy())
    monkeypatch.setattr(portfolio.data_module, "dataset_notice", lambda: {"label": "test"})
    out = portfolio.optimize(["QLX-ALPHA", "QLX-BRAVO"], risk_free=0.0, frontier_points=10)
    daily = closes.pct_change().dropna()
    cov = daily.cov().to_numpy() * 252
    s1, s2 = math.sqrt(cov[0, 0]), math.sqrt(cov[1, 1])
    rho = cov[0, 1] / (s1 * s2)
    w1 = (s2**2 - rho * s1 * s2) / (s1**2 + s2**2 - 2 * rho * s1 * s2)
    weights = out["weights"]["min_variance"]
    assert sum(weights) == pytest.approx(1.0, abs=1e-6)
    assert weights[0] == pytest.approx(w1, abs=2e-3)
    assert weights[1] == pytest.approx(1 - w1, abs=2e-3)


def test_portfolio_constraints_and_frontier(monkeypatch):
    rng = np.random.default_rng(4)
    n = 600
    dates = pd.bdate_range("2019-01-01", periods=n)
    factors = rng.normal(0, 0.01, n)
    closes = pd.DataFrame(
        {
            "QLX-ALPHA": 100 * np.cumprod(1 + factors + rng.normal(0, 0.005, n)),
            "QLX-BRAVO": 80 * np.cumprod(1 + 0.6 * factors + rng.normal(0, 0.006, n)),
            "QLX-CHARLIE": 60 * np.cumprod(1 + 1.2 * factors + rng.normal(0, 0.004, n)),
        },
        index=dates,
    )
    monkeypatch.setattr(portfolio.data_module, "align_closes", lambda *a, **k: closes.copy())
    monkeypatch.setattr(portfolio.data_module, "dataset_notice", lambda: {"label": "test"})
    out = portfolio.optimize(["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE"], frontier_points=20)
    for weights in out["weights"].values():
        assert len(weights) == 3
        assert sum(weights) == pytest.approx(1.0, abs=1e-6)
        assert all(-1e-9 <= w <= 1 + 1e-9 for w in weights)
    vols = [point["volatility"] for point in out["frontier"]]
    returns = [point["target_return"] for point in out["frontier"]]
    assert returns == sorted(returns)
    assert len(out["frontier"]) >= 5
    assert all(v >= 0 for v in vols)
    contributions = out["risk_contributions"]["variance_pct"]
    assert sum(contributions.values()) == pytest.approx(1.0, abs=1e-6)
    matrix = out["inputs"]["correlation"]["matrix"]
    assert all(matrix[i][i] == pytest.approx(1.0) for i in range(3))
