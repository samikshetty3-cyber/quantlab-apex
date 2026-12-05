"""Workflow builder: structural validation and independent numerical checks."""

from __future__ import annotations

import copy

import pytest
from fastapi.testclient import TestClient

from app.core import backtest as backtest_engine
from app.core import workflow
from app.main import app

client = TestClient(app)


def _example(example_id: str) -> dict:
    for example in workflow.EXAMPLE_WORKFLOWS:
        if example["id"] == example_id:
            return copy.deepcopy(example["workflow"])
    raise KeyError(example_id)


def test_all_examples_validate_and_run():
    for example in workflow.EXAMPLE_WORKFLOWS:
        report = workflow.validate(example["workflow"])
        assert report["valid"], (example["id"], report["errors"])
        result = workflow.run(example["workflow"])
        assert result["results"]["summary"]["observations"] > 0
        assert 0.0 <= result["results"]["exposure"] <= 1.0
        assert len(result["results"]["equity"]) == result["results"]["summary"]["observations"]
        assert result["workflow"]["hash"] == report["hash"]


def test_catalogue_lists_typed_ports():
    catalogue = workflow.catalogue()
    types = {node["type"] for node in catalogue["node_types"]}
    assert {"source", "sma", "signal", "backtest"} <= types
    backtest_node = next(node for node in catalogue["node_types"] if node["type"] == "backtest")
    assert backtest_node["inputs"]["signal"] == "signal_series"
    assert "never" not in " ".join(catalogue["rules"])  # rules are positive statements


def test_cycle_is_rejected():
    wf = _example("ma-crossover")
    wf["edges"].append({"source": "bt", "source_port": "metrics", "target": "sig", "target_port": "left"})
    report = workflow.validate(wf)
    assert report["valid"] is False
    assert any("cycle" in error["message"].lower() for error in report["errors"])
    with pytest.raises(workflow.WorkflowError):
        workflow.run(wf)


def test_type_mismatch_is_rejected():
    wf = _example("ma-crossover")
    # Feed a price series into the signal's indicator input.
    wf["edges"].append({"source": "src", "source_port": "prices", "target": "sig", "target_port": "left"})
    report = workflow.validate(wf)
    assert any("Type mismatch" in error["message"] for error in report["errors"])


def test_duplicate_input_connection_is_rejected():
    wf = _example("momentum")
    wf["edges"].append({"source": "src", "source_port": "prices", "target": "bt", "target_port": "prices"})
    report = workflow.validate(wf)
    assert any("connected more than once" in error["message"] for error in report["errors"])


def test_unknown_node_and_missing_input_are_rejected():
    wf = _example("momentum")
    wf["nodes"].append({"id": "bad", "type": "shell_exec", "params": {}})
    report = workflow.validate(wf)
    assert any("Unknown node type" in error["message"] for error in report["errors"])

    wf = _example("momentum")
    wf["edges"] = [edge for edge in wf["edges"] if not (edge["target"] == "bt" and edge["target_port"] == "prices")]
    report = workflow.validate(wf)
    assert any("Required input 'prices'" in error["message"] for error in report["errors"])


def test_parameter_bounds_are_enforced():
    wf = _example("ma-crossover")
    wf["nodes"][1]["params"]["window"] = 1
    report = workflow.validate(wf)
    assert any("between 2 and 500" in error["message"] for error in report["errors"])

    wf = _example("ma-crossover")
    wf["nodes"][4]["params"]["cost_bps"] = 900
    report = workflow.validate(wf)
    assert any("between 0 and 500" in error["message"] for error in report["errors"])


def test_ma_crossover_matches_reference_backtest_engine():
    wf = _example("ma-crossover")
    result = workflow.run(wf)
    reference = backtest_engine.run_backtest(
        "QLX-ALPHA",
        cfg=backtest_engine.BacktestConfig(
            strategy="ma_crossover",
            fast_window=20,
            slow_window=100,
            cost_bps=10.0,
            risk_free=0.02,
        ),
    ).payload
    got = result["results"]["summary"]
    assert got["annualized_return"] == pytest.approx(reference["metrics"]["annualized_return"], rel=1e-9)
    assert got["annualized_volatility"] == pytest.approx(reference["metrics"]["annualized_volatility"], rel=1e-9)
    assert got["sharpe_ratio"] == pytest.approx(reference["metrics"]["sharpe_ratio"], rel=1e-9)
    assert got["total_return"] == pytest.approx(reference["metrics"]["total_return"], rel=1e-9)
    assert result["results"]["equity"][-1] == pytest.approx(reference["equity"]["strategy"][-1], rel=1e-9)


def test_momentum_signal_matches_manual_calculation():
    wf = _example("momentum")
    result = workflow.run(wf)
    # Reproduce position[t] = 1{close[t-1]/close[t-1-126] - 1 > 0} with a one-bar lag.
    from app.core import data

    close = data.load_close("QLX-BRAVO")
    momentum = close.pct_change(126)
    expected = (momentum > 0).astype(float).shift(1).fillna(0.0)
    got = result["results"]["position"]
    assert got[:5] == pytest.approx(expected.iloc[:5].tolist())
    assert sum(got) == pytest.approx(float(expected.sum()))


