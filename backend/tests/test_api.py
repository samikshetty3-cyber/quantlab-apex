"""API contract tests: validation, provenance, uploads, research exports."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

BACKTEST_BODY = {"ticker": "QLX-ALPHA", "strategy": "ma_crossover", "fast_window": 20, "slow_window": 100}

# The public macro snapshot is not redistributed with the repository (see
# docs/DATA_LICENSES.md), so tests that need it are skipped on a fresh clone.
MACRO_SNAPSHOT = Path(__file__).resolve().parents[1] / "data" / "macro" / "metadata.json"
requires_macro_snapshot = pytest.mark.skipif(
    not MACRO_SNAPSHOT.exists(),
    reason="public macro snapshot not built; run backend/scripts/fetch_macro_snapshot.py",
)


def test_health_and_meta_expose_synthetic_provenance(client):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["dataset"]["is_synthetic"] is True
    assert body["dataset"]["observations_per_series"] > 1000

    meta = client.get("/api/v1/meta").json()
    assert meta["license"] == "Apache-2.0"
    statuses = {m["id"]: m["status"] for m in meta["modules"]}
    # Reported status must track the snapshot; it is "available" only once built.
    assert statuses["macro"] == ("available" if MACRO_SNAPSHOT.exists() else "unavailable")
    assert statuses["backtest"] == "available"


def test_openapi_documents_every_module(client):
    schema = client.get("/openapi.json").json()
    assert schema["info"]["title"] == "QuantLab API"
    required = {
        "/api/v1/backtest/run",
        "/api/v1/volatility/analyze",
        "/api/v1/risk/analyze",
        "/api/v1/montecarlo/simulate",
        "/api/v1/portfolio/optimize",
        "/api/v1/factors/regress",
        "/api/v1/datasets/upload",
        "/api/v1/datasets/{ticker}/quality",
        "/api/v1/backtest/walk-forward",
        "/api/v1/backtest/diagnostics",
        "/api/v1/backtest/multi-asset",
        "/api/v1/macro/dashboard",
        "/api/v1/research/experiments",
    }
    assert required.issubset(schema["paths"].keys())


def test_market_prices_and_compare(client):
    response = client.get(
        "/api/v1/market/prices",
        params={"ticker": "QLX-ALPHA", "start": "2018-01-01", "end": "2024-12-31"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ticker"] == "QLX-ALPHA"
    assert body["dataset"]["is_synthetic"] is True
    assert len(body["prices"]["dates"]) == len(body["prices"]["close"])
    assert body["prices"]["dates"] == sorted(body["prices"]["dates"])
    assert body["range"]["observations"] == len(body["prices"]["close"])
    assert -1 < body["summary"]["annualized_return"] < 5

    compare = client.get(
        "/api/v1/market/compare",
        params={"tickers": "QLX-ALPHA,QLX-BRAVO", "start": "2020-01-01"},
    )
    assert compare.status_code == 200
    assert len(compare.json()["rows"]) == 2


def test_backtest_all_strategies(client):
    for strategy in ["buy_hold", "ma_crossover", "momentum", "mean_reversion"]:
        body = {**BACKTEST_BODY, "strategy": strategy}
        response = client.post("/api/v1/backtest/run", json=body)
        assert response.status_code == 200, response.text
        payload = response.json()
        n = payload["metrics"]["observations"]
        assert len(payload["equity"]["strategy"]) == n
        assert payload["strategy"] == strategy
        assert len(payload["trades"]) <= 200
        assert payload["metrics"]["max_drawdown"] >= 0
        assert 0 <= payload["exposure"] <= 1


def test_backtest_validation_errors(client):
    bad_cost = client.post("/api/v1/backtest/run", json={**BACKTEST_BODY, "cost_bps": -5})
    assert bad_cost.status_code == 422
    bad_window = client.post("/api/v1/backtest/run", json={**BACKTEST_BODY, "fast_window": 200})
    assert bad_window.status_code == 422
    assert "fast_window" in bad_window.text
    unknown = client.post("/api/v1/backtest/run", json={**BACKTEST_BODY, "ticker": "QLX-NOPE"})
    assert unknown.status_code == 422
    short = client.post(
        "/api/v1/backtest/run",
        json={**BACKTEST_BODY, "ticker": "QLX-ALPHA", "start": "2024-12-01", "end": "2024-12-31"},
    )
    assert short.status_code == 422
    assert short.json()["type"] in {"insufficient_data", "data_error"}


def test_analytics_endpoints_validate_and_compute(client):
    vol = client.post("/api/v1/volatility/analyze", json={"ticker": "QLX-ALPHA", "windows": [21, 63]})
    assert vol.status_code == 200
    assert vol.json()["summary"]["annualized_volatility"] > 0
    assert len(vol.json()["rolling_payload"]["rolling"]) == 2
    assert client.post("/api/v1/volatility/analyze", json={"ticker": "QLX-ALPHA", "windows": [1]}).status_code == 422

    risk = client.post(
        "/api/v1/risk/analyze",
        json={"ticker": "QLX-ALPHA", "corr_tickers": ["QLX-BRAVO"], "confidences": [0.95, 0.99]},
    )
    assert risk.status_code == 200
    assert risk.json()["statistics"]["beta"] is not None
    assert len(risk.json()["correlation"]["matrix"]) == 3

    mc = client.post(
        "/api/v1/montecarlo/simulate",
        json={"ticker": "QLX-CHARLIE", "simulations": 100, "seed": 99, "horizon_days": 30},
    )
    assert mc.status_code == 200
    assert mc.json()["seed"] == 99
    assert client.post("/api/v1/montecarlo/simulate", json={"ticker": "QLX-CHARLIE", "simulations": 1}).status_code == 422

    portfolio = client.post(
        "/api/v1/portfolio/optimize",
        json={"tickers": ["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE"], "frontier_points": 10},
    )
    assert portfolio.status_code == 200
    assert sum(portfolio.json()["weights"]["max_sharpe"]) == pytest.approx(1.0, abs=1e-6)
    assert client.post("/api/v1/portfolio/optimize", json={"tickers": ["QLX-ALPHA"]}).status_code == 422

    factor = client.post("/api/v1/factors/regress", json={"ticker": "QLX-ALPHA", "factors": ["MKT", "MOM"]})
    assert factor.status_code == 200
    assert factor.json()["factors"] == ["MKT", "MOM"]
    assert len(factor.json()["loadings"]) == 3


def test_csv_upload_is_validated_and_usable(client, uploaded_ticker):
    assets = client.get("/api/v1/market/assets").json()["assets"]
    uploaded = next(a for a in assets if a["ticker"] == uploaded_ticker)
    assert uploaded["is_synthetic"] is False
    assert uploaded["observations"] == 400

    backtest = client.post(
        "/api/v1/backtest/run",
        json={"ticker": uploaded_ticker, "strategy": "momentum", "lookback": 60},
    )
    assert backtest.status_code == 200
    assert backtest.json()["dataset"]["is_synthetic"] is False
    assert backtest.json()["data_notice"]["is_synthetic"] is False
    assert "upload" in backtest.json()["data_notice"]["label"].lower()

    prices = client.get("/api/v1/market/prices", params={"ticker": uploaded_ticker})
    assert prices.status_code == 200
    assert prices.json()["dataset"]["source"] == "User CSV upload"
    assert prices.json()["data_notice"]["is_synthetic"] is False

    portfolio = client.post(
        "/api/v1/portfolio/optimize",
        json={"tickers": [uploaded_ticker, "QLX-ALPHA"], "frontier_points": 5},
    )
    assert portfolio.status_code == 200
    assert portfolio.json()["data_notice"]["is_synthetic"] is False
    assert "mixed" in portfolio.json()["data_notice"]["label"].lower()


def test_csv_upload_rejects_multiticker_short_and_non_csv(client):
    multifile = pd.DataFrame(
        {
            "date": pd.bdate_range("2020-01-01", periods=100).strftime("%Y-%m-%d"),
            "ticker": ["AAA"] * 50 + ["BBB"] * 50,
            "close": range(100),
        }
    ).to_csv(index=False).encode()
    response = client.post("/api/v1/datasets/upload", files={"file": ("multi.csv", multifile, "text/csv")})
    assert response.status_code == 422
    assert "Multi-ticker" in response.text

    short = pd.DataFrame(
        {
            "date": pd.bdate_range("2020-01-01", periods=10).strftime("%Y-%m-%d"),
            "close": range(1, 11),
        }
    ).to_csv(index=False).encode()
    response = client.post("/api/v1/datasets/upload", files={"file": ("short.csv", short, "text/csv")})
    assert response.status_code == 422
    assert response.json()["available"] == 10

    response = client.post("/api/v1/datasets/upload", files={"file": ("prices.txt", short, "text/plain")})
    assert response.status_code == 422


def test_research_experiment_roundtrip_and_exports(client):
    response = client.post(
        "/api/v1/research/experiments",
        json={
            "name": "Pytest research run",
            "notes": "Automated verification of persistence and exports.",
            "ticker": "QLX-BRAVO",
            "strategy": "ma_crossover",
            "fast_window": 10,
            "slow_window": 50,
            "cost_bps": 5,
            "start": "2015-01-01",
        },
    )
    assert response.status_code == 201, response.text
    experiment_id = response.json()["id"]
    assert response.json()["metrics"]["total_return"] is not None

    listing = client.get("/api/v1/research/experiments").json()["experiments"]
    assert any(e["id"] == experiment_id for e in listing)

    detail = client.get(f"/api/v1/research/experiments/{experiment_id}")
    assert detail.status_code == 200
    assert detail.json()["params"]["fast_window"] == 10
    assert detail.json()["has_results_csv"] is True

    csv_response = client.get(f"/api/v1/research/experiments/{experiment_id}/results.csv")
    assert csv_response.status_code == 200
    csv_text = csv_response.text.splitlines()
    assert csv_text[0] == "date,close,strategy_equity,benchmark_equity,strategy_drawdown,position"
    assert len(csv_text) > 1000

    report = client.get(f"/api/v1/research/experiments/{experiment_id}/report.md")
    assert report.status_code == 200
    assert "# QuantLab methodology report" in report.text
    assert "Synthetic demonstration data" in report.text
    assert "not investment advice" in report.text.lower()

    assert client.get("/api/v1/research/experiments/doesnotexist").status_code == 404


@requires_macro_snapshot
def test_macro_snapshot_is_real_and_provenanced(client):
    response = client.get("/api/v1/macro/status")
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["status"] == "snapshot_available"
    assert len(body["available_series"]) == 10
    assert body["coverage"]["start"] >= "1990-01-01"
    assert "revision" in body["reason"].lower()
    assert any("revision" in caveat.lower() for caveat in body["caveats"])

    dashboard = client.get("/api/v1/macro/dashboard")
    assert dashboard.status_code == 200
    macro = dashboard.json()
    assert macro["available"] is True
    assert macro["dataset"]["is_synthetic"] is False
    assert len(macro["series"]) == 6
    assert macro["recessions"]
    assert macro["yield_curve"]["latest"]["spread_10y_2y"] == pytest.approx(
        macro["yield_curve"]["latest"]["ten_year"] - macro["yield_curve"]["latest"]["two_year"], abs=0.02
    )

    cpi = client.get("/api/v1/macro/series/CPIAUCSL", params={"transform": "yoy"})
    assert cpi.status_code == 200
    assert cpi.json()["values"]
    assert client.get("/api/v1/macro/series/NOPE").status_code == 422


def test_macro_module_reports_unavailable_when_snapshot_is_absent(client, monkeypatch):
    """A fresh clone has no macro snapshot; the API must say so, not pretend."""
    from app.api.v1 import system
    from app.core import macro

    monkeypatch.setattr(macro, "MACRO_DIR", Path("/nonexistent/quantlab-macro"))
    macro.metadata.cache_clear()
    try:
        body = client.get("/api/v1/meta").json()
        statuses = {m["id"]: m["status"] for m in body["modules"]}
        assert statuses["macro"] == "unavailable"
        status = client.get("/api/v1/macro/status").json()
        assert status["available"] is False
    finally:
        macro.metadata.cache_clear()


def test_unknown_dataset_returns_clear_error(client):
    response = client.get("/api/v1/datasets/QLX-UNKNOWN")
    assert response.status_code == 422
    assert response.json()["type"] == "data_error"
