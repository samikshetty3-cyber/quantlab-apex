"""Live API smoke tests. Skipped when the backend is not running.

Run with the API on port 8000:
    .venv/bin/python -m pytest tests/integration -q

These tests validate wiring and contract shape against a real server. The
quantitative correctness suite lives in backend/tests.
"""

from __future__ import annotations

import io
import json
import os
import zipfile
from pathlib import Path

import httpx
import pytest

BASE_URL = os.environ.get("QUANTLAB_API_URL", "http://127.0.0.1:8000")
TIMEOUT = 120.0
# The macro snapshot is not redistributed (see docs/DATA_LICENSES.md).
requires_macro_snapshot = pytest.mark.skipif(
    not (Path(__file__).resolve().parents[2] / "backend" / "data" / "macro" / "metadata.json").exists(),
    reason="public macro snapshot not built; run backend/scripts/fetch_macro_snapshot.py",
)


@pytest.fixture(scope="module")
def client():
    try:
        response = httpx.get(f"{BASE_URL}/api/v1/health", timeout=5.0)
        response.raise_for_status()
    except Exception as exc:  # noqa: BLE001 - convert any connection failure to skip
        pytest.skip(f"QuantLab API is not reachable at {BASE_URL}: {exc}")
    with httpx.Client(base_url=BASE_URL, timeout=TIMEOUT) as http_client:
        yield http_client


def test_health_declares_synthetic_data(client):
    body = client.get("/api/v1/health").json()
    assert body["status"] == "ok"
    assert body["dataset"]["is_synthetic"] is True


