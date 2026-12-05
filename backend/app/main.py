"""QuantLab FastAPI application entry point.

Run from backend/:
    uvicorn app.main:app --reload --port 8000
"""

from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import store
from .api.v1 import analytics, backtest, laboratory, macro as macro_api, market, research, system
from .core.errors import InsufficientDataError, OptimizationError, QuantLabError
from .core.network import NetworkError
from .core.workflow import WorkflowError
from .security import BodySizeLimitMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware, TokenAuthMiddleware

logger = logging.getLogger("quantlab")

DESCRIPTION = """
QuantLab is an open-source quantitative finance research terminal.

Every endpoint performs transparent calculations on either the bundled
**synthetic demonstration dataset** or a user-uploaded CSV. The platform never
fabricates market data, performance metrics, or research results, and it does
not provide personalized investment advice.

**Conventions**
- Returns are decimal fractions unless documented otherwise.
- Annualization uses 252 trading days.
- VaR/CVaR are positive loss magnitudes.
- Backtest signals are lagged one bar to prevent look-ahead bias.

Interactive documentation is served at `/docs`; the raw schema at `/openapi.json`.
"""

app = FastAPI(
    title="QuantLab API",
    version="0.2.0",
    description=DESCRIPTION,
    license_info={"name": "Apache-2.0", "url": "https://www.apache.org/licenses/LICENSE-2.0"},
    contact={"name": "QuantLab contributors"},
)

_origins = [
    o.strip()
    for o in os.getenv("QUANTLAB_CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000").split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Accept"],
)
app.add_middleware(TokenAuthMiddleware)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(BodySizeLimitMiddleware)
app.add_middleware(RateLimitMiddleware)

store.init_db()

app.include_router(system.router, prefix="/api/v1")
app.include_router(market.router, prefix="/api/v1")
app.include_router(backtest.router, prefix="/api/v1")
app.include_router(analytics.router, prefix="/api/v1")
app.include_router(research.router, prefix="/api/v1")
app.include_router(macro_api.router, prefix="/api/v1")
app.include_router(laboratory.router, prefix="/api/v1")


@app.exception_handler(InsufficientDataError)
async def insufficient_data_handler(request: Request, exc: InsufficientDataError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "detail": str(exc),
            "required": exc.required,
            "available": exc.available,
            "type": "insufficient_data",
        },
    )


@app.exception_handler(OptimizationError)
async def optimization_handler(request: Request, exc: OptimizationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": str(exc), "type": "optimization_error"},
    )


@app.exception_handler(NetworkError)
async def network_error_handler(request: Request, exc: NetworkError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": str(exc), "type": "network_error"},
    )


@app.exception_handler(WorkflowError)
async def workflow_error_handler(request: Request, exc: WorkflowError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={
            "detail": str(exc),
            "type": "workflow_error",
            "errors": exc.report.get("errors", []),
            "warnings": exc.report.get("warnings", []),
        },
    )


@app.exception_handler(QuantLabError)
async def quantlab_error_handler(request: Request, exc: QuantLabError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": str(exc), "type": "data_error"},
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected server error occurred. No request details are exposed.", "type": "internal_error"},
    )


@app.get("/", include_in_schema=False)
def root() -> dict:
    return {
        "name": "QuantLab API",
        "version": "0.2.0",
        "docs": "/docs",
        "health": "/api/v1/health",
        "disclaimer": "Research and education only. Not investment advice.",
    }


@app.get("/health", include_in_schema=False)
def health_alias() -> dict:
    return system.health()
