"""Constrained visual workflow executor.

A workflow is a directed acyclic graph of typed nodes. This module is the only
place where a user-composed workflow is turned into calculations. It never
executes user-supplied code: every node type is a fixed Python function with
bounded numeric parameters, and anything not in ``NODE_TYPES`` is rejected.

Validation precedes execution and fails closed:

* node identifiers must be unique and node types known;
* every input port must be connected to exactly one output port;
* connected ports must carry the same data type;
* the graph must be acyclic (checked with Kahn's algorithm);
* required parameters must be present, numeric, and within bounds.

The backtest node always lags the signal one bar. There is no option to disable
the lag, because a builder that lets a user choose look-ahead bias would be a
machine for producing false results.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import date

import numpy as np
import pandas as pd

from . import data as data_module
from . import metrics

MAX_NODES = 20
MAX_EDGES = 40

SERIES = "price_series"
INDICATOR = "indicator_series"
SIGNAL = "signal_series"
METRICS = "metrics"

NODE_TYPES: dict[str, dict] = {
    "source": {
        "label": "Dataset source",
        "category": "data",
        "description": "Loads one bundled or uploaded dataset by ticker.",
        "inputs": {},
        "outputs": {"prices": SERIES},
        "params": {"ticker": {"type": "string", "default": "QLX-ALPHA"}},
    },
    "filter": {
        "label": "Date filter",
        "category": "data",
        "description": "Restricts the sample to an inclusive date range.",
        "inputs": {"prices": SERIES},
        "outputs": {"prices": SERIES},
        "params": {"start": {"type": "date", "default": None}, "end": {"type": "date", "default": None}},
    },
    "returns": {
        "label": "Return calculation",
        "category": "transform",
        "description": "Simple or log returns of the price series.",
        "inputs": {"prices": SERIES},
        "outputs": {"returns": INDICATOR},
        "params": {"method": {"type": "enum", "options": ["simple", "log"], "default": "simple"}},
    },
    "sma": {
        "label": "Simple moving average",
        "category": "indicator",
        "description": "Trailing arithmetic mean of the price series.",
        "inputs": {"prices": SERIES},
        "outputs": {"value": INDICATOR},
        "params": {"window": {"type": "int", "default": 50, "min": 2, "max": 500}},
    },
    "momentum": {
        "label": "Momentum",
        "category": "indicator",
        "description": "Trailing total return over a lookback window.",
        "inputs": {"prices": SERIES},
        "outputs": {"value": INDICATOR},
        "params": {"lookback": {"type": "int", "default": 126, "min": 2, "max": 504}},
    },
    "volatility": {
        "label": "Rolling volatility",
        "category": "indicator",
        "description": "Annualized sample standard deviation of returns over a rolling window.",
        "inputs": {"returns": INDICATOR},
        "outputs": {"value": INDICATOR},
        "params": {"window": {"type": "int", "default": 21, "min": 5, "max": 500}},
    },
    "zscore": {
        "label": "Rolling z-score",
        "category": "indicator",
        "description": "Standardized deviation of price from its rolling mean.",
        "inputs": {"prices": SERIES},
        "outputs": {"value": INDICATOR},
        "params": {"window": {"type": "int", "default": 20, "min": 5, "max": 500}},
    },
    "signal": {
        "label": "Signal generation",
        "category": "signal",
        "description": "Maps indicator values to a 0/1 long position using a fixed rule.",
        "inputs": {"left": INDICATOR, "right": INDICATOR},
        "outputs": {"signal": SIGNAL},
        "params": {
            "rule": {"type": "enum", "options": ["cross_above", "positive", "below_threshold"], "default": "cross_above"},
            "threshold": {"type": "float", "default": 1.0, "min": -10, "max": 10},
        },
    },
    "backtest": {
        "label": "Backtest",
        "category": "evaluation",
        "description": "Lags the signal one bar, applies turnover costs, and reports performance.",
        "inputs": {"signal": SIGNAL, "prices": SERIES},
        "outputs": {"metrics": METRICS},
        "params": {
            "cost_bps": {"type": "float", "default": 10.0, "min": 0, "max": 500},
            "risk_free": {"type": "float", "default": 0.02, "min": -0.1, "max": 0.5},
        },
    },
}

EXAMPLE_WORKFLOWS: list[dict] = [
    {
        "id": "ma-crossover",
        "name": "Moving-average crossover",
        "level": "beginner",
        "question": "Does a 20/100 simple moving-average crossover beat buying and holding the same series?",
        "workflow": {
            "name": "Moving-average crossover",
            "nodes": [
                {"id": "src", "type": "source", "params": {"ticker": "QLX-ALPHA"}, "x": 40, "y": 40},
                {"id": "fast", "type": "sma", "params": {"window": 20}, "x": 280, "y": 20},
                {"id": "slow", "type": "sma", "params": {"window": 100}, "x": 280, "y": 120},
                {"id": "sig", "type": "signal", "params": {"rule": "cross_above", "threshold": 0.0}, "x": 520, "y": 70},
                {"id": "bt", "type": "backtest", "params": {"cost_bps": 10, "risk_free": 0.02}, "x": 760, "y": 70},
            ],
            "edges": [
                {"source": "src", "source_port": "prices", "target": "fast", "target_port": "prices"},
                {"source": "src", "source_port": "prices", "target": "slow", "target_port": "prices"},
                {"source": "fast", "source_port": "value", "target": "sig", "target_port": "left"},
                {"source": "slow", "source_port": "value", "target": "sig", "target_port": "right"},
                {"source": "sig", "source_port": "signal", "target": "bt", "target_port": "signal"},
                {"source": "src", "source_port": "prices", "target": "bt", "target_port": "prices"},
            ],
        },
    },
    {
        "id": "momentum",
        "name": "Time-series momentum",
        "level": "beginner",
        "question": "Is a positive trailing six-month return followed by positive returns in the next period?",
        "workflow": {
            "name": "Time-series momentum",
            "nodes": [
                {"id": "src", "type": "source", "params": {"ticker": "QLX-BRAVO"}, "x": 40, "y": 60},
                {"id": "mom", "type": "momentum", "params": {"lookback": 126}, "x": 300, "y": 60},
                {"id": "sig", "type": "signal", "params": {"rule": "positive", "threshold": 0.0}, "x": 560, "y": 60},
                {"id": "bt", "type": "backtest", "params": {"cost_bps": 10, "risk_free": 0.02}, "x": 800, "y": 60},
            ],
            "edges": [
                {"source": "src", "source_port": "prices", "target": "mom", "target_port": "prices"},
                {"source": "mom", "source_port": "value", "target": "sig", "target_port": "left"},
                {"source": "mom", "source_port": "value", "target": "sig", "target_port": "right"},
                {"source": "sig", "source_port": "signal", "target": "bt", "target_port": "signal"},
                {"source": "src", "source_port": "prices", "target": "bt", "target_port": "prices"},
            ],
        },
    },
    {
        "id": "mean-reversion",
        "name": "Z-score mean reversion",
        "level": "intermediate",
        "question": "Does buying when price is two standard deviations below its 20-day mean capture a rebound?",
        "workflow": {
            "name": "Z-score mean reversion",
            "nodes": [
                {"id": "src", "type": "source", "params": {"ticker": "QLX-CHARLIE"}, "x": 40, "y": 60},
                {"id": "z", "type": "zscore", "params": {"window": 20}, "x": 300, "y": 60},
                {"id": "sig", "type": "signal", "params": {"rule": "below_threshold", "threshold": 2.0}, "x": 560, "y": 60},
                {"id": "bt", "type": "backtest", "params": {"cost_bps": 15, "risk_free": 0.02}, "x": 800, "y": 60},
            ],
            "edges": [
                {"source": "src", "source_port": "prices", "target": "z", "target_port": "prices"},
                {"source": "z", "source_port": "value", "target": "sig", "target_port": "left"},
                {"source": "z", "source_port": "value", "target": "sig", "target_port": "right"},
                {"source": "sig", "source_port": "signal", "target": "bt", "target_port": "signal"},
                {"source": "src", "source_port": "prices", "target": "bt", "target_port": "prices"},
            ],
        },
    },
]


def catalogue() -> dict:
    return {
        "node_types": [
            {
                "type": name,
                "label": spec["label"],
                "category": spec["category"],
                "description": spec["description"],
                "inputs": spec["inputs"],
                "outputs": spec["outputs"],
                "params": spec["params"],
            }
            for name, spec in NODE_TYPES.items()
        ],
        "data_types": [SERIES, INDICATOR, SIGNAL, METRICS],
        "limits": {"max_nodes": MAX_NODES, "max_edges": MAX_EDGES},
        "rules": [
            "The graph must be acyclic and every input port must be connected exactly once.",
            "Connected ports must share the same data type.",
            "The backtest node shifts the signal one bar; look-ahead cannot be enabled.",
            "Only the fixed node types above can run; no user code is executed.",
        ],
    }


def examples() -> dict:
    return {"examples": EXAMPLE_WORKFLOWS, "notice": "Example workflows use bundled synthetic series."}


def _canonical(workflow: dict) -> dict:
    """Order-independent representation, so the same graph always hashes alike."""
    nodes = sorted(
        (workflow.get("nodes") or []),
        key=lambda node: str(node.get("id", "")) if isinstance(node, dict) else "",
    )
    edges = sorted(
        (workflow.get("edges") or []),
        key=lambda edge: (
            str(edge.get("source", "")),
            str(edge.get("source_port", "")),
            str(edge.get("target", "")),
            str(edge.get("target_port", "")),
        )
        if isinstance(edge, dict)
        else ("", "", "", ""),
    )
    return {"name": workflow.get("name"), "nodes": nodes, "edges": edges}


def _workflow_hash(workflow: dict) -> str:
    canonical = json.dumps(_canonical(workflow), sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _as_date(value) -> date | None:
    if value in (None, ""):
        return None
    if isinstance(value, date):
        return value
    try:
        return pd.Timestamp(value).date()
    except Exception as error:  # pragma: no cover - defensive
        raise ValueError(f"Invalid date '{value}'.") from error


def _validate_params(node_type: str, params: dict) -> tuple[dict, list[str]]:
    spec = NODE_TYPES[node_type]["params"]
    cleaned: dict = {}
    errors: list[str] = []
    for name, rule in spec.items():
        value = params.get(name, rule["default"])
        kind = rule["type"]
        if kind == "string":
            if not isinstance(value, str) or not value.strip():
                errors.append(f"Parameter '{name}' must be a non-empty string.")
                continue
            cleaned[name] = value.strip().upper() if name == "ticker" else value.strip()
        elif kind == "date":
            try:
                cleaned[name] = _as_date(value)
            except ValueError as error:
                errors.append(str(error))
        elif kind == "int":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) != int(value):
                errors.append(f"Parameter '{name}' must be an integer.")
                continue
            number = int(value)
            if not rule["min"] <= number <= rule["max"]:
                errors.append(f"Parameter '{name}' must be between {rule['min']} and {rule['max']}.")
                continue
            cleaned[name] = number
        elif kind == "float":
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
                errors.append(f"Parameter '{name}' must be a finite number.")
                continue
            number = float(value)
            if not rule["min"] <= number <= rule["max"]:
                errors.append(f"Parameter '{name}' must be between {rule['min']} and {rule['max']}.")
                continue
            cleaned[name] = number
        elif kind == "enum":
            if value not in rule["options"]:
                errors.append(f"Parameter '{name}' must be one of {rule['options']}.")
                continue
            cleaned[name] = value
    return cleaned, errors


def validate(workflow: dict) -> dict:
    errors: list[dict] = []
    warnings: list[str] = []
    nodes = workflow.get("nodes") or []
    edges = workflow.get("edges") or []
    if not isinstance(nodes, list) or not isinstance(edges, list):
        return {
            "valid": False,
            "errors": [{"node": None, "port": None, "message": "Workflow must contain node and edge lists."}],
            "warnings": [],
        }
    if not nodes:
        errors.append({"node": None, "port": None, "message": "Add at least one node."})
    if len(nodes) > MAX_NODES:
        errors.append({"node": None, "port": None, "message": f"At most {MAX_NODES} nodes are supported."})
    if len(edges) > MAX_EDGES:
        errors.append({"node": None, "port": None, "message": f"At most {MAX_EDGES} connections are supported."})

    by_id: dict[str, dict] = {}
    for node in nodes:
        if not isinstance(node, dict):
            errors.append({"node": None, "port": None, "message": "Each node must be an object."})
            continue
        node_id = str(node.get("id", "")).strip()
        if not node_id:
            errors.append({"node": None, "port": None, "message": "Every node needs an id."})
            continue
        if node_id in by_id:
            errors.append({"node": node_id, "port": None, "message": f"Duplicate node id '{node_id}'."})
            continue
        node_type = node.get("type")
        if node_type not in NODE_TYPES:
            errors.append({"node": node_id, "port": None, "message": f"Unknown node type '{node_type}'."})
            continue
        cleaned, param_errors = _validate_params(node_type, node.get("params") or {})
        for message in param_errors:
            errors.append({"node": node_id, "port": None, "message": message})
        by_id[node_id] = {**node, "params": cleaned}

    sources = [node for node in by_id.values() if node["type"] == "source"]
    if not sources:
        errors.append({"node": None, "port": None, "message": "A workflow needs at least one dataset source."})
    backtests = [node for node in by_id.values() if node["type"] == "backtest"]
    if not backtests:
        errors.append({"node": None, "port": None, "message": "A workflow needs a backtest node to produce results."})

    incoming: dict[tuple[str, str], list[tuple[str, str]]] = {}
    graph_edges: set[tuple[str, str]] = set()
    for edge in edges:
        if not isinstance(edge, dict):
            errors.append({"node": None, "port": None, "message": "Each edge must be an object."})
            continue
        source = str(edge.get("source", ""))
        target = str(edge.get("target", ""))
        source_port = str(edge.get("source_port", ""))
        target_port = str(edge.get("target_port", ""))
        if source not in by_id or target not in by_id:
            errors.append({"node": target or source, "port": None, "message": "Edge references an unknown node."})
            continue
        # Record the arc before type checking so a cycle is reported as a cycle
        # rather than only as the type error it usually implies.
        graph_edges.add((source, target))
        source_spec = NODE_TYPES[by_id[source]["type"]]
        target_spec = NODE_TYPES[by_id[target]["type"]]
        if source_port not in source_spec["outputs"]:
            errors.append({"node": source, "port": source_port, "message": f"'{source}' has no output '{source_port}'."})
            continue
        if target_port not in target_spec["inputs"]:
            errors.append({"node": target, "port": target_port, "message": f"'{target}' has no input '{target_port}'."})
            continue
        if source_spec["outputs"][source_port] != target_spec["inputs"][target_port]:
            errors.append(
                {
                    "node": target,
                    "port": target_port,
                    "message": (
                        f"Type mismatch: '{source}.{source_port}' is {source_spec['outputs'][source_port]} but "
                        f"'{target}.{target_port}' expects {target_spec['inputs'][target_port]}."
                    ),
                }
            )
            continue
        incoming.setdefault((target, target_port), []).append((source, source_port))

    for (target, port), connections in incoming.items():
        if len(connections) > 1:
            names = ", ".join(f"{source}.{source_port}" for source, source_port in connections)
            errors.append({"node": target, "port": port, "message": f"Input '{port}' is connected more than once ({names})."})

    for node_id, node in by_id.items():
        spec = NODE_TYPES[node["type"]]
        for port in spec["inputs"]:
            if (node_id, port) not in incoming:
                errors.append({"node": node_id, "port": port, "message": f"Required input '{port}' is not connected."})
        for port in spec["outputs"]:
            if not any(source == node_id and source_port == port for values in incoming.values() for source, source_port in values):
                if node["type"] != "backtest":
                    warnings.append(f"Output '{node_id}.{port}' is not used.")

    # Cycle detection (Kahn) on the deduplicated arc set.
    adjacency: dict[str, set[str]] = {node_id: set() for node_id in by_id}
    indegree = {node_id: 0 for node_id in by_id}
    for source, target in graph_edges:
        adjacency[source].add(target)
        indegree[target] += 1
    queue = [node_id for node_id, degree in indegree.items() if degree == 0]
    visited = 0
    while queue:
        node_id = queue.pop()
        visited += 1
        for target in adjacency[node_id]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    if visited != len(by_id):
        cyclic = [node_id for node_id, degree in indegree.items() if degree > 0]
        errors.append(
            {
                "node": cyclic[0] if cyclic else None,
                "port": None,
                "message": f"Workflow contains a cycle involving: {', '.join(sorted(cyclic))}.",
            }
        )

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "node_count": len(by_id),
        "edge_count": len(edges),
        "hash": _workflow_hash(workflow),
    }


def _topological_order(nodes: dict[str, dict], edges: list[dict]) -> list[str]:
    adjacency: dict[str, list[str]] = {node_id: [] for node_id in nodes}
    indegree = {node_id: 0 for node_id in nodes}
    for edge in edges:
        adjacency[edge["source"]].append(edge["target"])
        indegree[edge["target"]] += 1
    queue = sorted([node_id for node_id, degree in indegree.items() if degree == 0])
    order: list[str] = []
    while queue:
        node_id = queue.pop(0)
        order.append(node_id)
        for target in adjacency[node_id]:
            indegree[target] -= 1
            if indegree[target] == 0:
                queue.append(target)
    return order


def run(workflow: dict) -> dict:
    report = validate(workflow)
    if not report["valid"]:
        raise WorkflowError("Workflow validation failed.", report)
    nodes = {str(node["id"]): node for node in workflow["nodes"]}
    for node_id, node in nodes.items():
        cleaned, _ = _validate_params(node["type"], node.get("params") or {})
        nodes[node_id] = {**node, "params": cleaned}
    edges = workflow["edges"]
    incoming: dict[tuple[str, str], tuple[str, str]] = {}
    for edge in edges:
        incoming[(str(edge["target"]), str(edge["target_port"]))] = (str(edge["source"]), str(edge["source_port"]))

    outputs: dict[tuple[str, str], object] = {}
    log: list[dict] = []
    close_index: pd.Index | None = None
    prices_by_node: dict[str, pd.Series] = {}

    for node_id in _topological_order(nodes, edges):
        node = nodes[node_id]
        node_type = node["type"]
        params = node["params"]

        def input_series(port: str) -> pd.Series:
            source, source_port = incoming[(node_id, port)]
            value = outputs.get((source, source_port))
            if not isinstance(value, pd.Series):
                raise WorkflowError(f"Input '{port}' on '{node_id}' did not receive a series.", report)
            return value

        if node_type == "source":
            close = data_module.load_close(params["ticker"], min_obs=data_module.MIN_OBSERVATIONS)
            prices = close.astype(float)
            prices_by_node[node_id] = prices
            outputs[(node_id, "prices")] = prices
            close_index = prices.index
            log.append(
                {
                    "node": node_id,
                    "type": node_type,
                    "observations": int(len(prices)),
                    "start": str(prices.index[0].date()),
                    "end": str(prices.index[-1].date()),
                    "detail": f"Loaded {params['ticker']}",
                }
            )
        elif node_type == "filter":
            prices = input_series("prices")
            start = params.get("start")
            end = params.get("end")
            mask = pd.Series(True, index=prices.index)
            if start is not None:
                mask &= prices.index >= pd.Timestamp(start)
            if end is not None:
                mask &= prices.index <= pd.Timestamp(end)
            filtered = prices[mask]
            if len(filtered) < data_module.MIN_OBSERVATIONS:
                raise WorkflowError(
                    f"Date filter leaves {len(filtered)} observations; at least {data_module.MIN_OBSERVATIONS} are required.",
                    report,
                )
            outputs[(node_id, "prices")] = filtered
            log.append({"node": node_id, "type": node_type, "observations": int(len(filtered)), "detail": "Date range applied"})
        elif node_type == "returns":
            prices = input_series("prices")
            if params["method"] == "log":
                values = np.log(prices / prices.shift(1))
            else:
                values = prices.pct_change()
            outputs[(node_id, "returns")] = values
            log.append({"node": node_id, "type": node_type, "detail": f"{params['method']} returns"})
        elif node_type == "sma":
            prices = input_series("prices")
            window = params["window"]
            if window >= len(prices):
                raise WorkflowError(f"Window {window} is not smaller than the {len(prices)} observations.", report)
            outputs[(node_id, "value")] = prices.rolling(window, min_periods=window).mean()
            log.append({"node": node_id, "type": node_type, "detail": f"SMA({window})"})
        elif node_type == "momentum":
            prices = input_series("prices")
            lookback = params["lookback"]
            if lookback >= len(prices):
                raise WorkflowError(f"Lookback {lookback} is not smaller than the {len(prices)} observations.", report)
            outputs[(node_id, "value")] = prices.pct_change(lookback)
            log.append({"node": node_id, "type": node_type, "detail": f"Momentum({lookback})"})
        elif node_type == "volatility":
            returns = input_series("returns")
            window = params["window"]
            if window >= len(returns):
                raise WorkflowError(f"Window {window} is not smaller than the {len(returns)} observations.", report)
            outputs[(node_id, "value")] = returns.rolling(window, min_periods=window).std(ddof=1) * math.sqrt(metrics.TRADING_DAYS)
            log.append({"node": node_id, "type": node_type, "detail": f"Rolling volatility({window})"})
        elif node_type == "zscore":
            prices = input_series("prices")
            window = params["window"]
            if window >= len(prices):
                raise WorkflowError(f"Window {window} is not smaller than the {len(prices)} observations.", report)
            mean = prices.rolling(window, min_periods=window).mean()
            std = prices.rolling(window, min_periods=window).std(ddof=1).replace(0.0, np.nan)
            outputs[(node_id, "value")] = (prices - mean) / std
            log.append({"node": node_id, "type": node_type, "detail": f"Z-score({window})"})
        elif node_type == "signal":
            left = input_series("left")
            right = input_series("right")
            rule = params["rule"]
            if rule == "cross_above":
                values = (left > right).astype(float)
            elif rule == "positive":
                values = (left > 0).astype(float)
            else:
                values = (left < -abs(params["threshold"])).astype(float)
            values = values.where(left.notna() & right.notna(), 0.0).fillna(0.0)
            outputs[(node_id, "signal")] = values
            log.append(
                {
                    "node": node_id,
                    "type": node_type,
                    "detail": f"Rule {rule}",
                    "signal_share": float(values.mean()),
                    "signal_changes": int((values.diff().abs() > 0).sum()),
                }
            )
        elif node_type == "backtest":
            signal = input_series("signal")
            prices = input_series("prices")
            frame = pd.concat([prices.rename("close"), signal.rename("signal")], axis=1).dropna()
            if len(frame) < data_module.MIN_OBSERVATIONS:
                raise WorkflowError(f"Aligned sample has only {len(frame)} rows after warm-up.", report)
            asset_returns = frame["close"].pct_change().fillna(0.0)
            position = frame["signal"].shift(1).fillna(0.0).clip(0.0, 1.0)
            turnover = position.diff().abs()
            turnover.iloc[0] = abs(float(position.iloc[0]))
            cost_rate = float(params["cost_bps"]) / 10_000.0
            net = position * asset_returns - turnover * cost_rate
            net.index = frame.index
            equity = metrics.equity_curve(net)
            drawdown = metrics.drawdown_series(equity)
            summary = metrics.summarize_returns(net, asset_returns, float(params["risk_free"]))
            headline = {
                "total_return": summary["total_return"],
                "annualized_return": summary["annualized_return"],
                "annualized_volatility": summary["annualized_volatility"],
                "sharpe_ratio": summary["sharpe_ratio"],
                "sortino_ratio": summary["sortino_ratio"],
                "max_drawdown": summary["max_drawdown"],
                "calmar_ratio": summary["calmar_ratio"],
                "observations": summary["observations"],
            }
            outputs[(node_id, "metrics")] = {
                "summary": summary,
                "headline": headline,
                "dates": [str(ts.date()) for ts in frame.index],
                "equity": [float(value) for value in equity.to_numpy()],
                "benchmark_equity": [
                    float(value) for value in metrics.equity_curve(asset_returns).to_numpy()
                ],
                "drawdown": [float(value) for value in drawdown.to_numpy()],
                "position": [float(value) for value in position.to_numpy()],
                "cost_drag_annualized": float(
                    metrics.annualized_return(position * asset_returns) - metrics.annualized_return(net)
                ),
                "turnover_total": float(turnover.sum()),
                "exposure": float(position.mean()),
                "benchmark_label": "Buy & hold of the same series",
            }
            log.append(
                {
                    "node": node_id,
                    "type": node_type,
                    "detail": f"Backtest with {params['cost_bps']} bps costs",
                    "sharpe_ratio": summary["sharpe_ratio"],
                    "observations": summary["observations"],
                }
            )

    result_node = next(node_id for node_id in nodes if nodes[node_id]["type"] == "backtest")
    payload = outputs.get((result_node, "metrics"))
    if not isinstance(payload, dict):  # pragma: no cover - validation guarantees this
        raise WorkflowError("The backtest node produced no results.", report)
    source_node = next(node_id for node_id in nodes if nodes[node_id]["type"] == "source")
    ticker = nodes[source_node]["params"]["ticker"]
    return {
        "workflow": {
            "name": workflow.get("name") or "Untitled workflow",
            "hash": _workflow_hash(workflow),
            "node_count": len(nodes),
            "edge_count": len(edges),
            "nodes": [
                {
                    "id": node_id,
                    "type": nodes[node_id]["type"],
                    "label": NODE_TYPES[nodes[node_id]["type"]]["label"],
                    "params": nodes[node_id]["params"],
                    "x": nodes[node_id].get("x", 0),
                    "y": nodes[node_id].get("y", 0),
                }
                for node_id in nodes
            ],
            "edges": edges,
        },
        "validation": report,
        "results": payload,
        "execution_log": log,
        "assumptions": [
            "The backtest node shifts the signal one bar; no configuration permits same-bar execution.",
            "Positions are long-only in {0,1} with flat per-unit turnover costs and no borrow, taxes, or dividends.",
            "Indicators use trailing windows and produce no value until the window is full.",
            "The benchmark is buy-and-hold of the same series without costs.",
            "Bundled QLX-* datasets are synthetic; results test workflow mechanics, not market behaviour.",
        ],
        "data_notice": data_module.notice_for(ticker),
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }


class WorkflowError(ValueError):
    def __init__(self, message: str, report: dict | None = None) -> None:
        super().__init__(message)
        self.report = report or {"valid": False, "errors": [{"node": None, "port": None, "message": message}], "warnings": []}
