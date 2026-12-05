"""Macroeconomic snapshot endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Query

from ...core import macro

router = APIRouter(tags=["macro"], prefix="/macro")


@router.get("/status", summary="Macro snapshot availability and provenance")
def macro_status() -> dict:
    return macro.status()


@router.get("/dashboard", summary="Macro series, correlations, yield curve, and recessions")
def macro_dashboard(
    series: str | None = Query(None, description="Comma-separated series IDs; defaults to six core series"),
    start: date | None = None,
    end: date | None = None,
) -> dict:
    requested = [s.strip().upper() for s in series.split(",") if s.strip()] if series else None
    return macro.dashboard(requested, str(start) if start else None, str(end) if end else None)


@router.get("/series/{series_id}", summary="One macro series with optional transformation")
def macro_series(
    series_id: str,
    start: date | None = None,
    end: date | None = None,
    transform: str = Query("level", pattern="^(level|change|yoy)$"),
) -> dict:
    return macro.series_detail(
        series_id,
        str(start) if start else None,
        str(end) if end else None,
        transform,
    )