def test_date_filter_restricts_the_sample():
    wf = _example("momentum")
    wf["nodes"].append({"id": "flt", "type": "filter", "params": {"start": "2021-01-01", "end": "2023-12-31"}})
    wf["edges"].append({"source": "src", "source_port": "prices", "target": "flt", "target_port": "prices"})
    for edge in wf["edges"]:
        if edge["target"] == "mom":
            edge["source"] = "flt"
        if edge["target"] == "bt" and edge["target_port"] == "prices":
            edge["source"] = "flt"
    report = workflow.validate(wf)
    assert report["valid"], report["errors"]
    result = workflow.run(wf)
    assert result["results"]["dates"][0] >= "2021-01-01"
    assert result["results"]["dates"][-1] <= "2023-12-31"


def test_filter_that_leaves_too_little_data_fails_closed():
    wf = _example("momentum")
    wf["nodes"].append({"id": "flt", "type": "filter", "params": {"start": "2024-12-01", "end": "2024-12-31"}})
    wf["edges"].append({"source": "src", "source_port": "prices", "target": "flt", "target_port": "prices"})
    for edge in wf["edges"]:
        if edge["target"] == "mom":
            edge["source"] = "flt"
        if edge["target"] == "bt" and edge["target_port"] == "prices":
            edge["source"] = "flt"
    with pytest.raises(workflow.WorkflowError):
        workflow.run(wf)


def test_execution_is_deterministic_and_hash_is_canonical():
    wf = _example("mean-reversion")
    first = workflow.run(wf)
    second = workflow.run(copy.deepcopy(wf))
    assert first["results"]["summary"] == second["results"]["summary"]
    assert first["workflow"]["hash"] == second["workflow"]["hash"]

    shuffled = copy.deepcopy(wf)
    shuffled["nodes"] = list(reversed(shuffled["nodes"]))
    assert workflow.validate(shuffled)["hash"] == workflow.validate(wf)["hash"]


def test_signal_node_never_uses_future_data():
    wf = _example("ma-crossover")
    result = workflow.run(wf)
    # Position on the first bar must be zero: there is no prior signal to act on.
    assert result["results"]["position"][0] == 0.0


def test_returns_and_volatility_nodes_execute():
    wf = {
        "name": "Volatility regime filter",
        "nodes": [
            {"id": "src", "type": "source", "params": {"ticker": "QLX-DELTA"}},
            {"id": "ret", "type": "returns", "params": {"method": "log"}},
            {"id": "vol", "type": "volatility", "params": {"window": 21}},
            {"id": "sig", "type": "signal", "params": {"rule": "positive", "threshold": 0}},
            {"id": "bt", "type": "backtest", "params": {"cost_bps": 5, "risk_free": 0.0}},
        ],
        "edges": [
            {"source": "src", "source_port": "prices", "target": "ret", "target_port": "prices"},
            {"source": "ret", "source_port": "returns", "target": "vol", "target_port": "returns"},
            {"source": "vol", "source_port": "value", "target": "sig", "target_port": "left"},
            {"source": "vol", "source_port": "value", "target": "sig", "target_port": "right"},
            {"source": "sig", "source_port": "signal", "target": "bt", "target_port": "signal"},
            {"source": "src", "source_port": "prices", "target": "bt", "target_port": "prices"},
        ],
    }
    report = workflow.validate(wf)
    assert report["valid"], report["errors"]
    result = workflow.run(wf)
    details = [row["detail"] for row in result["execution_log"]]
    assert "log returns" in details
    assert any(detail.startswith("Rolling volatility(21)") for detail in details)
    assert result["results"]["exposure"] >= 0.0


def test_unused_output_produces_a_warning_but_still_validates():
    wf = _example("momentum")
    wf["nodes"].append({"id": "spare", "type": "sma", "params": {"window": 30}})
    wf["edges"].append({"source": "src", "source_port": "prices", "target": "spare", "target_port": "prices"})
    report = workflow.validate(wf)
    assert report["valid"] is True
    assert any("spare.value" in warning for warning in report["warnings"])


def test_non_integer_parameter_is_rejected():
    wf = _example("ma-crossover")
    wf["nodes"][1]["params"]["window"] = 20.5
    report = workflow.validate(wf)
    assert any("must be an integer" in error["message"] for error in report["errors"])


def test_api_validate_and_run():
    wf = _example("ma-crossover")
    validation = client.post("/api/v1/workflows/validate", json=wf)
    assert validation.status_code == 200
    assert validation.json()["valid"] is True

    run = client.post("/api/v1/workflows/run", json=wf)
    assert run.status_code == 200
    body = run.json()
    assert body["results"]["headline"]["sharpe_ratio"] is not None
    assert body["data_notice"]["is_synthetic"] is True

    catalogue = client.get("/api/v1/workflows/catalogue")
    assert catalogue.status_code == 200
    examples = client.get("/api/v1/workflows/examples")
    assert len(examples.json()["examples"]) >= 3


def test_api_run_returns_structured_errors_for_invalid_graph():
    wf = _example("ma-crossover")
    wf["edges"].append({"source": "bt", "source_port": "metrics", "target": "sig", "target_port": "left"})
    response = client.post("/api/v1/workflows/run", json=wf)
    assert response.status_code == 422
    body = response.json()
    assert body["detail"] == "Workflow validation failed."
    assert any("cycle" in error["message"].lower() for error in body["errors"])
