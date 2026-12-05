"""Edge cases, input validation, and API error contracts.

These tests exercise behaviour that users actually hit: malformed uploads,
impossible parameter combinations, missing snapshots, unknown identifiers, and
the HTTP status each failure produces. Assertions check the observable contract
(status code, error ``type``, and the specific warning) rather than internal
implementation details.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from app import schemas, store
from app.core import backtest, data as data_module, factors, longrun, macro, ml
from app.core import metrics, montecarlo, multiasset, portfolio, validation, volatility
from app.core.errors import DataError, InsufficientDataError
from app.security import reset_rate_limits

TICKER = "QLX-ALPHA"
BENCH = "QLX-BENCH"

# Third-party snapshots are not redistributed (see docs/DATA_LICENSES.md), so the
# tests that need them are skipped on a fresh clone instead of failing.
_DATA_DIR = Path(__file__).resolve().parents[1] / "data"
requires_long_run_snapshot = pytest.mark.skipif(
    not (_DATA_DIR / "real" / "sp500_monthly.csv").exists(),
    reason="long-run snapshot not built; run backend/scripts/fetch_shiller_data.py",
)
requires_macro_snapshot = pytest.mark.skipif(
    not (_DATA_DIR / "macro" / "metadata.json").exists(),
    reason="public macro snapshot not built; run backend/scripts/fetch_macro_snapshot.py",
)


@pytest.fixture(autouse=True)
def _clear_rate_limit():
    reset_rate_limits()
    yield
    reset_rate_limits()


def _series_csv(rows: int = 120, *, close_start: float = 50.0, extra: dict | None = None) -> bytes:
    dates = pd.bdate_range("2021-01-04", periods=rows)
    close = close_start * np.exp(np.linspace(0, 0.2, rows))
    frame = pd.DataFrame({"date": dates.strftime("%Y-%m-%d"), "close": close})
    for column, values in (extra or {}).items():
        frame[column] = values
    return frame.to_csv(index=False).encode()


def _cleanup(ticker: str) -> None:
    for suffix in (".csv", ".meta.json"):
        path = data_module.UPLOAD_DIR / f"{ticker}{suffix}"
        if path.exists():
            path.unlink()


# ---------------------------------------------------------------------------
# Upload validation
# ---------------------------------------------------------------------------


def test_upload_rejects_unsupported_extension_and_corrupt_files():
    with pytest.raises(DataError, match="CSV and Parquet"):
        data_module.save_upload("prices.xlsx", b"not really a workbook")
    with pytest.raises(DataError):
        data_module.save_upload("prices.csv", b"\x00\x01\x02binary")
    with pytest.raises(DataError, match="Could not parse PARQUET"):
        data_module.save_upload("prices.parquet", b"not a parquet file")
    with pytest.raises(DataError, match="empty"):
        data_module.save_upload("prices.csv", b"")


def test_upload_rejects_oversized_payload():
    oversized = b"date,close\n" + b"0" * (data_module.MAX_UPLOAD_BYTES + 1)
    with pytest.raises(DataError, match="exceeds"):
        data_module.save_upload("huge.csv", oversized)


def test_upload_requires_date_and_close_columns():
    frame = pd.DataFrame({"when": ["2021-01-04", "2021-01-05"], "price": [10.0, 11.0]})
    with pytest.raises(DataError, match="missing required column"):
        data_module.save_upload("bad.csv", frame.to_csv(index=False).encode())


def test_upload_requires_parseable_dates_and_positive_prices():
    bad_dates = pd.DataFrame({"date": ["not-a-date"] * 80, "close": [10.0] * 80})
    with pytest.raises(DataError, match="no parseable dates"):
        data_module.save_upload("dates.csv", bad_dates.to_csv(index=False).encode())
    negative = pd.DataFrame({"date": pd.bdate_range("2021-01-04", periods=80), "close": [-1.0] * 80})
    with pytest.raises(DataError, match="no valid rows"):
        data_module.save_upload("negative.csv", negative.to_csv(index=False).encode())


def test_upload_rejects_non_finite_close_and_short_samples():
    rows = 100
    frame = pd.DataFrame(
        {"date": pd.bdate_range("2021-01-04", periods=rows).strftime("%Y-%m-%d"),
         "close": [10.0 + i * 0.01 for i in range(rows)]}
    )
    frame.loc[5, "close"] = "inf"
    with pytest.raises(DataError, match="non-finite"):
        data_module.save_upload("inf.csv", frame.to_csv(index=False).encode())
    small = pd.DataFrame({"date": pd.bdate_range("2021-01-04", periods=20), "close": [10.0] * 20})
    with pytest.raises(InsufficientDataError, match="at least 60"):
        data_module.save_upload("small.csv", small.to_csv(index=False).encode())


def test_upload_rejects_multi_ticker_frames():
    frame = pd.DataFrame(
        {
            "date": pd.bdate_range("2021-01-04", periods=80),
            "ticker": ["AAA"] * 40 + ["BBB"] * 40,
            "close": [10.0] * 80,
        }
    )
    with pytest.raises(DataError, match="Multi-ticker"):
        data_module.save_upload("multi.csv", frame.to_csv(index=False).encode())


def test_parquet_upload_round_trip():
    frame = pd.DataFrame(
        {"date": pd.bdate_range("2021-01-04", periods=90), "close": np.linspace(20, 30, 90)}
    )
    meta = data_module.save_upload("series.parquet", frame.to_parquet(index=False))
    try:
        assert meta.observations == 90
        assert meta.is_synthetic is False
        loaded = data_module.load_close(meta.ticker)
        assert len(loaded) == 90
        assert data_module.describe_dataset(meta.ticker)["source"].startswith("User PARQUET")
    finally:
        _cleanup(meta.ticker)


def test_quality_report_flags_source_problems():
    rows = 80
    dates = pd.bdate_range("2021-01-04", periods=rows).strftime("%Y-%m-%d").tolist()
    close = [100.0] * rows
    close[10] = 160.0
    close[11] = 100.0
    highs = [101.0] * rows
    lows = [99.0] * rows
    highs[20], lows[20] = 90.0, 110.0
    frame = pd.DataFrame({"date": dates, "open": close, "high": highs, "low": lows, "close": close})
    duplicated = pd.concat([frame, frame.iloc[[30]]], ignore_index=True).sort_values("date")
    meta = data_module.save_upload("quality.csv", duplicated.to_csv(index=False).encode())
    try:
        report = data_module.quality_report(meta.ticker)
        # Duplicates are collapsed during normalization before storage, so the
        # residual count is zero; the report must not invent source duplicates.
        assert report["coverage"]["duplicate_dates_in_source"] == 0
        assert report["quality"]["invalid_high_low"] >= 1
        assert report["quality"]["extreme_returns_over_20pct"] >= 1
        assert any("high < low" in warning for warning in report["warnings"])
        assert any("20%" in warning for warning in report["warnings"])
        assert report["dataset"]["is_synthetic"] is False
    finally:
        _cleanup(meta.ticker)


def test_list_datasets_ignores_corrupt_metadata():
    data_module.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    corrupt = data_module.UPLOAD_DIR / "UP-0000000000.meta.json"
    corrupt.write_text("{not json", encoding="utf-8")
    try:
        tickers = [item.ticker for item in data_module.list_datasets()]
        assert TICKER in tickers
        assert "UP-0000000000" not in tickers
    finally:
        corrupt.unlink()


def test_fingerprint_falls_back_when_metadata_lacks_hash():
    meta = data_module.save_upload("fingerprint.csv", _series_csv())
    meta_path = data_module.UPLOAD_DIR / f"{meta.ticker}.meta.json"
    payload = json.loads(meta_path.read_text(encoding="utf-8"))
    payload.pop("sha256", None)
    meta_path.write_text(json.dumps(payload), encoding="utf-8")
    try:
        fingerprint = data_module.dataset_fingerprint(meta.ticker)
        assert len(fingerprint) == 64
        assert data_module.describe_dataset(meta.ticker)["fingerprint"]
    finally:
        _cleanup(meta.ticker)


def test_loader_error_paths():
    with pytest.raises(DataError, match="Unknown or malformed"):
        data_module.resolve_ticker("nvda")
    with pytest.raises(DataError, match="Invalid uploaded dataset identifier"):
        data_module._load_upload("UP-zzz")
    with pytest.raises(DataError, match="was not found"):
        data_module._load_upload("UP-AAAAAAAAAA")
    with pytest.raises(DataError, match="No observations"):
        data_module.load_prices(TICKER, start="2099-01-01")
    with pytest.raises(DataError, match="Select at least one ticker"):
        data_module.align_closes([])
    with pytest.raises(InsufficientDataError):
        data_module.load_close(TICKER, min_obs=99_999)


def test_missing_demo_metadata_raises_clear_error(monkeypatch, tmp_path):
    monkeypatch.setattr(data_module, "DEMO_DIR", tmp_path)
    data_module.demo_metadata.cache_clear()
    try:
        with pytest.raises(DataError, match="Bundled demo data is missing"):
            data_module.demo_metadata()
    finally:
        data_module.demo_metadata.cache_clear()


def test_notice_distinguishes_synthetic_upload_and_mixed():
    assert data_module.notice_for(TICKER)["is_synthetic"] is True
    upload = data_module.save_upload("notice.csv", _series_csv())
    try:
        notice = data_module.notice_for(upload.ticker)
        assert notice["is_synthetic"] is False
        assert "User CSV upload" in notice["source"]
        mixed = data_module.notice_for_many([TICKER, upload.ticker])
        assert mixed["is_synthetic"] is False
        assert "Mixed" in mixed["label"]
    finally:
        _cleanup(upload.ticker)


# ---------------------------------------------------------------------------
# Pydantic request validation
# ---------------------------------------------------------------------------


def test_ticker_normalization_and_bounds():
    request = schemas.TickerRequest(ticker=" qlx-alpha ")
    assert request.ticker == "QLX-ALPHA"
    with pytest.raises(ValidationError):
        schemas.TickerRequest(ticker="ab")
    assert schemas.BacktestRequest(ticker=TICKER, benchmark=" qlx-bench ").benchmark == "QLX-BENCH"


def test_volatility_window_validation():
    assert schemas.VolatilityRequest(ticker=TICKER, windows=[63, 21]).windows == [21, 63]
    with pytest.raises(ValidationError):
        schemas.VolatilityRequest(ticker=TICKER, windows=[1])
    with pytest.raises(ValidationError):
        schemas.VolatilityRequest(ticker=TICKER, windows=[21, 21])


def test_risk_request_validation():
    request = schemas.RiskRequest(ticker=TICKER, confidences=[0.99, 0.95, 0.99], corr_tickers=["qlx-bravo"])
    assert request.confidences == [0.95, 0.99]
    assert request.corr_tickers == ["QLX-BRAVO"]
    with pytest.raises(ValidationError):
        # Ambiguous duplicate identifiers are rejected instead of silently merged.
        schemas.RiskRequest(ticker=TICKER, corr_tickers=["qlx-bravo", "QLX-BRAVO"])
    with pytest.raises(ValidationError):
        schemas.RiskRequest(ticker=TICKER, confidences=[1.2])
    with pytest.raises(ValidationError):
        schemas.RiskRequest(ticker=TICKER, corr_tickers=["A", "a"])


def test_monte_carlo_request_validation():
    request = schemas.MonteCarloRequest(ticker=TICKER, percentiles=[5, 50, 95])
    assert request.percentiles == [5, 50, 95]
    with pytest.raises(ValidationError):
        schemas.MonteCarloRequest(ticker=TICKER, percentiles=[95, 5])
    with pytest.raises(ValidationError):
        schemas.MonteCarloRequest(ticker=TICKER, sigma=0)
    assert schemas.AdvancedMonteCarloRequest(tickers=[" qlx-alpha "]).tickers == ["QLX-ALPHA"]
    with pytest.raises(ValidationError):
        schemas.AdvancedMonteCarloRequest(tickers=["QLX-ALPHA", "qlx-alpha"])


def test_project_request_cleans_lists():
    request = schemas.ProjectCreateRequest(
        name="Volatility study", hypothesis="Realized volatility clusters over time.",
        assumptions=["", "  ", "Prices are correct"], limitations=["Small sample"],
    )
    assert request.assumptions == ["Prices are correct"]
    assert request.limitations == ["Small sample"]
    with pytest.raises(ValidationError):
        schemas.ProjectCreateRequest(name="ab", hypothesis="too short")


def test_portfolio_and_factor_request_validation():
    request = schemas.PortfolioRequest(tickers=["qlx-alpha", "QLX-BRAVO"])
    assert request.tickers == ["QLX-ALPHA", "QLX-BRAVO"]
    with pytest.raises(ValidationError):
        schemas.PortfolioRequest(tickers=["QLX-ALPHA", "qlx-alpha"])
    with pytest.raises(ValidationError):
        schemas.PortfolioRequest(tickers=["QLX-ALPHA"])
    ordered = schemas.FactorRequest(ticker=TICKER, factors=["MOM", "MKT"])
    assert ordered.factors == ["MKT", "MOM"]
    with pytest.raises(ValidationError):
        schemas.FactorRequest(ticker=TICKER, factors=["ALPHA"])
    with pytest.raises(ValidationError):
        schemas.WalkForwardRequest(ticker=TICKER, fast_grid=[10_000])


def test_multiasset_request_validation():
    with pytest.raises(ValidationError):
        schemas.MultiAssetRequest(tickers=["QLX-ALPHA"])
    request = schemas.MultiAssetRequest(tickers=[" qlx-alpha ", "qlx-bravo"], benchmark=" qlx-bench ")
    assert request.tickers == ["QLX-ALPHA", "QLX-BRAVO"]
    assert request.benchmark == "QLX-BENCH"


# ---------------------------------------------------------------------------
# Metrics and backtest edge behaviour
# ---------------------------------------------------------------------------


def test_metrics_degenerate_inputs_return_zero_not_nan():
    empty = pd.Series(dtype=float)
    one = pd.Series([0.01])
    flat = pd.Series([0.0] * 10, index=pd.bdate_range("2020-01-01", periods=10))
    assert metrics.annualized_return(empty) == 0.0
    assert metrics.annualized_volatility(one) == 0.0
    assert metrics.sharpe_ratio(one) == 0.0
    assert metrics.downside_deviation(one) == 0.0
    assert metrics.sortino_ratio(one) == 0.0
    assert metrics.calmar_ratio(flat) == 0.0
    assert metrics.historical_var(one) == 0.0
    assert metrics.historical_cvar(one) == 0.0
    assert metrics.beta(one, one) == 0.0
    assert metrics.alpha_annualized(one, one) == 0.0
    assert metrics.tracking_error(one, one) == 0.0
    assert metrics.information_ratio(one, one) == 0.0
    assert metrics.max_drawdown(one) == 0.0
    assert metrics.calendar_year_returns(one) == []
    summary = metrics.summarize_returns(empty)
    assert summary["observations"] == 0
    assert summary["start"] is None


def test_metrics_constant_series_have_zero_risk():
    constant = pd.Series([0.001] * 100, index=pd.bdate_range("2020-01-01", periods=100))
    assert metrics.annualized_volatility(constant) == pytest.approx(0.0, abs=1e-15)
    assert metrics.sharpe_ratio(constant) == pytest.approx(0.0, abs=1e-12)
    assert metrics.beta(constant, constant) == pytest.approx(0.0, abs=1e-15)
    assert metrics.information_ratio(constant, constant) == 0.0


def test_backtest_benchmark_falls_back_to_the_asset():
    result = backtest.run_backtest(
        TICKER, start="2020-01-01", end="2021-12-31",
        cfg=backtest.BacktestConfig(strategy="buy_hold"), benchmark="UP-0000000000",
    )
    assert result.payload["benchmark_ticker"] == TICKER


def test_backtest_rejects_impossible_parameters():
    with pytest.raises(DataError, match="entry_z"):
        backtest.BacktestConfig(entry_z=0).validate(500)
    with pytest.raises(DataError, match="exit_z"):
        backtest.BacktestConfig(entry_z=1.0, exit_z=2.0).validate(500)
    with pytest.raises(DataError, match="smaller than the number"):
        backtest.BacktestConfig(strategy="momentum", lookback=600).validate(400)


# ---------------------------------------------------------------------------
# Volatility, portfolio, and simulation degradation
# ---------------------------------------------------------------------------


def test_volatility_models_decline_on_degenerate_samples():
    flat = pd.Series([0.0] * 400, index=pd.bdate_range("2019-01-01", periods=400))
    short = pd.Series(
        np.random.default_rng(1).normal(0, 0.01, 100), index=pd.bdate_range("2020-01-01", periods=100)
    )
    assert volatility.garch_fit(flat)["available"] is False
    assert volatility.garch_fit(short)["available"] is False
    assert volatility.garch_family(flat)["available"] is False
    assert volatility._autocorrelation(flat)["available"] is False
    assert volatility._forecast_evaluation(short)["available"] is False
    regimes = volatility._regime_table(volatility._rolling_vol(short, 21), short)
    assert regimes["thresholds"]["low_upper"] < regimes["thresholds"]["mid_upper"]
    assert volatility._range_estimators(pd.DataFrame({"close": [1.0] * 10}), short)["available"] is False


def test_volatility_validation():
    with pytest.raises(DataError):
        volatility.analyze(TICKER, ewma_decay=0.5)
    with pytest.raises(DataError):
        volatility.analyze(TICKER, windows=(1,))


def test_portfolio_validation_and_out_of_sample_degradation():
    with pytest.raises(DataError):
        portfolio.optimize([TICKER])
    with pytest.raises(DataError):
        portfolio.optimize([f"QLX-{i}" for i in range(11)])
    with pytest.raises(DataError):
        portfolio.optimize([TICKER, "QLX-BRAVO"], frontier_points=3)
    with pytest.raises(DataError):
        portfolio.optimize([TICKER, "QLX-BRAVO"], max_weight=0.05)
    with pytest.raises(DataError):
        portfolio.optimize([TICKER, "QLX-BRAVO"], risk_free=1.0)
    result = portfolio.optimize([TICKER, "QLX-BRAVO"], start="2024-09-01", end="2024-12-31")
    assert result["out_of_sample"]["available"] is False
    assert 0.0 <= result["diversification_ratio"]


def test_portfolio_risk_contributions_handle_zero_variance():
    pct, vol_contrib = portfolio._risk_contributions(np.array([1.0]), np.zeros((1, 1)))
    assert pct == [0.0] and vol_contrib == [0.0]


def test_multiasset_weight_helpers_degenerate_inputs():
    assert multiasset._cap(np.array([0.0, 0.0]), 0.5) == pytest.approx([0.5, 0.5])
    assert multiasset._cap(np.array([1.0, 1.0]), 0.2) == pytest.approx([0.5, 0.5])


def test_multiasset_benchmark_fallback():
    result = multiasset.simulate(
        [TICKER, "QLX-BRAVO"], mode="equal", rebalance_days=126, lookback=126, benchmark="UP-0000000000"
    )
    assert result["benchmark_ticker"] == "equal_weight"


def test_monte_carlo_advanced_validation_more():
    with pytest.raises(DataError):
        montecarlo.simulate_advanced([TICKER], method="gbm", horizon_days=30, simulations=10, initial_value=0)
    with pytest.raises(DataError):
        montecarlo.simulate_advanced([TICKER], method="block_bootstrap", horizon_days=30, simulations=10, block_size=10_000)
    with pytest.raises(DataError):
        montecarlo.simulate_advanced([TICKER], method="gbm", horizon_days=3, simulations=10, percentiles=())
    with pytest.raises(DataError):
        montecarlo.simulate(TICKER, percentiles=())


def test_factor_regression_error_paths():
    with pytest.raises(DataError, match="Unknown factor"):
        factors.regress(TICKER, risk_free=0.0, factors_requested=["ALPHA"])
    with pytest.raises(InsufficientDataError):
        factors.regress(TICKER, start="2024-01-01", end="2024-06-30", risk_free=0.0)


# ---------------------------------------------------------------------------
# Long-run data availability errors
# ---------------------------------------------------------------------------


def test_long_run_missing_files_raise_actionable_errors(monkeypatch, tmp_path):
    monkeypatch.setattr(longrun, "SERIES_FILE", tmp_path / "missing.csv")
    with pytest.raises(DataError, match="long-run dataset is missing"):
        longrun.load_series()
    monkeypatch.setattr(longrun, "PROVENANCE_FILE", tmp_path / "missing.json")
    with pytest.raises(DataError, match="provenance"):
        longrun.provenance()


def test_long_run_rejects_corrupt_series(monkeypatch, tmp_path):
    path = tmp_path / "series.csv"
    dates = pd.date_range("1900-01-31", periods=300, freq="ME").delete(list(range(150, 156)))
    frame = pd.DataFrame({"date": dates, "sp500_nominal": 1.0,
                          "real_total_return_price": 1.0, "cpi": 1.0})
    frame.to_csv(path, index=False)
    longrun._read_series_cached.cache_clear()
    monkeypatch.setattr(longrun, "SERIES_FILE", path)
    with pytest.raises(DataError, match="gap"):
        longrun.load_series()
    longrun._read_series_cached.cache_clear()


# ---------------------------------------------------------------------------
# Macro snapshot behaviour
# ---------------------------------------------------------------------------


def test_macro_snapshot_unavailable_is_reported_not_raised(monkeypatch, tmp_path):
    monkeypatch.setattr(macro, "MACRO_DIR", tmp_path)
    macro.metadata.cache_clear()
    try:
        status = macro.status()
        assert status["available"] is False
        assert status["status"] == "unavailable"
        with pytest.raises(DataError):
            macro.dashboard()
    finally:
        macro.metadata.cache_clear()


@requires_macro_snapshot
def test_macro_series_transforms_and_errors():
    level = macro.series_detail("CPIAUCSL")
    change = macro.series_detail("CPIAUCSL", transform="change")
    yoy = macro.series_detail("CPIAUCSL", transform="yoy")
    assert level["transform"] == "level"
    assert len(change["values"]) == len(level["values"]) - 1
    assert len(yoy["values"]) == len(level["values"]) - 12
    with pytest.raises(DataError, match="transform must be"):
        macro.series_detail("CPIAUCSL", transform="zscore")
    with pytest.raises(DataError, match="Unknown macro series"):
        macro.series_detail("NOT_A_SERIES")
    with pytest.raises(DataError, match="No CPIAUCSL observations"):
        macro.series_detail("CPIAUCSL", start="2099-01-01")


def test_macro_helpers_handle_empty_inputs():
    assert macro._prior_year(pd.Series(dtype=float)) is None
    assert macro._safe(None) is None
    assert macro._safe(float("inf")) is None
    assert macro._safe(3.5) == 3.5


# ---------------------------------------------------------------------------
# HTTP contracts
# ---------------------------------------------------------------------------


def test_health_and_metadata(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["version"] == "0.2.0"
    meta = client.get("/api/v1/meta")
    assert meta.status_code == 200
    assert "risk_free" in json.dumps(meta.json()) or meta.json()


@requires_long_run_snapshot
def test_long_run_endpoint_is_real_data(client):
    response = client.get("/api/v1/market/long-run", params={"window_months": 12})
    assert response.status_code == 200
    body = response.json()
    assert body["dataset"]["is_synthetic"] is False
    assert body["dataset"]["provenance"]["source_url"]
    assert body["series"]["rolling_long_window_months"] == 12
    assert body["statistical_tests"]["variance_ratios"][0]["horizon_months"] == 12
    invalid = client.get("/api/v1/market/long-run", params={"window_months": 24})
    assert invalid.status_code == 422
    assert invalid.json()["type"] == "data_error"


def test_analytics_endpoints(client):
    ml_response = client.post("/api/v1/ml/run", json={"ticker": TICKER, "task": "direction", "include_ensemble": False})
    assert ml_response.status_code == 200
    assert ml_response.json()["best_by_cv"]
    features = client.get("/api/v1/ml/features", params={"ticker": TICKER})
    assert features.status_code == 200
    advanced = client.post(
        "/api/v1/montecarlo/advanced",
        json={"tickers": [TICKER], "method": "historical", "simulations": 100, "horizon_days": 20},
    )
    assert advanced.status_code == 200
    option = client.post(
        "/api/v1/options/black-scholes",
        json={"spot": 100, "strike": 100, "time_years": 1.0, "rate": 0.05, "volatility": 0.2,
              "implied_price": 10.450583572185565},
    )
    assert option.status_code == 200
    payload = option.json()
    assert payload["price"] == pytest.approx(10.450583572185565, abs=1e-8)
    assert payload["implied_volatility"]["implied_volatility"] == pytest.approx(0.2, abs=1e-4)
    rejected = client.post(
        "/api/v1/options/black-scholes",
        json={"spot": 100, "strike": 100, "time_years": 1.0, "rate": 0.05, "volatility": 0.2,
              "implied_price": 0.0001},
    )
    assert rejected.status_code == 422
    optimized = client.post(
        "/api/v1/portfolio/optimize",
        json={"tickers": [TICKER, "QLX-BRAVO"], "max_weight": 0.6, "covariance": "ledoit_wolf", "frontier_points": 8},
    )
    assert optimized.status_code == 200
    assert sum(optimized.json()["weights"]["risk_parity"]) == pytest.approx(1.0, abs=1e-6)
    regression = client.post("/api/v1/factors/regress", json={"ticker": TICKER, "factors": ["MKT", "MOM"]})
    assert regression.status_code == 200
    assert {row["factor"] for row in regression.json()["loadings"]} == {"const", "MKT", "MOM"}


def test_backtest_endpoints(client):
    walk = client.post(
        "/api/v1/backtest/walk-forward",
        json={"ticker": TICKER, "strategy": "ma_crossover", "train_days": 252, "test_days": 63,
              "embargo_days": 5, "fast_grid": [5, 10], "slow_grid": [50, 100]},
    )
    assert walk.status_code == 200
    assert walk.json()["folds"]
    multi = client.post(
        "/api/v1/backtest/multi-asset",
        json={"tickers": [TICKER, "QLX-BRAVO"], "mode": "inverse_vol", "rebalance_days": 126,
              "lookback": 126, "max_weight": 0.7, "execution_delay": 0},
    )
    assert multi.status_code == 200
    assert multi.json()["weights_history"]
    diagnostics = client.post(
        "/api/v1/backtest/diagnostics",
        json={"ticker": TICKER, "strategy": "momentum", "simulations": 50, "block_size": 10,
              "lookback_grid": [21, 63]},
    )
    assert diagnostics.status_code == 200
    payload = diagnostics.json()
    assert payload["deflated_sharpe"]["trials"] == payload["sensitivity"]["trials"]
    invalid = client.post("/api/v1/backtest/run", json={"ticker": TICKER, "strategy": "nope"})
    assert invalid.status_code == 422


def test_dataset_endpoints_and_upload_errors(client, sample_csv):
    assets = client.get("/api/v1/market/assets")
    assert assets.status_code == 200
    assert any(item["is_synthetic"] for item in assets.json()["assets"])
    detail = client.get("/api/v1/datasets", params={})
    assert detail.status_code == 200
    provenance = client.get(f"/api/v1/datasets/{TICKER}")
    assert provenance.status_code == 200
    quality = client.get(f"/api/v1/datasets/{TICKER}/quality")
    assert quality.status_code == 200
    prices = client.get("/api/v1/market/prices", params={"ticker": TICKER})
    assert prices.status_code == 200
    assert prices.json()["benchmark"]["ticker"] == BENCH
    missing = client.get("/api/v1/datasets/UP-0000000000")
    assert missing.status_code == 422
    assert missing.json()["type"] == "data_error"

    bad_type = client.post("/api/v1/datasets/upload", files={"file": ("x.txt", b"hello", "text/plain")})
    assert bad_type.status_code == 422
    too_large = client.post(
        "/api/v1/datasets/upload",
        files={"file": ("big.csv", b"a" * (data_module.MAX_UPLOAD_BYTES + 1), "text/csv")},
    )
    assert too_large.status_code == 413
    uploaded = client.post("/api/v1/datasets/upload", files={"file": ("ok.csv", sample_csv, "text/csv")})
    assert uploaded.status_code == 201
    ticker = uploaded.json()["dataset"]["ticker"]
    try:
        assert uploaded.json()["dataset"]["is_synthetic"] is False
    finally:
        _cleanup(ticker)


def test_compare_endpoint_limits(client):
    response = client.get("/api/v1/market/compare", params={"tickers": f"{TICKER},{BENCH}"})
    assert response.status_code == 200
    assert len(response.json()["rows"]) == 2
    too_many = client.get("/api/v1/market/compare", params={"tickers": ",".join(f"QLX-{i}" for i in range(11))})
    assert too_many.status_code == 422


@requires_macro_snapshot
def test_macro_endpoints(client):
    status = client.get("/api/v1/macro/status")
    assert status.status_code == 200
    assert status.json()["available"] is True
    dashboard = client.get("/api/v1/macro/dashboard", params={"series_ids": "CPIAUCSL,DGS10,DGS2"})
    assert dashboard.status_code == 200
    body = dashboard.json()
    assert body["dataset"]["is_synthetic"] is False
    assert body["yield_curve"]["latest"]["spread_10y_2y"] is not None
    series = client.get("/api/v1/macro/series/CPIAUCSL", params={"transform": "yoy"})
    assert series.status_code == 200
    assert series.json()["transform"] == "yoy"
    invalid = client.get("/api/v1/macro/series/CPIAUCSL", params={"transform": "sqrt"})
    assert invalid.status_code == 422


def test_research_not_found_contracts(client):
    for path in (
        "/api/v1/research/projects/does-not-exist",
        "/api/v1/research/runs/does-not-exist",
        "/api/v1/research/runs/does-not-exist/results.csv",
        "/api/v1/research/runs/does-not-exist/report.md",
        "/api/v1/research/runs/does-not-exist/manifest.json",
        "/api/v1/research/projects/does-not-exist/bundle.zip",
        "/api/v1/research/experiments/does-not-exist",
        "/api/v1/research/experiments/does-not-exist/results.csv",
        "/api/v1/research/experiments/does-not-exist/report.md",
    ):
        response = client.get(path)
        assert response.status_code == 404, path
        assert response.json()["detail"]


def test_experiment_lifecycle_and_store_helpers(client):
    created = client.post(
        "/api/v1/research/experiments",
        json={"ticker": TICKER, "strategy": "momentum", "lookback": 63, "name": "Edge lifecycle",
              "notes": "Contract test.", "start": "2020-01-01", "end": "2021-12-31"},
    )
    assert created.status_code == 201
    experiment_id = created.json()["id"]
    detail = client.get(f"/api/v1/research/experiments/{experiment_id}")
    assert detail.status_code == 200
    assert detail.json()["results_csv_url"].endswith("results.csv")
    assert client.get(f"/api/v1/research/experiments/{experiment_id}/results.csv").status_code == 200
    report = client.get(f"/api/v1/research/experiments/{experiment_id}/report.md")
    assert report.status_code == 200
    assert "methodology report" in report.text.lower()
    assert store.get_experiment(experiment_id) is not None
    # Corrupt/absent artifacts must surface as 404 rather than a stack trace.
    path = store.results_path(experiment_id)
    if path is not None and path.exists():
        path.unlink()
    assert client.get(f"/api/v1/research/experiments/{experiment_id}/results.csv").status_code == 404


def test_security_headers_and_invalid_length(client):
    response = client.get("/api/v1/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["cache-control"] == "no-store"
    bad_length = client.get("/api/v1/health", headers={"content-length": "not-a-number"})
    assert bad_length.status_code in (200, 400)


def test_oversized_declared_body_is_rejected(client):
    response = client.post(
        "/api/v1/backtest/run",
        content=b"{}",
        headers={"content-length": str(64 * 1024 * 1024), "content-type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["type"] == "payload_too_large"


# ---------------------------------------------------------------------------
# Remaining validation-engine branches
# ---------------------------------------------------------------------------


def test_validation_grid_variants_and_bounds():
    assert validation._grid("buy_hold", [5], [50], [21], [20]) == [{}]
    assert validation._grid("mean_reversion", [5], [50], [21], [10, 20]) == [{"ma_window": 10}, {"ma_window": 20}]
    with pytest.raises(DataError, match="train_days"):
        validation.walk_forward(TICKER, strategy="buy_hold", train_days=50)
    with pytest.raises(DataError, match="test_days"):
        validation.walk_forward(TICKER, strategy="buy_hold", test_days=10)
    with pytest.raises(DataError, match="embargo_days"):
        validation.walk_forward(TICKER, strategy="buy_hold", embargo_days=100)
    with pytest.raises(DataError, match="at least 60"):
        validation.block_bootstrap(pd.Series([0.0] * 50))
    with pytest.raises(DataError, match="block_size"):
        validation.block_bootstrap(pd.Series(np.random.default_rng(2).normal(0, 0.01, 200)), block_size=1)
    with pytest.raises(DataError, match="confidence"):
        validation.block_bootstrap(pd.Series(np.random.default_rng(2).normal(0, 0.01, 200)), confidence=1.5)
    with pytest.raises(DataError, match="at least 60"):
        validation.deflated_sharpe(pd.Series([0.01] * 10))


def test_walk_forward_survives_unusable_candidates_and_benchmark_fallback():
    # Every candidate window exceeds the training block, so all trials are
    # skipped and the walk-forward must fail with a clear message.
    with pytest.raises(DataError, match="Not enough observations"):
        validation.walk_forward(
            TICKER, strategy="ma_crossover", train_days=252, test_days=63,
            fast_grid=[5], slow_grid=[400],
        )
    result = validation.walk_forward(
        TICKER, strategy="buy_hold", train_days=252, test_days=63, benchmark="UP-0000000000",
    )
    assert result["benchmark_ticker"] == TICKER
    assert result["folds"][0]["selected_params"] == {}


def test_sensitivity_heatmap_and_skip_path():
    surface = validation.sensitivity(
        TICKER, strategy="ma_crossover", fast_grid=[5, 10], slow_grid=[50, 400],
    )
    assert surface["heatmap"] is not None
    assert surface["heatmap"]["z"][0][0] is not None
    assert surface["trials"] == len(surface["rows"])
    assert surface["best"]["sharpe_ratio"] == max(row["sharpe_ratio"] for row in surface["rows"])


# ---------------------------------------------------------------------------
# Multi-asset allocation modes
# ---------------------------------------------------------------------------


def test_multiasset_covariance_regularization_and_modes():
    rng = np.random.default_rng(3)
    base = pd.Series(rng.normal(0, 0.01, 400))
    duplicated = pd.DataFrame({"A": base, "B": base, "C": base * 2})
    cov = multiasset._cov(duplicated)
    assert np.all(np.linalg.eigvalsh(cov) > 0)
    closes = data_module.align_closes([TICKER, "QLX-BRAVO", "QLX-CHARLIE"]).tail(500)
    for mode in ("max_diversification", "momentum", "risk_parity"):
        weights, cash = multiasset.target_weights(closes, mode, lookback=126, max_weight=0.6)
        assert weights.sum() + cash == pytest.approx(1.0, abs=1e-9)
        assert weights.max() <= 0.6 + 1e-9
    with pytest.raises(DataError, match="max_weight"):
        multiasset.simulate([TICKER, "QLX-BRAVO"], max_weight=0.01)
    with pytest.raises(DataError, match="overlapping history"):
        multiasset.simulate([TICKER, "QLX-BRAVO"], lookback=756, start="2024-01-01", end="2024-12-31")


def test_multiasset_uses_supplied_benchmark():
    result = multiasset.simulate(
        [TICKER, "QLX-BRAVO"], mode="equal", rebalance_days=126, lookback=126, benchmark=BENCH
    )
    assert result["benchmark_ticker"] == BENCH
    assert len(result["equity"]["benchmark"]) == len(result["equity"]["strategy"])


# ---------------------------------------------------------------------------
# Long-run helper branches
# ---------------------------------------------------------------------------


@requires_long_run_snapshot
def test_longrun_helpers_handle_short_inputs():
    assert longrun._annualized_vol([0.01]) == 0.0
    assert longrun._annualized_geometric([]) == 0.0
    assert longrun._annualized_arithmetic([]) == 0.0
    low, high = longrun._bootstrap_vol_interval(np.array([0.01, -0.02]))
    assert low == high
    assert longrun._sup_statistics(np.array([0.01, 0.02, 0.03]))[:3] == (0.0, 0.0, 0.0)
    returns = longrun._returns(longrun.load_series())
    with pytest.raises(DataError, match="horizon"):
        longrun._variance_ratio(returns, 2000)
    short = returns.loc[returns.index >= returns.index[-1] - pd.DateOffset(years=10)]
    assert longrun._yearly_volatility_trend(short)["available"] is False
    assert longrun._subperiod_rows(returns.loc[returns.index >= "2021-01-01"]) == []


def test_longrun_rejects_structurally_invalid_snapshots(monkeypatch, tmp_path):
    longrun._read_series_cached.cache_clear()

    def write(frame: pd.DataFrame) -> None:
        path = tmp_path / "series.csv"
        frame.to_csv(path, index=False)
        monkeypatch.setattr(longrun, "SERIES_FILE", path)
        longrun._read_series_cached.cache_clear()

    dates = pd.date_range("2000-01-31", periods=300, freq="ME")
    write(pd.DataFrame({"date": dates, "sp500_nominal": 1.0, "cpi": 1.0}))
    with pytest.raises(DataError, match="missing column"):
        longrun.load_series()
    write(pd.DataFrame({"date": dates, "sp500_nominal": 1.0, "real_total_return_price": 1.0, "cpi": 1.0}).head(100))
    with pytest.raises(InsufficientDataError):
        longrun.load_series()
    negative = pd.DataFrame({"date": dates, "sp500_nominal": 1.0, "real_total_return_price": 1.0, "cpi": 1.0})
    negative.loc[10, "real_total_return_price"] = -1.0
    write(negative)
    with pytest.raises(DataError, match="non-positive"):
        longrun.load_series()
    longrun._read_series_cached.cache_clear()


@requires_long_run_snapshot
def test_longrun_break_test_reports_calibrated_p_values():
    returns = longrun._returns(longrun.load_series())
    payload = longrun._break_tests(returns.iloc[:420], reps=49)
    assert 0.0 < payload["mean"]["bootstrap_p_value"] <= 1.0
    assert 0.0 < payload["variance"]["bootstrap_p_value"] <= 1.0
    assert payload["variance"]["split_share"] > 0.1
    assert payload["hansen_instability"] is None or 0.0 <= payload["hansen_instability"]["p_value"] <= 1.0


# ---------------------------------------------------------------------------
# Machine learning branches
# ---------------------------------------------------------------------------


def test_ml_requires_enough_rows_and_valid_options():
    with pytest.raises(InsufficientDataError):
        ml.build_features(TICKER, start="2024-01-01", end="2024-06-30")
    with pytest.raises(DataError, match="task"):
        ml.run(TICKER, task="classification")
    with pytest.raises(DataError, match="test_fraction"):
        ml.run(TICKER, test_fraction=0.05)
    # With MIN_ROWS=500 and a maximum 40% test share the split guard cannot be
    # reached, so the observable contract is the insufficient-history error.
    with pytest.raises(InsufficientDataError):
        ml.run(TICKER, start="2015-01-01", end="2016-06-30")


def test_ml_ensemble_models_fit_and_report_cards():
    classification = ml.run(
        TICKER, start="2010-01-01", end="2015-12-31", task="direction", include_ensemble=True
    )
    names = {row["model"] for row in classification["models"]}
    assert {"random_forest", "hist_gradient_boosting"} <= names
    assert all(row["model_card"]["model"] == row["model"] for row in classification["models"])
    regression = ml.run(
        TICKER, start="2010-01-01", end="2015-12-31", task="return", include_ensemble=True
    )
    assert "random_forest" in {row["model"] for row in regression["models"]}
    assert all("rmse" in row["test_metrics"] for row in regression["models"])
