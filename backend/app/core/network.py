"""Systemic risk laboratory: financial networks, clearing, and contagion.

Everything in this module operates on **hypothetical** networks. The bundled
presets are illustrative constructions whose numbers were chosen to be easy to
check by hand; they are not estimates of any real institution's exposures.

Two distinct models are implemented and kept separate because they answer
different questions.

1. Eisenberg–Noe (2001) clearing
   ------------------------------
   Nodes ``i = 1..n`` have external assets ``a_i >= 0`` and nominal liabilities
   ``pbar_i = sum_j L_ij + d_i`` where ``L_ij`` is what ``i`` owes ``j`` and
   ``d_i`` is what ``i`` owes the outside sector. Define the relative liability
   matrix ``Pi_ij = L_ij / pbar_i``. A clearing payment vector ``p`` satisfies

       p = min(pbar, a + Pi^T p)      (componentwise)

   The map is monotone and the iteration started at ``pbar`` decreases
   monotonically to the greatest fixed point, which is the economically
   relevant solution (Eisenberg & Noe, "Systemic Risk in Financial Systems",
   Management Science 47(2), 2001). Payments are pro-rata: the outside sector
   receives ``d_i / pbar_i`` of each unit ``i`` actually pays.

2. Threshold contagion (a deliberately simpler stress heuristic)
   -------------------------------------------------------------
   Each node starts with a capital buffer ``c_i = a_i - d_i`` (external assets
   net of outside liabilities). A node defaults when cumulative credit losses
   from already-defaulted counterparties exceed that buffer. Losses use a
   constant loss-given-default ``lgd``. This is an iterative, round-based
   process, not a general equilibrium: it ignores market clearing, price
   feedback, and any behavioural response. It is included because it makes the
   propagation path visible round by round.

Neither model predicts real crises. Both require exposure data that is not
publicly available at this granularity, and both omit funding runs, fire sales,
collateral chains, and central-bank intervention.
"""

from __future__ import annotations

from collections import deque

import numpy as np

TOL = 1e-12
MAX_ITER = 5_000
ASSET_CLASSES = ("equity", "rates", "credit", "real_estate", "commodities")


# --------------------------------------------------------------------------- #
# Hypothetical presets
# --------------------------------------------------------------------------- #
def _node(
    node_id: str,
    name: str,
    kind: str,
    external_assets: float,
    external_liabilities: float,
    exposures: dict[str, float],
    x: float,
    y: float,
) -> dict:
    total = sum(exposures.values())
    if total > 0:
        exposures = {key: value / total for key, value in exposures.items()}
    return {
        "id": node_id,
        "name": name,
        "kind": kind,
        "external_assets": float(external_assets),
        "external_liabilities": float(external_liabilities),
        "asset_class_exposures": {key: float(exposures.get(key, 0.0)) for key in ASSET_CLASSES},
        "x": float(x),
        "y": float(y),
    }


def _circle_positions(ids: list[str], radius: float = 0.38) -> dict[str, tuple[float, float]]:
    import math

    out = {}
    for index, node_id in enumerate(ids):
        angle = (2 * math.pi * index / max(1, len(ids))) - math.pi / 2
        out[node_id] = (0.5 + radius * math.cos(angle), 0.5 + radius * math.sin(angle))
    return out


def _circle_nodes(specs: list[tuple], prefix: str) -> list[dict]:
    positions = _circle_positions([f"{prefix}{i + 1}" for i in range(len(specs))])
    nodes = []
    for index, (name, assets, liabilities, exposures) in enumerate(specs):
        node_id = f"{prefix}{index + 1}"
        x, y = positions[node_id]
        nodes.append(_node(node_id, name, "bank", assets, liabilities, exposures, x, y))
    return nodes


