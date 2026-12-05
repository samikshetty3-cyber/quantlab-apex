"""Tests for deterministic research diagnostics."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core import diagnostics
from app.main import app

client = TestClient(app)


def _audit(**overrides):
    kwargs = {"ticker": "QLX-ALPHA", "strategy": "ma_crossover", "cost_bps": 10.0, "signal_lag": 1}
    kwargs.update(overrides)
    return diagnostics.audit(**kwargs)


def test_baseline_audit_reports_all_checks_and_synthetic_provenance():
    result = _audit()
    checks = {row["check"] for row in result["checks"]}
    assert "look_ahead" in checks and "provenance" in checks and "multiple_testing" in checks
    assert result["scorecard"]["checks_run"] == len(result["checks"])
    assert result["scorecard"]["checks_passed"] <= result["scorecard"]["checks_run"]
    assert any(row["check"] == "provenance" and "synthetic" in row["title"].lower() for row in result["findings"])
    assert result["dataset"]["is_synthetic"] is True
    assert result["scorecard"]["not_a_validation_score"]


def test_zero_lag_is_critical_and_blocks_the_verdict():
    result = _audit(signal_lag=0)
    finding = next(row for row in result["findings"])
    assert finding["check"] == "look_ahead"
    assert finding["severity"] == "critical"
    assert result["scorecard"]["verdict"] == "Blocking issues found"
    assert result["scorecard"]["severity_counts"]["critical"] == 1


def test_zero_costs_and_trial_count_raise_findings():
    result = _audit(cost_bps=0.0, parameter_trials=250)
    by_check = {row["check"]: row for row in result["findings"]}
    assert by_check["transaction_costs"]["severity"] == "high"
    assert by_check["multiple_testing"]["severity"] == "high"
    assert by_check["multiple_testing"]["evidence"].startswith("250 configurations")


def test_deflated_sharpe_is_only_computed_with_trial_sharpes():
    without = _audit(parameter_trials=10)
    assert "note" in without["selection"]
    assert "deflated_sharpe_ratio" not in without["selection"]

    with_trials = _audit(parameter_trials=10, trial_sharpes=[0.1, 0.3, 0.5, 0.2, 0.0, -0.1, 0.4, 0.25, 0.15, 0.05])
    assert 0.0 <= with_trials["selection"]["deflated_sharpe_ratio"] <= 1.0
    assert with_trials["selection"]["trials"] == 10


def test_overlapping_train_and_test_windows_are_critical():
    result = _audit(
        train_start="2020-01-01",
        train_end="2022-12-31",
        test_start="2022-06-01",
        test_end="2023-12-31",
    )
    finding = next(row for row in result["findings"] if row["check"] == "train_test_separation")
    assert finding["severity"] == "critical"
    assert "not after" in finding["evidence"]


def test_declared_out_of_sample_without_dates_is_flagged():
    result = _audit(stated_out_of_sample=True)
    finding = next(row for row in result["findings"] if row["check"] == "train_test_separation")
    assert finding["severity"] == "high"


def test_audit_includes_undetectable_risks_and_method():
    result = _audit()
    assert len(result["undetectable_risks"]) >= 5
    assert "Jarque" in result["method"]
    assert result["sample"]["observations"] > 0
    for key in (
        "mean_daily_return",
        "daily_volatility",
        "annualized_volatility",
        "effective_sample",
    ):
        assert result["sample"][key] is not None


def test_short_sample_triggers_sample_size_finding():
    result = diagnostics.audit(
        ticker="QLX-ALPHA",
        start="2024-01-01",
        end="2024-03-31",
        minimum_observations=252,
    )
    checks = {row["check"]: row for row in result["checks"]}
    assert checks["sample_size"]["passed"] is False


def test_api_audit_contract():
    response = client.post(
        "/api/v1/diagnostics/audit",
        json={"ticker": "QLX-BRAVO", "cost_bps": 0, "signal_lag": 0, "parameter_trials": 3},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ticker"] == "QLX-BRAVO"
    assert body["scorecard"]["verdict"] == "Blocking issues found"
    assert body["data_notice"]["is_synthetic"] is True


def test_api_audit_rejects_out_of_range_values():
    response = client.post("/api/v1/diagnostics/audit", json={"ticker": "QLX-ALPHA", "signal_lag": 9})
    assert response.status_code == 422
    response = client.post("/api/v1/diagnostics/audit", json={"ticker": "QLX-ALPHA", "parameter_trials": 0})
    assert response.status_code == 422
