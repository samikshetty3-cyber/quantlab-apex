"""Independent checks of the systemic risk laboratory.

The clearing tests use networks whose payments can be solved by hand, so a
regression in the fixed-point iteration shows up as a numerical mismatch rather
than as a plausible-looking chart.
"""

from __future__ import annotations

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core import network
from app.main import app

client = TestClient(app)


def _matrices(nodes, edges):
    return network._build_matrices(nodes, edges)


def _node(node_id, assets=0.0, external=0.0, exposures=None):
    return {
        "id": node_id,
        "name": node_id,
        "kind": "bank",
        "external_assets": assets,
        "external_liabilities": external,
        "asset_class_exposures": exposures or {"credit": 1.0},
        "x": 0.5,
        "y": 0.5,
    }


def test_clearing_pays_in_full_when_assets_are_sufficient():
    liabilities = np.array([[0.0, 100.0], [0.0, 0.0]])
    result = network.clearing(np.array([200.0, 0.0]), np.array([0.0, 0.0]), liabilities)
    assert result["converged"]
    assert result["payments"].tolist() == [100.0, 0.0]
    assert result["shortfall"].tolist() == [0.0, 0.0]
    assert not result["defaults"].any()


def test_clearing_pro_rata_shortfall_is_exact():
    # Bank 1 owes 100 to bank 2 and 50 to the outside sector but holds only 40.
    liabilities = np.array([[0.0, 100.0], [0.0, 0.0]])
    result = network.clearing(np.array([40.0, 0.0]), np.array([50.0, 0.0]), liabilities)
    assert result["payments"][0] == pytest.approx(40.0, abs=1e-9)
    assert result["shortfall"][0] == pytest.approx(110.0, abs=1e-9)
    # 100/150 of the payment goes to the bank, 50/150 to the outside sector.
    assert result["outside_payment"][0] == pytest.approx(40.0 * 50.0 / 150.0, abs=1e-9)
    assert result["payment_ratio"][0] == pytest.approx(40.0 / 150.0, abs=1e-12)
    assert result["defaults"].tolist() == [True, False]


def test_circular_obligations_are_self_fulfilling():
    # Each bank owes the other 100 and neither holds external assets. The
    # greatest fixed point pays both in full: incoming funds finance outgoing.
    liabilities = np.array([[0.0, 100.0], [100.0, 0.0]])
    result = network.clearing(np.array([0.0, 0.0]), np.array([0.0, 0.0]), liabilities)
    assert result["payments"].tolist() == [100.0, 100.0]
    assert not result["defaults"].any()
    # With a 60 asset buffer the solution is unchanged.
    result = network.clearing(np.array([60.0, 0.0]), np.array([0.0, 0.0]), liabilities)
    assert result["payments"].tolist() == [100.0, 100.0]


def test_one_way_chain_uses_incoming_payments():
    # A owes B 100, B owes C 100, C owes the outside sector 50. Each holds 15.
    liabilities = np.array([[0.0, 100.0, 0.0], [0.0, 0.0, 100.0], [0.0, 0.0, 0.0]])
    external = np.array([0.0, 0.0, 50.0])
    assets = np.array([15.0, 15.0, 15.0])
    result = network.clearing(assets, external, liabilities)
    # Funds flow downstream: A has 15, B receives 15 and pays 30, C receives 30
    # and pays 45 of its 50 outside obligation.
    assert result["payments"].tolist() == pytest.approx([15.0, 30.0, 45.0])
    assert result["shortfall"].tolist() == pytest.approx([85.0, 70.0, 5.0])
    assert result["outside_payment"][2] == pytest.approx(45.0)


def test_payments_never_exceed_liabilities_and_converge():
    rng = np.random.default_rng(7)
    for _ in range(30):
        n = 5
        liabilities = rng.uniform(0, 100, size=(n, n))
        np.fill_diagonal(liabilities, 0.0)
        assets = rng.uniform(0, 300, size=n)
        external = rng.uniform(0, 50, size=n)
        result = network.clearing(assets, external, liabilities)
        total = liabilities.sum(axis=1) + external
        assert result["converged"]
        assert np.all(result["payments"] <= total + 1e-8)
        assert np.all(result["payments"] >= -1e-12)
        # Feasibility: payments cannot exceed available assets plus inflows.
        relative = liabilities / np.where(total[:, None] > 0, total[:, None], 1.0)
        assert np.all(result["payments"] <= assets + relative.T @ result["payments"] + 1e-6)


def test_residual_assets_are_non_negative_for_solvent_nodes():
    liabilities = np.array([[0.0, 50.0], [50.0, 0.0]])
    result = network.clearing(np.array([100.0, 100.0]), np.zeros(2), liabilities)
    assert np.all(result["residual_assets"] >= -1e-9)


def test_threshold_contagion_propagates_along_chain():
    # C owes B, B owes A. C defaults first; B and then A absorb the loss.
    liabilities = np.zeros((3, 3))
    liabilities[2, 1] = 100.0
    liabilities[1, 0] = 100.0
    assets = np.array([50.0, 50.0, 50.0])
    external = np.zeros(3)
    initial = np.array([False, False, True])
    result = network.threshold_contagion(assets, external, liabilities, initial, lgd=1.0)
    assert result["defaulted"].all()
    # The seeder is already in default when round 1 starts, so round 1 reports
    # the first *propagated* failure, then A, then a stable round.
    assert result["rounds"][0]["new_defaults"] == [1]
    assert result["rounds"][0]["cumulative_defaults"] == [1, 2]
    assert result["rounds"][1]["new_defaults"] == [0]
    assert result["rounds"][2]["new_defaults"] == []
    assert result["resolved"]