def _preset_ring() -> dict:
    specs = [
        (f"Bank {i + 1}", 60.0, 20.0, {"credit": 0.5, "rates": 0.3, "equity": 0.2})
        for i in range(6)
    ]
    nodes = _circle_nodes(specs, "R")
    edges = [
        {"source": f"R{i + 1}", "target": f"R{(i + 1) % 6 + 1}", "amount": 100.0}
        for i in range(6)
    ]
    return {
        "id": "ring-6",
        "label": "Ring of six banks",
        "description": (
            "Each bank owes the next 100 in a closed ring. With 60 of external assets and 20 of "
            "outside funding every bank is solvent, and circular payments are self-fulfilling: "
            "the clearing solution pays every liability in full."
        ),
        "nodes": nodes,
        "edges": edges,
        "check": "No defaults even at large shocks unless external assets fall below 20",
    }


def _preset_star() -> dict:
    nodes = [
        _node("HUB", "Central clearing bank", "bank", 900.0, 100.0, {"credit": 0.6, "rates": 0.4}, 0.5, 0.5)
    ]
    edges = []
    positions = _circle_positions([f"L{i + 1}" for i in range(6)])
    for index in range(6):
        node_id = f"L{index + 1}"
        x, y = positions[node_id]
        nodes.append(
            _node(
                node_id,
                f"Peripheral bank {index + 1}",
                "bank",
                30.0,
                5.0,
                {"credit": 0.4, "equity": 0.4, "real_estate": 0.2},
                x,
                y,
            )
        )
        # The hub funds itself from the peripherals; peripherals hold claims on the hub.
        edges.append({"source": "HUB", "target": node_id, "amount": 100.0})
        edges.append({"source": node_id, "target": "HUB", "amount": 50.0})
    return {
        "id": "star-7",
        "label": "Star with a central clearer",
        "description": (
            "One hub owes 100 to each of six peripherals while each peripheral owes the hub 50. "
            "A shock to the hub's credit book defaults the hub first; peripherals only fail if "
            "their own buffers are thinner than the loss on their hub claim."
        ),
        "nodes": nodes,
        "edges": edges,
        "check": "Hub defaults alone for a 50% equity shock; peripherals survive on their buffers",
    }


def _preset_chain() -> dict:
    specs = [
        (f"Link {i + 1}", 15.0, 10.0, {"credit": 0.7, "rates": 0.3})
        for i in range(6)
    ]
    nodes = _circle_nodes(specs, "C")
    edges = [{"source": f"C{i + 1}", "target": f"C{i + 2}", "amount": 100.0} for i in range(5)]
    return {
        "id": "fragile-chain-6",
        "label": "Fragile funding chain",
        "description": (
            "Six thinly capitalised banks in a line. The last bank has no incoming payment, so it "
            "can only pay what its own assets allow; the shortfall then travels backwards up the "
            "chain one node at a time. This is the clearest illustration of why topology matters."
        ),
        "nodes": nodes,
        "edges": edges,
        "check": "A single shock at the end of the chain propagates to every upstream node",
    }


def _preset_core_periphery() -> dict:
    nodes = []
    edges = []
    core = ["K1", "K2", "K3"]
    periphery = [f"P{i + 1}" for i in range(6)]
    positions = _circle_positions(core + periphery)
    for index, node_id in enumerate(core):
        x, y = positions[node_id]
        nodes.append(
            _node(node_id, f"Core institution {index + 1}", "bank", 420.0, 120.0, {"credit": 0.5, "rates": 0.3, "equity": 0.2}, x, y)
        )
    for index, node_id in enumerate(periphery):
        x, y = positions[node_id]
        nodes.append(
            _node(node_id, f"Peripheral institution {index + 1}", "bank", 45.0, 10.0, {"credit": 0.6, "real_estate": 0.4}, x, y)
        )
    for source in core:
        for target in core:
            if source != target:
                edges.append({"source": source, "target": target, "amount": 120.0})
    for index, node_id in enumerate(periphery):
        hub = core[index % len(core)]
        edges.append({"source": hub, "target": node_id, "amount": 60.0})
        edges.append({"source": node_id, "target": hub, "amount": 25.0})
    return {
        "id": "core-periphery-9",
        "label": "Core–periphery market",
        "description": (
            "Three densely interconnected core institutions fund six peripherals. The core is "
            "exposed both directly to outside shocks and indirectly to each other, so losses "
            "concentrate there even when periphery exposures are small."
        ),
        "nodes": nodes,
        "edges": edges,
        "check": "Core losses dominate total system shortfall; periphery buffers absorb their own shocks",
    }


