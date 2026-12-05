"""Independent numerical audit of the quantitative engines.

Every assertion in this module derives its expected value from a different route
than the code under test:

* closed-form formulas written out in the test,
* finite differences of the pricing function itself,
* NumPy/SciPy primitives called directly,
* statsmodels OLS fitted on the same design matrix,
* hand-constructed OHLC paths with an analytically known volatility.

No expected number here is copied from the implementation's own output, so a
consistent sign error, annualization factor, or off-by-one lag cannot pass.
Where a check is statistical rather than exact, the tolerance and the reason are
stated in the test.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import statsmodels.api as sm
from scipy import stats

from app.core import backtest, data as data_module, factors, longrun, ml, montecarlo
from app.core import metrics, multiasset, options, portfolio, risk, validation, volatility
from app.core.errors import DataError, InsufficientDataError

# The long-run snapshot is not redistributed (see docs/DATA_LICENSES.md).
requires_long_run_snapshot = pytest.mark.skipif(
    not (Path(__file__).resolve().parents[1] / "data" / "real" / "sp500_monthly.csv").exists(),
    reason="long-run snapshot not built; run backend/scripts/fetch_shiller_data.py",
)

TICKER = "QLX-ALPHA"
BENCH = "QLX-BENCH"


def _handmade_returns() -> pd.Series:
    values = [0.010, -0.005, 0.002, -0.030, 0.015, 0.000, 0.007, -0.012, 0.004, 0.020]
    index = pd.bdate_range("2021-01-04", periods=len(values))
    return pd.Series(values, index=index)


# ---------------------------------------------------------------------------
# Performance and risk metrics
# ---------------------------------------------------------------------------


def test_annualization_matches_closed_form():
    r = _handmade_returns()
    expected_vol = r.std(ddof=1) * math.sqrt(252)
    expected_cagr = (1.0 + r).prod() ** (252 / len(r)) - 1.0
    expected_sharpe = (r - 0.03 / 252).mean() / (r - 0.03 / 252).std(ddof=1) * math.sqrt(252)
    assert metrics.annualized_volatility(r) == pytest.approx(expected_vol, rel=1e-12)
    assert metrics.annualized_return(r) == pytest.approx(expected_cagr, rel=1e-12)
    assert metrics.sharpe_ratio(r, 0.03) == pytest.approx(expected_sharpe, rel=1e-12)


def test_sortino_uses_downside_second_moment():
    r = _handmade_returns()
    rf_daily = 0.02 / 252
    downside = np.minimum(r.to_numpy() - rf_daily, 0.0)
    denominator = math.sqrt(np.mean(downside**2) * 252)
    expected = (r.mean() - rf_daily) * 252 / denominator
    assert metrics.downside_deviation(r, 0.02) == pytest.approx(denominator, rel=1e-12)
    assert metrics.sortino_ratio(r, 0.02) == pytest.approx(expected, rel=1e-12)


def test_drawdown_on_known_path():
    equity = pd.Series([100.0, 120.0, 60.0, 150.0, 90.0], index=pd.bdate_range("2021-01-04", periods=5))
    assert metrics.max_drawdown(equity) == pytest.approx(0.5)
    details = metrics.max_drawdown_details(equity)
    assert details["peak_date"] == "2021-01-05"
    assert details["trough_date"] == "2021-01-06"
    assert details["recovery_date"] == "2021-01-07"
    assert details["duration_days"] == 2


def test_drawdown_details_non_datetime_index_uses_positions():
    equity = pd.Series([1.0, 2.0, 1.0, 3.0], index=["a", "b", "c", "d"])
    details = metrics.max_drawdown_details(equity)
    assert details["peak_date"] == "b"
    assert details["trough_date"] == "c"
    assert details["recovery_date"] == "d"
    assert details["duration_days"] == 2


def test_historical_var_and_cvar_are_positive_loss_magnitudes():
    r = pd.Series(np.linspace(-0.05, 0.05, 201))
    for confidence in (0.90, 0.95, 0.99):
        quantile = float(np.quantile(r, 1 - confidence))
        tail = r[r <= quantile]
        assert metrics.historical_var(r, confidence) == pytest.approx(max(-quantile, 0.0), rel=1e-12)
        assert metrics.historical_cvar(r, confidence) == pytest.approx(max(-tail.mean(), 0.0), rel=1e-12)


def test_beta_and_alpha_match_statsmodels_ols():
    rng = np.random.default_rng(7)
    benchmark = pd.Series(rng.normal(0.0004, 0.01, 600), index=pd.bdate_range("2018-01-01", periods=600))
    noise = pd.Series(rng.normal(0, 0.004, 600), index=benchmark.index)
    returns = 0.0002 + 1.25 * benchmark + noise
    design = sm.add_constant((benchmark - 0.02 / 252).to_numpy())
    fit = sm.OLS((returns - 0.02 / 252).to_numpy(), design).fit()
    assert metrics.beta(returns, benchmark) == pytest.approx(fit.params[1], rel=1e-10)
    assert metrics.alpha_annualized(returns, benchmark, 0.02) == pytest.approx(fit.params[0] * 252, rel=1e-10)


def test_tracking_error_and_information_ratio_definition():
    rng = np.random.default_rng(11)
    benchmark = pd.Series(rng.normal(0.0, 0.01, 400), index=pd.bdate_range("2019-01-01", periods=400))
    returns = benchmark + pd.Series(rng.normal(0.0002, 0.002, 400), index=benchmark.index)
    active = returns - benchmark
    expected_te = active.std(ddof=1) * math.sqrt(252)
    assert metrics.tracking_error(returns, benchmark) == pytest.approx(expected_te, rel=1e-12)
    assert metrics.information_ratio(returns, benchmark) == pytest.approx(
        active.mean() * 252 / expected_te, rel=1e-12
    )


def test_summary_omits_non_finite_values():
    r = pd.Series([0.0] * 10, index=pd.bdate_range("2020-01-01", periods=10))
    summary = metrics.summarize_returns(r)
    assert summary["sharpe_ratio"] == 0.0
    assert summary["annualized_volatility"] == 0.0
    assert all(v is None or isinstance(v, (int, float, str, dict)) for v in summary.values())


# ---------------------------------------------------------------------------
# Black-Scholes: published reference values, finite-difference Greeks, parity
# ---------------------------------------------------------------------------


def test_black_scholes_matches_published_reference_value():
    # S=K=100, T=1, r=5%, sigma=20%, no dividend. d1=0.35, d2=0.15.
    d1 = (math.log(1.0) + (0.05 + 0.5 * 0.2**2)) / 0.2
    d2 = d1 - 0.2
    call = 100 * stats.norm.cdf(d1) - 100 * math.exp(-0.05) * stats.norm.cdf(d2)
    put = 100 * math.exp(-0.05) * stats.norm.cdf(-d2) - 100 * stats.norm.cdf(-d1)
    payload = options.price(spot=100, strike=100, time_years=1.0, rate=0.05, volatility=0.20)
    assert payload["price"] == pytest.approx(call, abs=1e-10)
    assert payload["price"] == pytest.approx(10.450583572185565, abs=1e-9)
    put_payload = options.price(spot=100, strike=100, time_years=1.0, rate=0.05, volatility=0.20, option_type="put")
    assert put_payload["price"] == pytest.approx(put, abs=1e-10)
    assert put_payload["price"] == pytest.approx(5.573526022256971, abs=1e-9)
    assert payload["d1"] == pytest.approx(d1, abs=1e-12)
    assert payload["d2"] == pytest.approx(d2, abs=1e-12)


def test_greeks_match_finite_differences():
    base = dict(spot=100.0, strike=105.0, time_years=0.75, rate=0.03, volatility=0.25, dividend_yield=0.01)
    call = options.price(**base)
    h = 1e-4

    def p(**overrides):
        return options.price(**{**base, **overrides})["price"]

    delta = (p(spot=base["spot"] + h) - p(spot=base["spot"] - h)) / (2 * h)
    gamma = (p(spot=base["spot"] + h) - 2 * p() + p(spot=base["spot"] - h)) / h**2
    vega = (p(volatility=base["volatility"] + 1e-5) - p(volatility=base["volatility"] - 1e-5)) / (2e-5)
    theta = -(p(time_years=base["time_years"] + 1e-5) - p(time_years=base["time_years"] - 1e-5)) / (2e-5)
    rho = (p(rate=base["rate"] + 1e-5) - p(rate=base["rate"] - 1e-5)) / (2e-5)

    assert call["greeks"]["delta"] == pytest.approx(delta, rel=1e-6)
    assert call["greeks"]["gamma"] == pytest.approx(gamma, rel=1e-4)
    assert call["greeks"]["vega_per_1_00_vol"] == pytest.approx(vega, rel=1e-6)
    assert call["greeks"]["theta_per_year"] == pytest.approx(theta, rel=1e-5)
    assert call["greeks"]["rho_per_1_00_rate"] == pytest.approx(rho, rel=1e-6)
    assert call["greeks"]["vega_per_1_percentage_point"] == pytest.approx(vega / 100.0, rel=1e-6)


def test_put_call_parity_holds_for_a_grid_of_inputs():
    for spot in (50, 100, 150):
        for strike in (80, 100, 120):
            for vol in (0.1, 0.35):
                call = options.price(spot=spot, strike=strike, time_years=1.5, rate=0.04, volatility=vol,
                                     dividend_yield=0.02, option_type="call")
                put = options.price(spot=spot, strike=strike, time_years=1.5, rate=0.04, volatility=vol,
                                    dividend_yield=0.02, option_type="put")
                lhs = call["price"] - put["price"]
                rhs = spot * math.exp(-0.02 * 1.5) - strike * math.exp(-0.04 * 1.5)
                assert lhs == pytest.approx(rhs, abs=1e-10)


def test_implied_volatility_round_trip_and_bounds():
    for vol in (0.05, 0.2, 0.6, 1.2):
        for kind in ("call", "put"):
            priced = options.price(spot=100, strike=95, time_years=0.5, rate=0.02, volatility=vol,
                                   dividend_yield=0.01, option_type=kind)
            solved = options.implied_volatility(
                target_price=priced["price"], spot=100, strike=95, time_years=0.5, rate=0.02,
                dividend_yield=0.01, option_type=kind,
            )
            assert solved["implied_volatility"] == pytest.approx(vol, abs=5e-5)
            assert solved["repriced_value"] == pytest.approx(priced["price"], abs=1e-6)
    lower_bound = max(0.0, 100 * math.exp(-0.01 * 0.5) - 90)
    with pytest.raises(DataError):
        options.implied_volatility(
            target_price=lower_bound - 1.0, spot=100, strike=90, time_years=0.5, rate=0.02,
            dividend_yield=0.01, option_type="call",
        )
    with pytest.raises(DataError):
        options.implied_volatility(target_price=10_000, spot=100, strike=90, time_years=0.5, rate=0.02)


def test_option_input_validation():
    with pytest.raises(DataError):
        options.price(spot=0, strike=100, time_years=1, rate=0.01, volatility=0.2)
    with pytest.raises(DataError):
        options.price(spot=100, strike=100, time_years=1, rate=0.01, volatility=0.2, option_type="straddle")


# ---------------------------------------------------------------------------
# Monte Carlo: analytic median and mean of GBM, plus reproducibility
# ---------------------------------------------------------------------------


def test_gbm_median_matches_analytic_formula():
    result = montecarlo.simulate(TICKER, horizon_days=252, simulations=4000, seed=1234, mu=0.08, sigma=0.20,
                                 initial_value=100.0)
    years = 252 / 252
    analytic_median = 100.0 * math.exp((0.08 - 0.5 * 0.20**2) * years)
    analytic_mean = 100.0 * math.exp(0.08 * years)
    # Monte Carlo error: 4,000 terminal draws, ~20% annual volatility.
    assert result["terminal"]["median"] == pytest.approx(analytic_median, rel=0.03)
    assert result["terminal"]["mean"] == pytest.approx(analytic_mean, rel=0.04)
    assert result["sample_paths"][0][0] == pytest.approx(100.0)
    ordered = [result["terminal"]["percentiles"][str(p)] for p in (5, 25, 50, 75, 95)]
    assert ordered == sorted(ordered)


def test_gbm_is_deterministic_for_a_seed_and_changes_across_seeds():
    first = montecarlo.simulate(TICKER, horizon_days=60, simulations=500, seed=99)
    second = montecarlo.simulate(TICKER, horizon_days=60, simulations=500, seed=99)
    third = montecarlo.simulate(TICKER, horizon_days=60, simulations=500, seed=100)
    assert first["terminal"] == second["terminal"]
    assert first["terminal"]["median"] != third["terminal"]["median"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"horizon_days": 0},
        {"simulations": 5},
        {"seed": -1},
        {"mu": 2.0},
        {"sigma": 0.0},
        {"percentiles": (95, 5)},
        {"initial_value": 0.0},
    ],
)
def test_gbm_rejects_invalid_parameters(kwargs):
    with pytest.raises(DataError):
        montecarlo.simulate(TICKER, **kwargs)


def test_historical_bootstrap_preserves_start_and_reproducibility():
    first = montecarlo.simulate_advanced([TICKER], method="historical", horizon_days=40, simulations=300, seed=5)
    second = montecarlo.simulate_advanced([TICKER], method="historical", horizon_days=40, simulations=300, seed=5)
    assert first["terminal"] == second["terminal"]
    assert all(path[0] == pytest.approx(first["initial_value"]) for path in first["sample_paths"])
    assert first["probabilities"]["prob_drawdown_over_10pct"] >= 0.0
    assert first["drawdown_distribution"]["median"] <= first["drawdown_distribution"]["worst"] + 1e-12


def test_correlated_gbm_requires_multiple_assets_and_validates_sizes():
    result = montecarlo.simulate_advanced(
        [TICKER, "QLX-BRAVO"], method="correlated_gbm", horizon_days=30, simulations=200, seed=3
    )
    assert result["method"] == "correlated_gbm"
    assert len(result["assets"]) == 2
    matrix = np.asarray(result["correlation"]["matrix"])
    assert np.allclose(matrix, matrix.T)
    assert np.allclose(np.diag(matrix), 1.0)
    with pytest.raises(DataError):
        montecarlo.simulate_advanced([TICKER], method="correlated_gbm", horizon_days=30, simulations=10)
    with pytest.raises(DataError):
        montecarlo.simulate_advanced([TICKER], method="block_bootstrap", horizon_days=30, simulations=10, block_size=1)
    with pytest.raises(DataError):
        montecarlo.simulate_advanced([TICKER], method="nonsense", horizon_days=30, simulations=10)
    with pytest.raises(DataError):
        montecarlo.simulate_advanced([TICKER], method="gbm", horizon_days=2520, simulations=20000)
    with pytest.raises(DataError):
        montecarlo.simulate_advanced([TICKER], method="gbm", horizon_days=30, simulations=10, percentiles=(90, 10))


# ---------------------------------------------------------------------------
# Volatility estimators against hand-built OHLC paths
# ---------------------------------------------------------------------------


def test_rolling_volatility_is_sample_std_times_sqrt_252():
    close = data_module.load_close(TICKER)
    log_returns = np.log(close).diff().dropna()
    window = 21
    expected = log_returns.iloc[-window:].std(ddof=1) * math.sqrt(252)
    assert volatility._rolling_vol(log_returns, window).dropna().iloc[-1] == pytest.approx(expected, rel=1e-12)


def test_ewma_variance_recursion_matches_manual_loop():
    close = data_module.load_close(TICKER, start="2015-01-01", end="2018-12-31")
    log_returns = np.log(close).diff().dropna()
    decay = 0.94
    alpha = 1 - decay
    values = log_returns.to_numpy()
    manual = np.empty(len(values))
    manual[0] = values[0] ** 2
    for i in range(1, len(values)):
        manual[i] = alpha * values[i] ** 2 + decay * manual[i - 1]
    expected = np.sqrt(manual) * math.sqrt(252)
    actual = volatility._ewma_vol(log_returns, decay).to_numpy()
    # pandas masks the first 19 observations (min_periods) but uses the same recursion.
    np.testing.assert_allclose(actual[19:], expected[19:], rtol=1e-10)


def _synthetic_ohlc(rows: int, log_range: float) -> tuple[pd.DataFrame, pd.Series]:
    index = pd.bdate_range("2015-01-01", periods=rows)
    high = 100.0 * math.exp(log_range)
    low = 100.0 * math.exp(-log_range)
    frame = pd.DataFrame(
        {"open": 100.0, "high": high, "low": low, "close": 100.0, "volume": 1_000.0}, index=index
    )
    log_returns = pd.Series(0.0, index=index)
    return frame, log_returns


def test_parkinson_and_garman_klass_on_constant_range_path():
    log_range = 0.02
    frame, log_returns = _synthetic_ohlc(300, log_range)
    payload = volatility._range_estimators(frame, log_returns)
    assert payload["available"] is True
    # ln(H/L) = 2*log_range for every day, so the estimator is analytic.
    daily_variance = (2 * log_range) ** 2 / (4 * math.log(2))
    expected_parkinson = math.sqrt(daily_variance) * math.sqrt(252)
    row = next(item for item in payload["rows"] if item["window"] == 21)
    assert row["parkinson_current"] == pytest.approx(expected_parkinson, rel=1e-12)
    assert row["parkinson_mean"] == pytest.approx(expected_parkinson, rel=1e-12)
    # With close == open the Garman-Klass correction term is exactly zero.
    expected_gk = math.sqrt(0.5 * (2 * log_range) ** 2) * math.sqrt(252)
    assert row["garman_klass_current"] == pytest.approx(expected_gk, rel=1e-12)
    assert row["close_to_close_current"] == 0.0


def test_range_estimators_degrade_gracefully_without_ohlc():
    frame = pd.DataFrame({"close": [100.0, 101.0]}, index=pd.bdate_range("2020-01-01", periods=2))
    payload = volatility._range_estimators(frame, pd.Series([0.0, 0.01]))
    assert payload["available"] is False
    assert "OHLC" in payload["reason"]


def test_regime_terciles_are_relative_and_exhaustive():
    close = data_module.load_close(TICKER)
    log_returns = np.log(close).diff().dropna()
    vol63 = volatility._rolling_vol(log_returns, 63)
    payload = volatility._regime_table(vol63, log_returns)
    assert payload["available"] is True
    assert payload["thresholds"]["low_upper"] < payload["thresholds"]["mid_upper"]
    assert sum(row["share"] for row in payload["rows"]) == pytest.approx(1.0, rel=1e-9)
    # Every labelled regime must be consistent with the stated thresholds.
    for row in payload["rows"]:
        if row["regime"] == "low":
            assert row["average_annualized_vol"] <= payload["thresholds"]["low_upper"] * 1.5
        if row["regime"] == "high":
            assert row["average_annualized_vol"] >= payload["thresholds"]["low_upper"]


def test_autocorrelation_reports_reason_when_sample_too_short():
    short = pd.Series(np.random.default_rng(0).normal(0, 0.01, 50))
    payload = volatility._autocorrelation(short)
    assert payload["available"] is False
    assert "80" in payload["reason"]


# ---------------------------------------------------------------------------
# Risk engine: re-derive parametric tails and capture ratios
# ---------------------------------------------------------------------------


def test_parametric_var_and_cvar_match_normal_formulas():
    payload = risk.analyze(TICKER, benchmark=BENCH, risk_free=0.02)
    returns = data_module.load_returns(TICKER)
    bench = data_module.load_returns(BENCH)
    joined = pd.concat([returns, bench], axis=1, join="inner").dropna()
    r = joined.iloc[:, 0]
    mu, sigma = float(r.mean()), float(r.std(ddof=1))
    for row in payload["parametric_tail_risk"]["rows"]:
        confidence = row["confidence"]
        z = stats.norm.ppf(1 - confidence)
        expected_var = max(0.0, -(mu + z * sigma))
        expected_cvar = max(0.0, -mu + sigma * stats.norm.pdf(z) / (1 - confidence))
        assert row["var_normal"] == pytest.approx(expected_var, rel=1e-10)
        assert row["cvar_normal"] == pytest.approx(expected_cvar, rel=1e-10)
        assert row["ten_day_var_normal"] == pytest.approx(expected_var * math.sqrt(10), rel=1e-10)


def test_capture_ratio_matches_geometric_definition():
    rng = np.random.default_rng(5)
    bench = pd.Series(rng.normal(0.0003, 0.01, 500), index=pd.bdate_range("2019-01-01", periods=500))
    returns = 0.0002 + 0.8 * bench + pd.Series(rng.normal(0, 0.002, 500), index=bench.index)
    mask = bench > 0
    expected = ((1 + returns[mask]).prod() ** (1 / mask.sum()) - 1) / (
        (1 + bench[mask]).prod() ** (1 / mask.sum()) - 1
    )
    assert risk._capture(returns, bench, upside=True) == pytest.approx(expected, rel=1e-12)


# ---------------------------------------------------------------------------
# Portfolio optimiser versus closed-form solutions
# ---------------------------------------------------------------------------


def test_min_variance_optimiser_matches_two_asset_closed_form():
    cov = np.array([[0.04, 0.012], [0.012, 0.09]])
    sigma1, sigma2, rho = math.sqrt(cov[0, 0]), math.sqrt(cov[1, 1]), cov[0, 1] / math.sqrt(cov[0, 0] * cov[1, 1])
    numerator = sigma2**2 - rho * sigma1 * sigma2
    denominator = sigma1**2 + sigma2**2 - 2 * rho * sigma1 * sigma2
    expected_w1 = numerator / denominator
    weights = portfolio._solve(lambda w: float(w @ cov @ w), 2)
    assert weights[0] == pytest.approx(expected_w1, abs=1e-6)
    assert weights.sum() == pytest.approx(1.0, abs=1e-9)


def test_risk_parity_equalizes_risk_contributions():
    cov = np.diag([0.04, 0.16])
    weights = portfolio._risk_parity(cov, 1.0)
    assert weights == pytest.approx(np.array([2 / 3, 1 / 3]), abs=1e-4)
    pct, vol_contrib = portfolio._risk_contributions(weights, cov)
    assert pct[0] == pytest.approx(0.5, abs=1e-5)
    assert pct[1] == pytest.approx(0.5, abs=1e-5)
    assert sum(vol_contrib) == pytest.approx(math.sqrt(weights @ cov @ weights), rel=1e-9)


def test_max_diversification_ratio_is_at_least_one_and_weights_respect_caps():
    cov = np.array([[0.05, 0.005, 0.0], [0.005, 0.02, 0.0], [0.0, 0.0, 0.01]])
    for cap in (1.0, 0.5):
        weights = portfolio._solve(lambda w: -float(w @ np.sqrt(np.diag(cov))) / math.sqrt(w @ cov @ w), 3, max_weight=cap)
        assert weights.sum() == pytest.approx(1.0, abs=1e-9)
        assert weights.max() <= cap + 1e-6
        ratio = float((weights * np.sqrt(np.diag(cov))).sum() / math.sqrt(weights @ cov @ weights))
        assert ratio >= 1.0 - 1e-9


def test_covariance_estimators_are_positive_semidefinite():
    returns = data_module.align_closes([TICKER, "QLX-BRAVO", "QLX-CHARLIE"]).pct_change().dropna()
    for method in ("sample", "ledoit_wolf"):
        cov, detail = portfolio._covariance(returns, method)
        assert np.all(np.linalg.eigvalsh(cov) > 0)
        assert detail["method"]
    with pytest.raises(DataError):
        portfolio._covariance(returns, "oracle")


def test_portfolio_rejects_infeasible_cap():
    with pytest.raises(DataError):
        portfolio._solve(lambda w: float(w @ np.eye(len(w)) @ w), 3, max_weight=0.2)


# ---------------------------------------------------------------------------
# Factor construction: no same-day information in the momentum sort
# ---------------------------------------------------------------------------


def test_factor_regression_matches_independent_ols():
    factors_frame, context = factors.build_factors(risk_free=0.0)
    returns = data_module.load_returns(TICKER)
    joined = pd.concat([returns.rename("y"), factors_frame["MKT"]], axis=1, join="inner").dropna()
    fit = sm.OLS(joined["y"].to_numpy(), sm.add_constant(joined["MKT"].to_numpy())).fit()
    payload = factors.regress(TICKER, risk_free=0.0, factors_requested=["MKT"])
    loading = next(row for row in payload["loadings"] if row["factor"] == "MKT")
    intercept = next(row for row in payload["loadings"] if row["factor"] == "const")
    assert loading["coefficient"] == pytest.approx(fit.params[1], rel=1e-8)
    assert intercept["coefficient"] == pytest.approx(fit.params[0], rel=1e-8)
    assert payload["fit"]["r_squared"] == pytest.approx(fit.rsquared, rel=1e-8)


def test_momentum_factor_uses_lagged_ranking():
    close = data_module.align_closes(
        [a["ticker"] for a in data_module.demo_metadata()["assets"] if a["sector"] != "Index"]
    )
    returns = close.pct_change()
    scores = close.pct_change(126).shift(1)
    factors_frame, context = factors.build_factors(risk_free=0.0, momentum_lookback=126)
    date = factors_frame.index[500]
    row = scores.loc[date].dropna()
    ranked = row.sort_values(ascending=False)
    n_long = max(1, len(ranked) // 2)
    winners = set(str(t).upper() for t in ranked.index[:n_long])
    losers = set(str(t).upper() for t in ranked.index[-n_long:])
    weights = {str(c).upper(): 0.0 for c in close.columns}
    for ticker in winners:
        weights[ticker] += 1.0 / len(winners)
    for ticker in losers:
        weights[ticker] -= 1.0 / len(losers)
    expected = sum(weights[t] * returns.loc[date, t] for t in weights)
    assert factors_frame.loc[date, "MOM"] == pytest.approx(expected, rel=1e-10)


# ---------------------------------------------------------------------------
# Machine learning: causality of features, purge, and CV-only selection
# ---------------------------------------------------------------------------


def test_feature_construction_uses_only_past_information():
    features, columns = ml.build_features(TICKER)
    close = data_module.load_prices(TICKER)["close"]
    date = features.index[700]
    position = close.index.get_loc(date)
    expected_momentum_5 = close.iloc[position] / close.iloc[position - 5] - 1.0
    expected_target = close.iloc[position + 1] / close.iloc[position] - 1.0
    assert features.loc[date, "momentum_5"] == pytest.approx(expected_momentum_5, rel=1e-12)
    assert features.loc[date, "target_return"] == pytest.approx(expected_target, rel=1e-12)
    # A lag-1 feature must contain yesterday's return and must never contain the
    # return realized on the feature date itself (that would be same-day leakage).
    same_day_return = close.iloc[position] / close.iloc[position - 1] - 1.0
    previous_day_return = close.iloc[position - 1] / close.iloc[position - 2] - 1.0
    assert features.loc[date, "return_lag_1"] == pytest.approx(previous_day_return, rel=1e-12)
    assert features.loc[date, "return_lag_1"] != pytest.approx(same_day_return, rel=1e-9)
    assert not features[columns].isna().any().any()


def test_ml_split_purges_the_overlapping_training_row_and_selects_by_cv():
    features, _ = ml.build_features(TICKER)
    payload = ml.run(TICKER, task="direction", include_ensemble=False, seed=7)
    split = payload["split"]
    expected_split = int(len(features) * 0.7)
    assert split["train_rows"] == expected_split - 1
    assert split["test_rows"] == len(features) - expected_split
    assert split["train_end"] < split["test_start"]
    best = max(payload["models"], key=lambda row: row["cv_mean"])
    assert payload["best_by_cv"] == best["model"]
    assert payload["baseline"]["model"] == "majority_baseline"


def test_ml_result_is_reproducible_for_a_seed():
    first = ml.run(TICKER, task="return", include_ensemble=False, seed=13)
    second = ml.run(TICKER, task="return", include_ensemble=False, seed=13)
    assert first["best_by_cv"] == second["best_by_cv"]
    assert [row["test_metrics"]["rmse"] for row in first["models"]] == [
        row["test_metrics"]["rmse"] for row in second["models"]
    ]


def test_feature_audit_reports_alignment():
    payload = ml.feature_audit(TICKER)
    assert payload["target_alignment"].startswith("feature_t predicts")
    assert len(payload["sample"]) == 5
    assert payload["rows"] > 500


# ---------------------------------------------------------------------------
# Backtesting: lag convention, cost accounting, and trade reconstruction
# ---------------------------------------------------------------------------


def test_signal_is_shifted_one_bar():
    close = data_module.load_close(TICKER, start="2018-01-01", end="2020-12-31")
    cfg = backtest.BacktestConfig(strategy="ma_crossover", fast_window=10, slow_window=40, cost_bps=0.0)
    result = backtest.run_backtest(TICKER, start="2018-01-01", end="2020-12-31", cfg=cfg)
    fast = close.rolling(10, min_periods=10).mean()
    slow = close.rolling(40, min_periods=40).mean()
    raw = (fast > slow).astype(float).where(slow.notna(), 0.0)
    expected = raw.shift(1).fillna(0.0)
    np.testing.assert_allclose(result.payload["position"], expected.to_numpy(), atol=1e-12)


def test_costs_reduce_returns_by_exactly_turnover_times_rate():
    cfg_free = backtest.BacktestConfig(strategy="momentum", lookback=60, cost_bps=0.0)
    cfg_cost = backtest.BacktestConfig(strategy="momentum", lookback=60, cost_bps=25.0)
    free = backtest.run_backtest(TICKER, cfg=cfg_free)
    costly = backtest.run_backtest(TICKER, cfg=cfg_cost)
    position = np.asarray(free.payload["position"])
    turnover = np.abs(np.diff(position, prepend=position[0]))
    # The cost-free run isolates gross exposure; the costly run must differ by
    # exactly turnover x 25bp, which is the engine's own stated cost rule.
    expected_net = free.returns.to_numpy() - turnover * 0.0025
    assert np.sum(costly.returns.to_numpy()) == pytest.approx(np.sum(expected_net), abs=1e-9)
    assert set(np.unique(position)).issubset({0.0, 1.0})
    assert costly.payload["turnover"]["total"] == pytest.approx(float(turnover.sum()), rel=1e-9)
    assert costly.payload["cost_drag_annualized"] > 0


def test_trade_log_matches_positions():
    cfg = backtest.BacktestConfig(strategy="ma_crossover", fast_window=5, slow_window=30, cost_bps=10.0)
    result = backtest.run_backtest(TICKER, start="2016-01-01", end="2020-12-31", cfg=cfg)
    trades = result.payload["trades"]
    position = np.asarray(result.payload["position"])
    closed = sum(1 for trade in trades if not trade.get("open"))
    assert len(trades) == result.payload["num_trades"] or result.payload["trades_truncated"] > 0
    transitions = int(np.sum(np.abs(np.diff(position)) > 0))
    assert transitions >= 2 * closed
    for trade in trades:
        assert trade["entry_price"] > 0 and trade["exit_price"] > 0
        assert trade["holding_days"] >= 0


def test_buy_hold_matches_asset_returns_without_costs():
    cfg = backtest.BacktestConfig(strategy="buy_hold", cost_bps=0.0)
    result = backtest.run_backtest(TICKER, cfg=cfg)
    close = data_module.load_close(TICKER)
    expected = close.pct_change().fillna(0.0)
    assert np.allclose(result.returns.to_numpy(), expected.to_numpy(), atol=1e-12)


def test_backtest_configuration_validation():
    for kwargs in (
        {"strategy": "nope"},
        {"cost_bps": -1},
        {"ma_crossover": None} if False else {"fast_window": 200, "slow_window": 100},
        {"strategy": "momentum", "lookback": 1},
        {"strategy": "mean_reversion", "ma_window": 3},
        {"risk_free": 1.0},
    ):
        with pytest.raises(DataError):
            backtest.BacktestConfig(**kwargs).validate(500)


# ---------------------------------------------------------------------------
# Validation engine: bootstrap and deflated Sharpe definitions
# ---------------------------------------------------------------------------


def test_block_bootstrap_is_reproducible_and_ordered():
    returns = data_module.load_returns(TICKER)
    first = validation.block_bootstrap(returns, simulations=200, block_size=20, seed=11)
    second = validation.block_bootstrap(returns, simulations=200, block_size=20, seed=11)
    assert first["intervals"] == second["intervals"]
    for interval in first["intervals"].values():
        assert interval["low"] <= interval["median"] <= interval["high"]
    assert 0.0 <= first["probability_sharpe_below_zero"] <= 1.0


def test_deflated_sharpe_is_not_larger_than_probabilistic_sharpe():
    returns = data_module.load_returns(TICKER)
    one = validation.deflated_sharpe(returns, trial_sharpes=[0.5])
    many = validation.deflated_sharpe(returns, trial_sharpes=[0.4, 0.6, 0.8, 1.0, 0.2])
    assert one["expected_max_daily_sharpe_under_null"] == 0.0
    assert many["expected_max_daily_sharpe_under_null"] > 0
    assert many["deflated_sharpe_ratio"] <= many["probabilistic_sharpe_ratio"] + 1e-12
    assert 0.0 <= many["deflated_sharpe_ratio"] <= 1.0


def test_validation_rejects_bad_parameters():
    with pytest.raises(DataError):
        validation._grid("unknown", [5], [50], [21], [20])
    with pytest.raises(DataError):
        validation._grid("ma_crossover", [100], [50], [21], [20])
    with pytest.raises(DataError):
        validation.block_bootstrap(pd.Series([0.01] * 10))
    with pytest.raises(DataError):
        validation.block_bootstrap(pd.Series(np.linspace(-0.01, 0.01, 100)), simulations=5)
    with pytest.raises(DataError):
        validation.deflated_sharpe(pd.Series([0.0] * 100))


# ---------------------------------------------------------------------------
# Multi-asset accounting
# ---------------------------------------------------------------------------


def test_weight_capping_redistributes_and_sums_to_one():
    capped = multiasset._cap(np.array([0.8, 0.1, 0.1]), 0.5)
    assert capped.sum() == pytest.approx(1.0, abs=1e-12)
    assert capped.max() <= 0.5 + 1e-9
    assert multiasset._cap(np.zeros(3), 1.0) == pytest.approx(np.full(3, 1 / 3))


def test_multiasset_risk_parity_and_diversification_on_diagonal_covariance():
    cov = np.diag([0.04, 0.16])
    rp = multiasset.risk_parity_weights(cov)
    assert rp == pytest.approx([2 / 3, 1 / 3], abs=1e-3)
    md = multiasset.max_diversification_weights(cov)
    assert md.sum() == pytest.approx(1.0, abs=1e-8)
    assert md[0] > md[1]


def test_multiasset_target_weights_edges():
    closes = data_module.align_closes([TICKER, "QLX-BRAVO"]).tail(400)
    weights, cash = multiasset.target_weights(closes, "equal", max_weight=0.6)
    assert weights.sum() == pytest.approx(1.0, abs=1e-9)
    assert weights.max() <= 0.6 + 1e-9
    decreasing = pd.DataFrame(
        {"A": np.linspace(100, 50, 80), "B": np.linspace(100, 40, 80)},
        index=pd.bdate_range("2020-01-01", periods=80),
    )
    momentum_weights, momentum_cash = multiasset.target_weights(decreasing, "momentum")
    assert momentum_weights.sum() == 0.0
    assert momentum_cash == 1.0
    with pytest.raises(DataError):
        multiasset.target_weights(decreasing.head(30), "inverse_vol")
    with pytest.raises(DataError):
        multiasset.target_weights(closes, "not_a_mode")


def test_multiasset_simulation_accounts_for_costs():
    free = multiasset.simulate([TICKER, "QLX-BRAVO"], mode="equal", rebalance_days=126, lookback=126,
                               cost_bps=0.0, initial_capital=1_000_000.0)
    costly = multiasset.simulate([TICKER, "QLX-BRAVO"], mode="equal", rebalance_days=126, lookback=126,
                                 cost_bps=50.0, initial_capital=1_000_000.0)
    assert free["equity"]["strategy"][0] == pytest.approx(1_000_000.0, rel=1e-9)
    assert costly["equity"]["strategy"][0] < free["equity"]["strategy"][0]
    assert costly["total_cost"] > free["total_cost"]
    assert free["total_cost"] == 0.0
    for row in free["weights_history"]:
        assert sum(row["weights"].values()) + row["cash_weight"] == pytest.approx(1.0, abs=1e-9)
        assert row["cost"] >= 0.0
    assert free["window"]["rebalances"] == len(free["weights_history"])

    delayed = multiasset.simulate([TICKER, "QLX-BRAVO"], mode="equal", execution_delay=0, rebalance_days=63)
    assert delayed["parameters"]["execution_delay_bars"] == 0
    assert delayed["weights_history"][0]["decision_date"] == delayed["weights_history"][0]["execution_date"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"tickers": [TICKER]},
        {"tickers": [TICKER] * 11},
        {"rebalance_days": 4},
        {"lookback": 5},
        {"execution_delay": 2},
        {"max_weight": 0.05},
        {"cost_bps": 900},
        {"initial_capital": 0},
    ],
)
def test_multiasset_validation(kwargs):
    params = {"tickers": [TICKER, "QLX-BRAVO"], **kwargs}
    if kwargs.get("tickers") == [TICKER] * 11:
        params["tickers"] = [f"QLX-{i}" for i in range(11)]
    with pytest.raises(DataError):
        multiasset.simulate(**params)


# ---------------------------------------------------------------------------
# Dataset registry and long-run series
# ---------------------------------------------------------------------------


@requires_long_run_snapshot
def test_long_run_series_recomputes_independently():
    frame = longrun.load_series()
    returns = np.log(frame["real_total_return_price"]).diff().dropna().to_numpy()
    expected_vol = returns.std(ddof=1) * math.sqrt(12)
    payload = longrun.analyze(window_months=60)
    assert payload["dataset"]["is_synthetic"] is False
    assert payload["dataset"]["annualization"] == 12
    assert payload["summary"]["annualized_volatility"] == pytest.approx(expected_vol, rel=1e-9)
    assert payload["dataset"]["months"] == len(frame)
    assert payload["dataset"]["months"] - 1 == len(returns)
    assert payload["summary"]["annualized_geometric_return"] == pytest.approx(
        math.exp(returns.mean() * 12) - 1.0, rel=1e-9
    )
    assert payload["series"]["rolling_long_window_months"] == 60
    # The last rolling value must equal a direct trailing-window calculation.
    trailing = returns[-60:]
    assert payload["summary"]["current_rolling_volatility"] == pytest.approx(
        trailing.std(ddof=1) * math.sqrt(12), rel=1e-9
    )


@requires_long_run_snapshot
def test_long_run_bootstrap_and_decades_are_consistent():
    payload = longrun.analyze()
    for row in payload["decades"]:
        assert row["volatility_ci_low"] <= row["annualized_volatility"] <= row["volatility_ci_high"]
        assert 0.0 <= row["share_negative_months"] <= 1.0
    total_months = sum(row["months"] for row in payload["decades"])
    assert total_months == payload["dataset"]["months"] - 1
    intervals = payload["statistical_tests"]["subperiod_difference_1946_minus_pre1946"]
    assert intervals["ci_low"] <= intervals["difference"] <= intervals["ci_high"]


@requires_long_run_snapshot
def test_long_run_is_reproducible_and_validates_arguments():
    first = longrun.analyze(start="1920-01-01", end="2020-12-31", window_months=36)
    second = longrun.analyze(start="1920-01-01", end="2020-12-31", window_months=36)
    assert first["summary"] == second["summary"]
    with pytest.raises(DataError):
        longrun.analyze(window_months=24)
    with pytest.raises(InsufficientDataError):
        longrun.analyze(start="2020-01-01", end="2021-01-31")


def test_long_run_moving_block_sample_preserves_values_and_length():
    rng = np.random.default_rng(0)
    values = np.arange(50.0)
    sample = longrun._moving_block_sample(values, rng, 7)
    assert len(sample) == len(values)
    assert set(np.unique(sample)).issubset(set(values))