def test_market_prices_and_benchmark(client):
    response = client.get(
        "/api/v1/market/prices",
        params={"ticker": "QLX-ALPHA", "start": "2018-01-01", "end": "2024-12-31"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["dataset"]["is_synthetic"] is True
    assert len(body["prices"]["close"]) == body["range"]["observations"]
    assert body["summary"]["annualized_volatility"] > 0


def test_backtest_contract_and_lookahead_flag(client):
    response = client.post(
        "/api/v1/backtest/run",
        json={
            "ticker": "QLX-ALPHA",
            "strategy": "ma_crossover",
            "start": "2015-01-01",
            "fast_window": 20,
            "slow_window": 100,
            "cost_bps": 10,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["metrics"]["observations"] == len(body["equity"]["strategy"])
    assert body["num_trades"] >= 0
    assert any("lagged" in item or "one bar" in item for item in body["assumptions"])


def test_analytics_modules_wire_up(client):
    volatility = client.post(
        "/api/v1/volatility/analyze",
        json={"ticker": "QLX-BRAVO", "start": "2015-01-01", "windows": [21, 63]},
    )
    assert volatility.status_code == 200
    assert volatility.json()["summary"]["annualized_volatility"] > 0

    risk = client.post("/api/v1/risk/analyze", json={"ticker": "QLX-CHARLIE"})
    assert risk.status_code == 200
    assert len(risk.json()["tail_risk"]) == 2

    mc = client.post(
        "/api/v1/montecarlo/simulate",
        json={"ticker": "QLX-DELTA", "simulations": 200, "seed": 7, "horizon_days": 21},
    )
    assert mc.status_code == 200
    assert mc.json()["seed"] == 7

    portfolio = client.post(
        "/api/v1/portfolio/optimize",
        json={"tickers": ["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE"], "frontier_points": 8},
    )
    assert portfolio.status_code == 200
    assert abs(sum(portfolio.json()["weights"]["max_sharpe"]) - 1.0) < 1e-6

    factors = client.post(
        "/api/v1/factors/regress",
        json={"ticker": "QLX-ECHO", "factors": ["MKT", "SMB", "HML", "RMW", "CMA", "MOM"]},
    )
    assert factors.status_code == 200
    factor_body = factors.json()
    assert [item["factor"] for item in factor_body["loadings"]] == [
        "const",
        "MKT",
        "SMB",
        "HML",
        "RMW",
        "CMA",
        "MOM",
    ]
    assert factor_body["data_notice"]["is_synthetic"] is True
    assert len(factor_body["model_comparison"]["rows"]) >= 4


def test_research_export_roundtrip(client):
    created = client.post(
        "/api/v1/research/experiments",
        json={
            "name": "Integration smoke study",
            "notes": "Written by tests/integration.",
            "ticker": "QLX-ALPHA",
            "strategy": "momentum",
            "start": "2015-01-01",
            "lookback": 126,
            "cost_bps": 10,
        },
    )
    assert created.status_code == 201, created.text
    experiment_id = created.json()["id"]

    csv_response = client.get(f"/api/v1/research/experiments/{experiment_id}/results.csv")
    assert csv_response.status_code == 200
    assert csv_response.text.startswith("date,close,strategy_equity")

    report = client.get(f"/api/v1/research/experiments/{experiment_id}/report.md")
    assert report.status_code == 200
    assert "QuantLab methodology report" in report.text


def test_research_project_manifest_and_bundle(client):
    created = client.post(
        "/api/v1/research/projects",
        json={
            "name": "Live project contract",
            "hypothesis": "Tail risk is sample-dependent in the synthetic demonstration data.",
            "assumptions": ["Synthetic data only."],
            "limitations": ["No inference about real markets."],
        },
    )
    assert created.status_code == 201, created.text
    project_id = created.json()["id"]

    run = client.post(
        f"/api/v1/research/projects/{project_id}/runs/risk",
        json={
            "name": "Live risk run",
            "ticker": "QLX-ALPHA",
            "benchmark": "QLX-BENCH",
            "start": "2018-01-01",
            "end": "2024-12-31",
            "confidences": [0.95, 0.99],
        },
    )
    assert run.status_code == 201, run.text
    run_body = run.json()
    assert run_body["method"] == "risk"
    assert run_body["datasets"][0]["fingerprint"]

    manifest = client.get(run_body["manifest_url"])
    assert manifest.status_code == 200
    manifest_body = manifest.json()
    assert manifest_body["run"]["config"]["confidences"] == [0.95, 0.99]
    assert manifest_body["artifacts"]["results_csv"]["sha256"]
    assert manifest_body["project"]["hypothesis"] == created.json()["hypothesis"]

    report = client.get(run_body["report_url"])
    assert report.status_code == 200
    assert "QuantLab" in report.text
    assert "not investment advice" in report.text.lower()

    bundle = client.get(f"/api/v1/research/projects/{project_id}/bundle.zip")
    assert bundle.status_code == 200
    assert bundle.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
        names = set(archive.namelist())
        assert "project.json" in names
        assert any(name.endswith("-manifest.json") for name in names)
        assert any(name.endswith("-report.md") for name in names)
        stored = json.loads(archive.read("project.json"))
        assert stored["id"] == project_id


def test_validation_rejects_invalid_inputs(client):
    assert client.post("/api/v1/backtest/run", json={"ticker": "QLX-ALPHA", "cost_bps": -1}).status_code == 422
    assert client.post("/api/v1/montecarlo/simulate", json={"ticker": "QLX-ALPHA", "simulations": 1}).status_code == 422
    assert client.get("/api/v1/datasets/QLX-DOES-NOT-EXIST").status_code == 422


@requires_macro_snapshot
def test_macro_snapshot_is_provenanced_and_flagged_as_revised(client):
    body = client.get("/api/v1/macro/status").json()
    assert body["available"] is True
    assert body["status"] == "snapshot_available"
    assert "FRED" in body["provider"]
    assert body["retrieved_at"]
    assert len(body["available_series"]) == 10
    assert any("fixed snapshot" in caveat for caveat in body["caveats"])
    assert any("release timing" in caveat.lower() for caveat in body["caveats"])

    dashboard = client.get(
        "/api/v1/macro/dashboard", params={"series": "CPIAUCSL,UNRATE,T10Y2Y"}
    )
    assert dashboard.status_code == 200, dashboard.text
    dashboard_body = dashboard.json()
    assert "FRED" in dashboard_body["dataset"]["provider"]
    assert dashboard_body["dataset"]["is_synthetic"] is False
    assert len(dashboard_body["series"]) == 3
    assert {item["series_id"] for item in dashboard_body["series"]} == {
        "CPIAUCSL",
        "UNRATE",
        "T10Y2Y",
    }
