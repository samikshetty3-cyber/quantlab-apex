"""Research Studio project, run, manifest, and bundle contract tests."""

from __future__ import annotations

import io
import json
import zipfile

import pytest

PROJECT = {
    "name": "Pytest volatility project",
    "hypothesis": "Realized volatility is persistent at daily horizons in the synthetic sample.",
    "description": "Automated contract test; not a substantive research claim.",
    "assumptions": ["Data is synthetic and fixed.", "No transaction costs apply to volatility analysis."],
    "limitations": ["Results do not generalize to real markets."],
}


def _create_project(client) -> str:
    response = client.post("/api/v1/research/projects", json=PROJECT)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["hypothesis"] == PROJECT["hypothesis"]
    assert body["assumptions"] == PROJECT["assumptions"]
    assert body["run_count"] == 0
    return body["id"]


def test_project_validation_and_methods(client):
    invalid = client.post("/api/v1/research/projects", json={**PROJECT, "hypothesis": "short"})
    assert invalid.status_code == 422
    methods = client.get("/api/v1/research/methods").json()["methods"]
    assert {item["id"] for item in methods} == {"backtest", "volatility", "risk", "portfolio"}


def test_all_structured_methods_roundtrip(client):
    project_id = _create_project(client)
    base = {"start": "2020-01-01", "end": "2024-12-31"}

    runs = []
    backtest = client.post(
        f"/api/v1/research/projects/{project_id}/runs/backtest",
        json={**base, "name": "Backtest run", "notes": "baseline", "ticker": "QLX-ALPHA", "strategy": "ma_crossover", "fast_window": 20, "slow_window": 100, "cost_bps": 10},
    )
    assert backtest.status_code == 201, backtest.text
    runs.append(backtest.json())

    volatility = client.post(
        f"/api/v1/research/projects/{project_id}/runs/volatility",
        json={**base, "name": "Volatility run", "notes": "", "ticker": "QLX-ALPHA", "windows": [21, 63]},
    )
    assert volatility.status_code == 201, volatility.text
    runs.append(volatility.json())

    risk = client.post(
        f"/api/v1/research/projects/{project_id}/runs/risk",
        json={**base, "name": "Risk run", "notes": "", "ticker": "QLX-ALPHA", "benchmark": "QLX-BENCH", "confidences": [0.95], "corr_tickers": ["QLX-BRAVO"]},
    )
    assert risk.status_code == 201, risk.text
    runs.append(risk.json())

    portfolio = client.post(
        f"/api/v1/research/projects/{project_id}/runs/portfolio",
        json={**base, "name": "Portfolio run", "notes": "", "tickers": ["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE"], "frontier_points": 10, "max_weight": 0.6},
    )
    assert portfolio.status_code == 201, portfolio.text
    runs.append(portfolio.json())

    assert [run["method"] for run in runs] == ["backtest", "volatility", "risk", "portfolio"]
    project = client.get(f"/api/v1/research/projects/{project_id}").json()
    assert project["run_count"] == 4
    assert len(project["runs"]) == 4

    first = runs[0]
    assert first["config"]["ticker"] == "QLX-ALPHA"
    assert first["datasets"][0]["fingerprint"]
    assert first["metrics"]["total_return"] is not None

    csv_response = client.get(first["results_csv_url"])
    assert csv_response.status_code == 200
    assert csv_response.text.splitlines()[0].startswith("date,")

    report = client.get(first["report_url"])
    assert report.status_code == 200
    assert "## Hypothesis" in report.text
    assert "fingerprint:" in report.text
    assert "not investment advice" in report.text.lower()

    manifest = client.get(first["manifest_url"])
    assert manifest.status_code == 200
    payload = manifest.json()
    assert payload["manifest_version"] == "1.0"
    assert payload["run"]["config"]["fast_window"] == 20
    assert payload["artifacts"]["results_csv"]["sha256"]
    assert "packages" in payload["environment"]
    assert payload["project"]["hypothesis"] == PROJECT["hypothesis"]

    compare = client.get("/api/v1/research/compare", params={"run_ids": ",".join(run["id"] for run in runs)})
    assert compare.status_code == 200
    assert len(compare.json()["runs"]) == 4
    assert "different samples" in compare.json()["warning"].lower()

    bundle = client.get(f"/api/v1/research/projects/{project_id}/bundle.zip")
    assert bundle.status_code == 200
    assert bundle.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(bundle.content)) as archive:
        names = set(archive.namelist())
        assert "project.json" in names
        assert "README.md" in names
        assert any(name.endswith("-report.md") for name in names)
        assert any(name.endswith("-manifest.json") for name in names)
        stored = json.loads(archive.read("project.json"))
        assert stored["id"] == project_id


def test_backtest_run_is_deterministic(client):
    project_id = _create_project(client)
    body = {"start": "2021-01-01", "end": "2024-12-31", "name": "Repro", "notes": "", "ticker": "QLX-BRAVO", "strategy": "momentum", "lookback": 63, "cost_bps": 5}
    first = client.post(f"/api/v1/research/projects/{project_id}/runs/backtest", json=body)
    second = client.post(f"/api/v1/research/projects/{project_id}/runs/backtest", json=body)
    assert first.status_code == second.status_code == 201
    assert first.json()["metrics"] == second.json()["metrics"]
    assert first.json()["datasets"] == second.json()["datasets"]


def test_missing_project_and_run_return_404(client):
    assert client.get("/api/v1/research/projects/doesnotexist").status_code == 404
    assert client.get("/api/v1/research/runs/doesnotexist").status_code == 404
    assert client.post("/api/v1/research/projects/doesnotexist/runs/risk", json={"name": "x", "ticker": "QLX-ALPHA"}).status_code == 404