def _preset_heterogeneous() -> dict:
    nodes = [
        _node("H1", "Diversified bank", "bank", 300.0, 60.0, {"credit": 0.4, "rates": 0.3, "equity": 0.2, "real_estate": 0.1}, 0.28, 0.28),
        _node("H2", "Mortgage lender", "bank", 160.0, 40.0, {"real_estate": 0.8, "credit": 0.2}, 0.72, 0.24),
        _node("H3", "Rates dealer", "bank", 220.0, 30.0, {"rates": 0.85, "credit": 0.15}, 0.5, 0.5),
        _node("H4", "Equity fund", "fund", 120.0, 25.0, {"equity": 0.9, "credit": 0.1}, 0.24, 0.74),
        _node("H5", "Credit specialist", "bank", 180.0, 55.0, {"credit": 0.8, "rates": 0.2}, 0.76, 0.76),
        _node("H6", "Regional bank", "bank", 90.0, 15.0, {"credit": 0.5, "real_estate": 0.5}, 0.5, 0.88),
    ]
    edges = [
        {"source": "H1", "target": "H3", "amount": 70.0},
        {"source": "H1", "target": "H5", "amount": 45.0},
        {"source": "H2", "target": "H1", "amount": 60.0},
        {"source": "H2", "target": "H6", "amount": 25.0},
        {"source": "H3", "target": "H1", "amount": 50.0},
        {"source": "H3", "target": "H5", "amount": 30.0},
        {"source": "H4", "target": "H1", "amount": 35.0},
        {"source": "H4", "target": "H2", "amount": 20.0},
        {"source": "H5", "target": "H3", "amount": 40.0},
        {"source": "H5", "target": "H6", "amount": 15.0},
        {"source": "H6", "target": "H2", "amount": 18.0},
    ]
    return {
        "id": "heterogeneous-6",
        "label": "Heterogeneous institutions",
        "description": (
            "Two banks, a rates dealer, an equity fund and two specialists with very different "
            "asset-class exposures. A common asset shock hits them asymmetrically, which is the "
            "point: identical shock, different losses, because portfolios differ."
        ),
        "nodes": nodes,
        "edges": edges,
        "check": "An equity shock hurts H4 most and a rates shock hurts H3 most",
    }


PRESETS: dict[str, dict] = {
    preset["id"]: preset
    for preset in (
        _preset_ring(),
        _preset_star(),
        _preset_chain(),
        _preset_core_periphery(),
        _preset_heterogeneous(),
    )
}


def list_presets() -> dict:
    return {
        "presets": [
            {
                "id": preset["id"],
                "label": preset["label"],
                "description": preset["description"],
                "nodes": len(preset["nodes"]),
                "edges": len(preset["edges"]),
                "check": preset["check"],
            }
            for preset in PRESETS.values()
        ],
        "asset_classes": list(ASSET_CLASSES),
        "notice": HYPOTHETICAL_NOTICE,
    }


HYPOTHETICAL_NOTICE = (
    "All networks in this module are hypothetical constructions. No interbank exposure data is "
    "used, inferred, or implied. Results illustrate model mechanics and cannot be used to assess "
    "the resilience of any real institution or market."
)

ASSUMPTIONS = [
    "Exposures are point-in-time nominal amounts with no maturity, collateral, netting, or seniority structure.",
    "External assets are treated as immediately available at face value in the clearing model; no fire-sale discount or liquidity horizon is applied there.",
    "The clearing model assumes a single liability network and pro-rata recovery, with no bankruptcy costs, resolution stays, or central-bank liquidity.",
    "Threshold contagion uses a constant loss-given-default and a static capital buffer; banks do not raise capital, sell assets, or reduce lending.",
    "Correlated shocks are applied as independent asset-class moves through self-declared portfolio weights, not estimated from market data.",
    "Results are deterministic for a given network, shock, and parameter set; no Monte Carlo sampling is used.",
]