def test_threshold_contagion_stops_when_buffers_absorb_losses():
    # A owes B 100. A defaults first; B's buffer of 1000 absorbs the 60 loss.
    liabilities = np.array([[0.0, 100.0], [0.0, 0.0]])
    assets = np.array([1000.0, 1000.0])
    result = network.threshold_contagion(assets, np.zeros(2), liabilities, np.array([True, False]), lgd=0.6)
    assert not result["defaulted"][1]
    assert result["resolved"]


def test_centrality_of_symmetric_ring_is_uniform():
    liabilities = np.array(
        [
            [0.0, 1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0, 0.0],
            [0.0, 0.0, 0.0, 1.0],
            [1.0, 0.0, 0.0, 0.0],
        ]
    )
    nodes = [_node(chr(65 + i)) for i in range(4)]
    graph = network._graph_metrics(nodes, liabilities)
    values = [row["eigenvector_centrality"] for row in graph["node_metrics"]]
    assert values == pytest.approx([0.25] * 4, abs=1e-9)
    assert graph["density"] == pytest.approx(4 / 12)
    assert graph["hhi_outgoing_exposure"] == pytest.approx(0.25)


def test_star_has_higher_betweenness_at_the_centre():
    liabilities = np.zeros((3, 3))
    liabilities[0, 1] = liabilities[0, 2] = 10.0
    nodes = [_node(chr(65 + i)) for i in range(3)]
    graph = network._graph_metrics(nodes, liabilities)
    between = {row["id"]: row["betweenness_centrality"] for row in graph["node_metrics"]}
    assert between["A"] == pytest.approx(1.0)
    assert between["B"] == pytest.approx(0.0)


def test_shock_only_hits_declared_asset_classes():
    nodes = [
        _node("X", 100.0, 0.0, {"equity": 1.0}),
        _node("Y", 100.0, 0.0, {"rates": 1.0}),
        _node("Z", 100.0, 0.0, {"equity": 0.5, "rates": 0.5}),
    ]
    shocked, detail = network._apply_asset_shock(nodes, np.array([100.0, 100.0, 100.0]), {"equity": -0.4})
    assert shocked.tolist() == pytest.approx([60.0, 100.0, 80.0])
    assert detail[0]["asset_loss"] == pytest.approx(40.0)


def test_simulate_preset_reports_no_defaults_for_ring():
    result = network.simulate(preset="ring-6", shock={"credit": -0.3})
    assert result["network"]["hypothetical"] is True
    assert result["clearing"]["default_count"] == 0
    assert result["clearing"]["converged"]
    assert len(result["network"]["nodes"]) == 6


def test_simulate_star_hub_defaults_under_credit_shock():
    # The hub holds 60% credit exposure on 900 of assets; a 100% credit shock
    # leaves 360, and 300 of peripheral inflows are not enough to cover 700.
    result = network.simulate(preset="star-7", shock={"credit": -1.0})
    assert "HUB" in result["clearing"]["default_ids"]
    hub = next(node for node in result["network"]["nodes"] if node["id"] == "HUB")
    assert hub["payment_ratio"] < 1.0
    per = [node for node in result["network"]["nodes"] if node["id"].startswith("L")]
    assert all(node["payment_ratio"] == pytest.approx(1.0) for node in per)


def test_custom_network_round_trip():
    nodes = [_node("A", 100.0, 10.0), _node("B", 100.0, 10.0)]
    edges = [{"source": "A", "target": "B", "amount": 120.0}]
    result = network.simulate(nodes=nodes, edges=edges, shock={"credit": -0.5})
    assert result["network"]["id"] == "custom"
    assert result["parameters"]["preset"] is None
    assert result["clearing"]["total_liabilities"] == pytest.approx(140.0)


def test_invalid_networks_are_rejected():
    with pytest.raises(network.NetworkError):
        network.simulate(preset="does-not-exist")
    with pytest.raises(network.NetworkError):
        network.simulate(nodes=[_node("A")], edges=[{"source": "A", "target": "B", "amount": 1.0}])
    with pytest.raises(network.NetworkError):
        network.simulate(nodes=[_node("A")], edges=[{"source": "A", "target": "A", "amount": 1.0}])
    with pytest.raises(network.NetworkError):
        network.simulate(nodes=[_node("A")], edges=[], shock={"unknown": -0.1})
    with pytest.raises(network.NetworkError):
        network.simulate(nodes=[_node("A")], edges=[], shock={"equity": 0.2})
    with pytest.raises(network.NetworkError):
        network.simulate(nodes=[_node("A"), _node("A")], edges=[])


def test_compare_returns_one_row_per_preset():
    result = network.compare(shock={"equity": -0.4})
    assert len(result["rows"]) == len(network.PRESETS)
    assert all(row["institutions"] > 0 for row in result["rows"])


def test_api_presets_and_simulation():
    presets = client.get("/api/v1/network/presets")
    assert presets.status_code == 200
    assert len(presets.json()["presets"]) >= 4

    response = client.post(
        "/api/v1/network/simulate",
        json={"preset": "fragile-chain-6", "shock": {"credit": -0.2}, "lgd": 0.8, "model": "threshold"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["contagion"]["model"] == "threshold"
    assert body["assumptions"]

    bad = client.post("/api/v1/network/simulate", json={"preset": "nope"})
    assert bad.status_code == 422


def test_api_compare_and_validation_bounds():
    response = client.post("/api/v1/network/compare", json={"shock": {"equity": -0.3}})
    assert response.status_code == 200
    assert len(response.json()["rows"]) == len(network.PRESETS)

    invalid = client.post("/api/v1/network/simulate", json={"preset": "ring-6", "shock": {"equity": 0.5}})
    assert invalid.status_code == 422
