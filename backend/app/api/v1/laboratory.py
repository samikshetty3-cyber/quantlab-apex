"""Systemic risk laboratory, research diagnostics, and workflow endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from ...core import diagnostics as diagnostics_engine
from ...core import network
from ...core import workflow as workflow_engine
from ...schemas import (
    NetworkCompareRequest,
    NetworkSimulateRequest,
    ResearchAuditRequest,
    WorkflowRequest,
)

router = APIRouter(tags=["laboratory"])


@router.get("/network/presets", summary="Hypothetical network presets and asset classes")
def network_presets() -> dict:
    return network.list_presets()


@router.post("/network/simulate", summary="Eisenberg–Noe clearing and threshold contagion on a hypothetical network")
def network_simulate(request: NetworkSimulateRequest) -> dict:
    nodes = [node.model_dump() for node in request.nodes] if request.nodes is not None else None
    edges = [edge.model_dump() for edge in request.edges] if request.edges is not None else None
    return network.simulate(
        preset=request.preset,
        nodes=nodes,
        edges=edges,
        shock=request.shock,
        lgd=request.lgd,
        model=request.model,
    )


@router.post("/network/compare", summary="Same shock across several network topologies")
def network_compare(request: NetworkCompareRequest) -> dict:
    return network.compare(preset_ids=request.presets, shock=request.shock, lgd=request.lgd)


@router.post("/diagnostics/audit", summary="Deterministic research diagnostics with severity and evidence")
def research_audit(request: ResearchAuditRequest) -> dict:
    return diagnostics_engine.audit(
        ticker=request.ticker,
        start=request.start,
        end=request.end,
        strategy=request.strategy,
        cost_bps=request.cost_bps,
        signal_lag=request.signal_lag,
        parameter_trials=request.parameter_trials,
        trial_sharpes=request.trial_sharpes,
        train_start=request.train_start,
        train_end=request.train_end,
        test_start=request.test_start,
        test_end=request.test_end,
        stated_out_of_sample=request.stated_out_of_sample,
        risk_free=request.risk_free,
        minimum_observations=request.minimum_observations,
    )


@router.get("/workflows/catalogue", summary="Available workflow node types, ports, and limits")
def workflow_catalogue() -> dict:
    return workflow_engine.catalogue()


@router.get("/workflows/examples", summary="Example beginner-to-intermediate workflows")
def workflow_examples() -> dict:
    return workflow_engine.examples()


@router.post("/workflows/validate", summary="Validate a directed acyclic workflow without executing it")
def workflow_validate(request: WorkflowRequest) -> dict:
    return workflow_engine.validate(request.model_dump())


@router.post("/workflows/run", summary="Execute a validated workflow and return real backtest results")
def workflow_run(request: WorkflowRequest) -> dict:
    return workflow_engine.run(request.model_dump())