# --------------------------------------------------------------------------- #
# Validation helpers
# --------------------------------------------------------------------------- #
class NetworkError(ValueError):
    """Raised for structurally invalid networks or parameters."""


def _build_matrices(nodes: list[dict], edges: list[dict]) -> tuple[list[str], np.ndarray, np.ndarray, np.ndarray]:
    ids = [node["id"] for node in nodes]
    if len(set(ids)) != len(ids):
        raise NetworkError("Node identifiers must be unique.")
    index = {node_id: i for i, node_id in enumerate(ids)}
    n = len(ids)
    assets = np.array([max(0.0, float(node["external_assets"])) for node in nodes], dtype=float)
    external = np.array([max(0.0, float(node["external_liabilities"])) for node in nodes], dtype=float)
    liabilities = np.zeros((n, n), dtype=float)
    for edge in edges:
        source = str(edge.get("source", ""))
        target = str(edge.get("target", ""))
        if source not in index or target not in index:
            raise NetworkError(f"Edge references an unknown node: {source} -> {target}.")
        if source == target:
            raise NetworkError("Self-lending is not allowed; remove the self-loop.")
        amount = float(edge.get("amount", 0.0))
        if not np.isfinite(amount) or amount < 0:
            raise NetworkError("Exposure amounts must be finite and non-negative.")
        liabilities[index[source], index[target]] += amount
    if n == 0:
        raise NetworkError("A network needs at least one node.")
    if n > 40:
        raise NetworkError("At most 40 institutions are supported in the interactive laboratory.")
    return ids, assets, external, liabilities


def _centrality(weights: np.ndarray) -> dict[str, float]:
    """Eigenvector centrality of the undirected, exposure-weighted network.

    Power iteration on ``W + W^T`` with L2 renormalisation; converges for any
    non-negative irreducible-ish matrix, and we fall back to a uniform vector if
    the graph has no edges.
    """
    n = weights.shape[0]
    adjacency = weights + weights.T
    if adjacency.sum() <= 0:
        return {str(i): (1.0 / n if n else 0.0) for i in range(n)}
    vector = np.full(n, 1.0 / n)
    for _ in range(1_000):
        updated = adjacency @ vector
        norm = np.linalg.norm(updated)
        if norm <= 0:
            break
        updated = updated / norm
        if np.max(np.abs(updated - vector)) < 1e-14:
            vector = updated
            break
        vector = updated
    total = vector.sum()
    if total > 0:
        vector = vector / total
    return {str(i): float(value) for i, value in enumerate(vector)}


def _betweenness(weights: np.ndarray) -> np.ndarray:
    """Brandes betweenness on the unweighted undirected graph (n <= 40)."""
    n = weights.shape[0]
    adjacency = [[j for j in range(n) if weights[i, j] > 0 or weights[j, i] > 0] for i in range(n)]
    centrality = np.zeros(n, dtype=float)
    for source in range(n):
        stack: list[int] = []
        predecessors: list[list[int]] = [[] for _ in range(n)]
        sigma = np.zeros(n)
        sigma[source] = 1.0
        distance = np.full(n, -1, dtype=int)
        distance[source] = 0
        queue = deque([source])
        while queue:
            vertex = queue.popleft()
            stack.append(vertex)
            for neighbour in adjacency[vertex]:
                if distance[neighbour] < 0:
                    distance[neighbour] = distance[vertex] + 1
                    queue.append(neighbour)
                if distance[neighbour] == distance[vertex] + 1:
                    sigma[neighbour] += sigma[vertex]
                    predecessors[neighbour].append(vertex)
        delta = np.zeros(n)
        while stack:
            vertex = stack.pop()
            for predecessor in predecessors[vertex]:
                if sigma[vertex] > 0:
                    delta[predecessor] += (sigma[predecessor] / sigma[vertex]) * (1.0 + delta[vertex])
            if vertex != source:
                centrality[vertex] += delta[vertex]
    centrality /= 2.0
    scale = (n - 1) * (n - 2) / 2.0 if n > 2 else 1.0
    return centrality / scale if scale > 0 else centrality


