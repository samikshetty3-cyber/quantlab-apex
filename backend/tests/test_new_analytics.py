"""Independent checks for options, simulation, risk, portfolio, volatility, and ML."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from app.core import ml, montecarlo, options, portfolio, risk, volatility


def test_black_scholes_reference_values_and_parity():
    call = options.price(spot=100, strike=100, time_years=1, rate=0.05, volatility=0.2, option_type="call")
    put = options.price(spot=100, strike=100, time_years=1, rate=0.05, volatility=0.2, option_type="put")
    assert call["price"] == pytest.approx(10.4506, abs=1e-4)
    assert put["price"] == pytest.approx(5.5735, abs=1e-4)
    assert call["greeks"]["delta"] == pytest.approx(0.6368, abs=1e-4)
    assert call["greeks"]["gamma"] == pytest.approx(0.018762, abs=1e-5)
    assert call["greeks"]["vega_per_1_00_vol"] == pytest.approx(37.524, abs=1e-3)
    assert call["put_call_parity"]["difference"] == pytest.approx(0.0, abs=1e-10)
    assert call["put_call_parity"]["call_minus_put"] == pytest.approx(
        call["put_call_parity"]["spot_discounted_minus_strike_discounted"], abs=1e-10
    )


def test_implied_volatility_recovers_input_and_rejects_arbitrage():
    target = options.price(spot=120, strike=100, time_years=0.5, rate=0.03, volatility=0.35)["price"]
    recovered = options.implied_volatility(
        target_price=target, spot=120, strike=100, time_years=0.5, rate=0.03, option_type="call"
    )
    assert recovered["implied_volatility"] == pytest.approx(0.35, abs=1e-6)
    with pytest.raises(Exception):
        options.implied_volatility(target_price=1.0, spot=100, strike=50, time_years=1, rate=0.05)


def test_advanced_simulation_reproducible_and_drawdowns_ordered():
    kwargs = dict(method="block_bootstrap", horizon_days=80, simulations=300, seed=12, block_size=10)
    first = montecarlo.simulate_advanced(["QLX-ALPHA"], **kwargs)
    second = montecarlo.simulate_advanced(["QLX-ALPHA"], **kwargs)
    assert first["sample_paths"] == second["sample_paths"]
    assert first["drawdown_distribution"]["percentiles"] == second["drawdown_distribution"]["percentiles"]
    assert 0 <= first["drawdown_distribution"]["worst"] <= 1
    assert first["probabilities"]["prob_drawdown_over_20pct"] <= first["probabilities"]["prob_drawdown_over_10pct"]
    for p in first["percentile_bands"]:
        values = first["percentile_bands"][p]
        assert len(values) == 81
        assert all(v > 0 for v in values)


def test_correlated_simulation_has_sane_correlation_and_memory_limit():
    out = montecarlo.simulate_advanced(
        ["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE"],
        method="correlated_gbm",
        horizon_days=60,
        simulations=200,
        seed=4,
    )
    matrix = np.array(out["correlation"]["matrix"])
    assert matrix.shape == (3, 3)
    assert np.allclose(np.diag(matrix), 1.0)
    assert np.allclose(matrix, matrix.T)
    assert len(out["assets"]) == 3
    with pytest.raises(Exception):
        montecarlo.simulate_advanced(
            ["QLX-ALPHA", "QLX-BRAVO"], method="correlated_gbm", horizon_days=2520, simulations=20000
        )


def test_volatility_range_estimators_match_closed_form():
    dates = pd.bdate_range("2020-01-01", periods=100)
    close = pd.Series(100.0, index=dates)
    frame = pd.DataFrame(
        {"open": 100.0, "high": 110.0, "low": 90.0, "close": 100.0, "volume": 1000}, index=dates
    )
    result = volatility._range_estimators(frame, np.log(close).diff().fillna(0))
    hl = math.log(110 / 90)
    parkinson = hl / (2 * math.sqrt(math.log(2))) * math.sqrt(252)
    garman_klass = math.sqrt(0.5 * hl**2) * math.sqrt(252)
    assert result["available"] is True
    assert result["rows"][0]["parkinson_current"] == pytest.approx(parkinson)
    assert result["rows"][0]["garman_klass_current"] == pytest.approx(garman_klass)


def test_parametric_var_matches_normal_quantile(monkeypatch):
    dates = pd.bdate_range("2018-01-01", periods=500)
    rng = np.random.default_rng(3)
    returns = pd.Series(rng.normal(0.0004, 0.01, 500), index=dates)
    benchmark = pd.Series(rng.normal(0.0003, 0.009, 500), index=dates)
    monkeypatch.setattr(risk.data_module, "load_returns", lambda ticker, *a, **k: returns if "ALPHA" in ticker else benchmark)
    monkeypatch.setattr(risk.data_module, "benchmark_ticker", lambda: "QLX-BENCH")
    monkeypatch.setattr(risk.data_module, "notice_for", lambda *a, **k: {"label": "test"})
    out = risk.analyze("QLX-ALPHA", confidences=(0.95,))
    row = out["parametric_tail_risk"]["rows"][0]
    from scipy.stats import norm

    z = norm.ppf(0.05)
    expected = -(returns.mean() + z * returns.std(ddof=1))
    assert row["var_normal"] == pytest.approx(expected, abs=1e-12)
    assert row["cvar_normal"] > row["var_normal"]
    assert out["rolling_correlation"]["window"] == 63
    assert out["stress_periods"]


def test_portfolio_new_allocations_respect_caps():
    out = portfolio.optimize(
        ["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE", "QLX-DELTA"],
        max_weight=0.4,
        covariance="ledoit_wolf",
        frontier_points=10,
    )
    for key in ("min_variance", "max_sharpe", "risk_parity", "max_diversification", "equal_weight"):
        weights = out["weights"][key]
        assert sum(weights) == pytest.approx(1.0, abs=1e-6)
        assert max(weights) <= 0.4 + 1e-6
    assert out["covariance_estimate"]["shrinkage_intensity"] > 0
    assert set(out["clusters"]) == {"order", "clusters", "merge_rows", "method", "caveat"}
    assert out["out_of_sample"]["available"] is True
    assert len(out["return_sensitivity"]["rows"]) == 5


def test_ml_features_are_causal_and_split_is_purged(monkeypatch):
    from app.core import data as data_module

    closes = data_module.load_prices("QLX-ALPHA")
    full, columns = ml.build_features("QLX-ALPHA")
    original = data_module.load_prices

    monkeypatch.setattr(
        data_module,
        "load_prices",
        lambda ticker, start=None, end=None: original(ticker, start, end).iloc[:-30],
    )
    truncated, _ = ml.build_features("QLX-ALPHA")
    overlap = full.index.intersection(truncated.index)
    assert len(overlap) > 500
    assert np.allclose(full.loc[overlap, columns].to_numpy(), truncated.loc[overlap, columns].to_numpy())

    out = ml.run("QLX-ALPHA", task="return", include_ensemble=False)
    assert out["split"]["train_end"] < out["split"]["test_start"]
    purged_index = full.index.get_loc(pd.Timestamp(out["split"]["test_start"]))
    assert purged_index > 0
    assert out["split"]["purged_rows"] == 1


def test_ml_reproducible_with_fixed_seed():
    first = ml.run("QLX-ALPHA", task="direction", include_ensemble=False, seed=7)
    second = ml.run("QLX-ALPHA", task="direction", include_ensemble=False, seed=7)
    assert first["best_by_cv"] == second["best_by_cv"]
    assert first["models"] == second["models"]
    assert first["permutation_importance"] == second["permutation_importance"]
