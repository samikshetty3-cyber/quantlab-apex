"""System metadata, provenance, and documentation endpoints."""

from __future__ import annotations

from fastapi import APIRouter

from ...core import data as data_module
from ...core import macro

router = APIRouter(tags=["system"])

APP_VERSION = "0.2.0"


@router.get("/health", summary="Service and dataset readiness")
def health() -> dict:
    meta = data_module.demo_metadata()
    return {
        "status": "ok",
        "version": APP_VERSION,
        "dataset": {
            "id": meta["dataset_id"],
            "label": meta["label"],
            "is_synthetic": meta["is_synthetic"],
            "observations_per_series": meta["observations_per_series"],
            "start": meta["start"],
            "end": meta["end"],
        },
    }


@router.get("/meta", summary="Platform metadata, strategies, and limitations")
def meta() -> dict:
    demo = data_module.demo_metadata()
    # The macro module only works when the operator has built the public snapshot
    # (it is not redistributed), so report its real availability instead of a
    # constant that would be untrue on a fresh clone.
    macro_status = "available" if macro.status()["available"] else "unavailable"
    return {
        "name": "QuantLab",
        "version": APP_VERSION,
        "api_version": "v1",
        "license": "Apache-2.0",
        "dataset": demo,
        "data_notice": data_module.dataset_notice(),
        "modules": [
            {"id": "data", "name": "Data Explorer", "status": "available"},
            {"id": "backtest", "name": "Backtesting Engine", "status": "available"},
            {"id": "validation", "name": "Walk-forward & Diagnostics", "status": "available"},
            {"id": "volatility", "name": "Volatility Lab", "status": "available"},
            {"id": "risk", "name": "Risk Engine", "status": "available"},
            {"id": "montecarlo", "name": "Monte Carlo Lab", "status": "available"},
            {"id": "options", "name": "Derivatives Workbench", "status": "available"},
            {"id": "portfolio", "name": "Portfolio Lab", "status": "available"},
            {"id": "factors", "name": "Factor Research", "status": "available"},
            {"id": "ml", "name": "ML Research Lab", "status": "available"},
            {"id": "macro", "name": "Macroeconomic Intelligence", "status": macro_status},
            {"id": "research", "name": "Research Studio", "status": "available"},
            {"id": "sdk", "name": "Python SDK & CLI", "status": "available"},
            {"id": "academy", "name": "Quant Academy", "status": "available"},
        ],
        "disclaimer": (
            "QuantLab is an educational and research platform. It does not provide "
            "personalized investment advice, brokerage services, or live trading."
        ),
        "documentation": {"openapi": "/docs", "openapi_json": "/openapi.json"},
    }