def _graph_metrics(nodes: list[dict], liabilities: np.ndarray) -> dict:
    n = len(nodes)
    outgoing = liabilities.sum(axis=1)
    incoming = liabilities.sum(axis=0)
    total_exposure = float(liabilities.sum())
    degree_out = [int(np.sum(liabilities[i, :] > 0)) for i in range(n)]
    degree_in = [int(np.sum(liabilities[:, i] > 0)) for i in range(n)]
    eigen = _centrality(liabilities)
    between = _betweenness(liabilities)
    node_metrics = []
    for i, node in enumerate(nodes):
        node_metrics.append(
            {
                "id": node["id"],
                "degree_out": degree_out[i],
                "degree_in": degree_in[i],
                "weighted_out": float(outgoing[i]),
                "weighted_in": float(incoming[i]),
                "eigenvector_centrality": float(eigen[str(i)]),
                "betweenness_centrality": float(between[i]),
                "net_exposure": float(incoming[i] - outgoing[i]),
            }
        )
    shares = outgoing[outgoing > 0] / outgoing.sum() if outgoing.sum() > 0 else np.array([])
    hhi_out = float(np.sum(shares**2)) if shares.size else 0.0
    top_shares = np.sort(outgoing)[::-1][:5]
    top5 = float(top_shares.sum() / outgoing.sum()) if outgoing.sum() > 0 else 0.0
    density = float(np.count_nonzero(liabilities) / (n * (n - 1))) if n > 1 else 0.0
    return {
        "node_metrics": node_metrics,
        "total_interbank_exposure": total_exposure,
        "density": density,
        "edges": int(np.count_nonzero(liabilities)),
        "hhi_outgoing_exposure": hhi_out,
        "top5_outgoing_share": top5,
        "max_degree_out": max(degree_out) if degree_out else 0,
        "mean_degree_out": float(np.mean(degree_out)) if degree_out else 0.0,
        "degree_out_distribution": {str(k): degree_out.count(k) for k in sorted(set(degree_out))},
        "notes": [
            "Centrality is computed on the exposure-weighted undirected graph; betweenness ignores weights.",
            "Concentration measures use outgoing interbank liabilities, not total balance-sheet size.",
        ],
    }


# --------------------------------------------------------------------------- #
# Eisenberg–Noe clearing
# --------------------------------------------------------------------------- #
def clearing(
    assets: np.ndarray,
    external: np.ndarray,
    liabilities: np.ndarray,
    *,
    tol: float = 1e-10,
    max_iter: int = MAX_ITER,
) -> dict:
    """Greatest fixed point of the Eisenberg–Noe payment map."""
    n = assets.shape[0]
    total = liabilities.sum(axis=1) + external
    with np.errstate(divide="ignore", invalid="ignore"):
        relative = np.where(total[:, None] > 0, liabilities / np.where(total[:, None] > 0, total[:, None], 1.0), 0.0)
    payments = total.copy()
    iterations = 0
    converged = False
    for iterations in range(1, max_iter + 1):
        inflow = relative.T @ payments
        updated = np.minimum(total, assets + inflow)
        if np.max(np.abs(updated - payments), initial=0.0) <= tol:
            payments = updated
            converged = True
            break
        payments = updated
    shortfall = np.maximum(total - payments, 0.0)
    ratio = np.where(total > 0, payments / np.where(total > 0, total, 1.0), 1.0)
    defaults = shortfall > max(tol, 1e-9)
    outside_payment = np.where(total > 0, payments * (external / np.where(total > 0, total, 1.0)), 0.0)
    residual = assets + (relative.T @ payments) - payments
    return {
        "payments": payments,
        "total_liabilities": total,
        "shortfall": shortfall,
        "payment_ratio": ratio,
        "defaults": defaults,
        "outside_payment": outside_payment,
        "residual_assets": residual,
        "iterations": iterations,
        "converged": converged,
        "tol": tol,
    }


# --------------------------------------------------------------------------- #
# Contagion
# --------------------------------------------------------------------------- #
def threshold_contagion(
    assets: np.ndarray,
    external: np.ndarray,
    liabilities: np.ndarray,
    initial_defaults: np.ndarray,
    *,
    lgd: float = 0.6,
    max_rounds: int = 20,
) -> dict:
    """Round-based default cascade driven by credit losses on defaulted claims."""
    n = assets.shape[0]
    buffers = assets - external
    defaulted = initial_defaults.copy()
    cumulative_losses = np.zeros(n)
    rounds = []
    for round_index in range(1, max_rounds + 1):
        newly_defaulted: list[int] = []
        losses = cumulative_losses.copy()
        for i in range(n):
            if defaulted[i]:
                continue
            exposure_to_defaulted = float(np.sum(liabilities[defaulted, i]))
            losses[i] = exposure_to_defaulted * lgd
            if losses[i] > max(buffers[i], 0.0) + TOL and exposure_to_defaulted > 0:
                newly_defaulted.append(i)
        for i in newly_defaulted:
            defaulted[i] = True
        cumulative_losses = losses
        rounds.append(
            {
                "round": round_index,
                "new_defaults": [int(i) for i in newly_defaulted],
                "cumulative_defaults": [int(i) for i in np.flatnonzero(defaulted)],
                "cumulative_default_count": int(defaulted.sum()),
                "total_credit_losses": float(np.sum(losses)),
            }
        )
        if not newly_defaulted:
            break
    return {
        "defaulted": defaulted,
        "rounds": rounds,
        "credit_losses": cumulative_losses,
        "buffers": buffers,
        "resolved": not bool(rounds[-1]["new_defaults"]) if rounds else True,
    }


def _apply_asset_shock(nodes: list[dict], assets: np.ndarray, shock: dict[str, float]) -> tuple[np.ndarray, list[dict]]:
    shocked = assets.copy()
    detail = []
    for i, node in enumerate(nodes):
        weights = node.get("asset_class_exposures") or {}
        weighted = sum(float(weights.get(key, 0.0)) * float(shock.get(key, 0.0)) for key in ASSET_CLASSES)
        change = float(assets[i]) * max(-1.0, min(0.0, weighted))
        shocked[i] = max(0.0, assets[i] + change)
        detail.append(
            {
                "id": node["id"],
                "weighted_shock": weighted,
                "asset_loss": float(-change),
                "assets_before": float(assets[i]),
                "assets_after": float(shocked[i]),
            }
        )
    return shocked, detail


def _initial_threshold_defaults(assets: np.ndarray, external: np.ndarray, shock_detail: list[dict]) -> np.ndarray:
    buffers = assets - external
    defaults = np.zeros(assets.shape[0], dtype=bool)
    for i, row in enumerate(shock_detail):
        # Insolvent before any shock, or the shock exceeds the buffer.
        defaults[i] = buffers[i] < -TOL or row["asset_loss"] > max(float(buffers[i]), 0.0) + TOL
    return defaults


def simulate(
    *,
    preset: str = "ring-6",
    nodes: list[dict] | None = None,
    edges: list[dict] | None = None,
    shock: dict[str, float] | None = None,
    lgd: float = 0.6,
    model: str = "clearing",
) -> dict:
    if preset not in PRESETS and nodes is None:
        raise NetworkError(f"Unknown preset '{preset}'.")
    base = PRESETS[preset] if nodes is None else {"id": "custom", "label": "Custom network", "description": "User-defined hypothetical network.", "nodes": nodes, "edges": edges or []}
    node_list = base["nodes"]
    ids, assets, external, liabilities = _build_matrices(node_list, base["edges"])
    if not 0.0 <= lgd <= 1.0:
        raise NetworkError("Loss-given-default must be between 0 and 1.")
    if model not in {"clearing", "threshold"}:
        raise NetworkError("model must be 'clearing' or 'threshold'.")
    shocks = {key: float(value) for key, value in (shock or {}).items()}
    unknown = set(shocks) - set(ASSET_CLASSES)
    if unknown:
        raise NetworkError(f"Unknown asset class shock: {', '.join(sorted(unknown))}.")
    if any(value > 0 or value < -1 for value in shocks.values()):
        raise NetworkError("Asset-class shocks must be between -100% and 0%.")

    shocked_assets, shock_detail = _apply_asset_shock(node_list, assets, shocks)
    clear = clearing(shocked_assets, external, liabilities)
    initial = _initial_threshold_defaults(shocked_assets, external, shock_detail)
    contagion = threshold_contagion(shocked_assets, external, liabilities, initial, lgd=lgd)

    graph = _graph_metrics(node_list, liabilities)
    index = {node_id: i for i, node_id in enumerate(ids)}
    metric_by_id = {row["id"]: row for row in graph["node_metrics"]}

    node_payload = []
    for i, node in enumerate(node_list):
        node_payload.append(
            {
                "id": node["id"],
                "name": node["name"],
                "kind": node.get("kind", "bank"),
                "x": float(node.get("x", 0.5)),
                "y": float(node.get("y", 0.5)),
                "external_assets": float(assets[i]),
                "external_assets_after_shock": float(shocked_assets[i]),
                "external_liabilities": float(external[i]),
                "capital_buffer_before_shock": float(assets[i] - external[i]),
                "asset_class_exposures": node.get("asset_class_exposures", {}),
                "total_liabilities": float(clear["total_liabilities"][i]),
                "payments": float(clear["payments"][i]),
                "shortfall": float(clear["shortfall"][i]),
                "payment_ratio": float(clear["payment_ratio"][i]),
                "default_clearing": bool(clear["defaults"][i]),
                "default_threshold": bool(contagion["defaulted"][i]),
                "credit_losses": float(contagion["credit_losses"][i]),
                "outside_payment": float(clear["outside_payment"][i]),
                **{key: value for key, value in metric_by_id.get(node["id"], {}).items() if key != "id"},
            }
        )

    edge_payload = []
    for edge in base["edges"]:
        i = index[str(edge["source"])]
        j = index[str(edge["target"])]
        paid = 0.0
        if clear["total_liabilities"][i] > 0:
            paid = float(clear["payments"][i] * liabilities[i, j] / clear["total_liabilities"][i])
        edge_payload.append(
            {
                "source": str(edge["source"]),
                "target": str(edge["target"]),
                "amount": float(liabilities[i, j]),
                "paid": paid,
                "payment_ratio": paid / liabilities[i, j] if liabilities[i, j] > 0 else 1.0,
            }
        )

    total_liabilities = float(clear["total_liabilities"].sum())
    clearing_shortfall = float(clear["shortfall"].sum())
    clearing_defaults = int(clear["defaults"].sum())
    threshold_defaults = int(contagion["defaulted"].sum())
    return {
        "network": {
            "id": base["id"],
            "label": base["label"],
            "description": base["description"],
            "hypothetical": True,
            "nodes": node_payload,
            "edges": edge_payload,
        },
        "parameters": {
            "model": model,
            "shock": shocks,
            "lgd": lgd,
            "loss_given_default": lgd,
            "tolerance": clear["tol"],
            "preset": None if nodes is not None else preset,
        },
        "shock_detail": shock_detail,
        "clearing": {
            "iterations": clear["iterations"],
            "converged": clear["converged"],
            "total_liabilities": total_liabilities,
            "total_payments": float(clear["payments"].sum()),
            "total_shortfall": clearing_shortfall,
            "shortfall_ratio": clearing_shortfall / total_liabilities if total_liabilities > 0 else 0.0,
            "default_count": clearing_defaults,
            "default_ids": [ids[i] for i in np.flatnonzero(clear["defaults"])],
            "outside_payments": float(clear["outside_payment"].sum()),
            "method": (
                "Greatest fixed point of p = min(pbar, a + Pi^T p), iterated from pbar. "
                "Payments are pro-rata across each node's creditors, including the outside sector."
            ),
        },
        "contagion": {
            "model": "threshold",
            "lgd": lgd,
            "rounds": [
                {
                    "round": row["round"],
                    "new_default_ids": [ids[i] for i in row["new_defaults"]],
                    "cumulative_default_ids": [ids[i] for i in row["cumulative_defaults"]],
                    "cumulative_default_count": row["cumulative_default_count"],
                    "total_credit_losses": row["total_credit_losses"],
                }
                for row in contagion["rounds"]
            ],
            "default_count": threshold_defaults,
            "default_ids": [ids[i] for i in np.flatnonzero(contagion["defaulted"])],
            "total_credit_losses": float(contagion["credit_losses"].sum()),
            "resolved": contagion["resolved"],
            "method": (
                "A node defaults when cumulative credit losses on claims against already-defaulted "
                "counterparties exceed its pre-shock buffer (external assets minus outside liabilities)."
            ),
        },
        "graph": graph,
        "system_metrics": {
            "institution_count": len(node_list),
            "edge_count": graph["edges"],
            "total_interbank_exposure": graph["total_interbank_exposure"],
            "total_external_assets": float(assets.sum()),
            "total_external_assets_after_shock": float(shocked_assets.sum()),
            "aggregate_asset_loss": float((assets - shocked_assets).sum()),
            "aggregate_capital_buffer": float(np.sum(assets - external)),
            "leverage_ratio": float(liabilities.sum() / max(assets.sum() - external.sum(), 1e-9)),
            "clearing_default_count": clearing_defaults,
            "threshold_default_count": threshold_defaults,
            "clearing_shortfall_ratio": clearing_shortfall / total_liabilities if total_liabilities > 0 else 0.0,
            "density": graph["density"],
            "hhi_outgoing_exposure": graph["hhi_outgoing_exposure"],
            "top5_outgoing_share": graph["top5_outgoing_share"],
        },
        "assumptions": ASSUMPTIONS,
        "notice": HYPOTHETICAL_NOTICE,
        "notes": [
            "Clearing and threshold contagion are reported side by side because they answer different questions: solvency of the payment system versus default propagation.",
            "In the clearing model a bank can use incoming payments to meet its own obligations, so circular obligations can be self-fulfilling and produce no default.",
            "The threshold model ignores those inflows entirely and is therefore more pessimistic by construction.",
            "A default in either model is a mechanical consequence of the stated parameters, not a forecast.",
        ],
    }


def compare(preset_ids: list[str] | None = None, shock: dict[str, float] | None = None, lgd: float = 0.6) -> dict:
    ids = preset_ids or list(PRESETS)
    if len(ids) > len(PRESETS):
        raise NetworkError("Too many presets requested.")
    rows = []
    for preset_id in ids:
        if preset_id not in PRESETS:
            raise NetworkError(f"Unknown preset '{preset_id}'.")
        result = simulate(preset=preset_id, shock=shock, lgd=lgd)
        rows.append(
            {
                "preset": preset_id,
                "label": result["network"]["label"],
                "institutions": result["system_metrics"]["institution_count"],
                "edges": result["system_metrics"]["edge_count"],
                "density": result["system_metrics"]["density"],
                "hhi_outgoing_exposure": result["system_metrics"]["hhi_outgoing_exposure"],
                "clearing_defaults": result["clearing"]["default_count"],
                "clearing_shortfall_ratio": result["clearing"]["shortfall_ratio"],
                "threshold_defaults": result["contagion"]["default_count"],
                "threshold_rounds": len(result["contagion"]["rounds"]),
                "aggregate_asset_loss": result["system_metrics"]["aggregate_asset_loss"],
            }
        )
    return {
        "rows": rows,
        "shock": shock or {},
        "lgd": lgd,
        "notice": HYPOTHETICAL_NOTICE,
        "caveats": [
            "Topologies are not calibrated to each other: they differ in size, capital, and total exposure, so rankings mix structure with parameter choices.",
            "The comparison shows how the same shock travels through different network shapes; it is not evidence about which real market structure is safest.",
        ],
    }
