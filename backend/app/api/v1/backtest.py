"""Backtesting endpoint."""

from __future__ import annotations

from fastapi import APIRouter

from ...core import backtest as engine
from ...core import multiasset, validation
from ...schemas import BacktestRequest, DiagnosticsRequest, MultiAssetRequest, WalkForwardRequest

router = APIRouter(tags=["backtesting"])


@router.get("/backtest/strategies", summary="Backtest strategy catalogue")
def strategies() -> dict:
    return engine.catalogue()


@router.post("/backtest/run", summary="Run a long-only single-asset backtest")
def run(request: BacktestRequest) -> dict:
    cfg = engine.BacktestConfig(
        strategy=request.strategy,
        fast_window=request.fast_window,
        slow_window=request.slow_window,
        lookback=request.lookback,
        ma_window=request.ma_window,
        entry_z=request.entry_z,
        exit_z=request.exit_z,
        cost_bps=request.cost_bps,
        risk_free=request.risk_free,
    )
    result = engine.run_backtest(
        request.ticker,
        start=request.start,
        end=request.end,
        cfg=cfg,
        benchmark=request.benchmark,
    )
    return result.payload


@router.post("/backtest/walk-forward", summary="Rolling walk-forward with parameter selection and embargo")
def walk_forward(request: WalkForwardRequest) -> dict:
    return validation.walk_forward(
        request.ticker,
        strategy=request.strategy,
        start=request.start,
        end=request.end,
        benchmark=request.benchmark,
        cost_bps=request.cost_bps,
        risk_free=request.risk_free,
        train_days=request.train_days,
        test_days=request.test_days,
        embargo_days=request.embargo_days,
        fast_grid=request.fast_grid,
        slow_grid=request.slow_grid,
        lookback_grid=request.lookback_grid,
        ma_grid=request.ma_grid,
    )


@router.post("/backtest/diagnostics", summary="Sensitivity, block-bootstrap intervals, and deflated Sharpe")
def diagnostics(request: DiagnosticsRequest) -> dict:
    return validation.diagnostics(
        request.ticker,
        strategy=request.strategy,
        start=request.start,
        end=request.end,
        cost_bps=request.cost_bps,
        risk_free=request.risk_free,
        simulations=request.simulations,
        block_size=request.block_size,
        seed=request.seed,
        confidence=request.confidence,
        fast_grid=request.fast_grid,
        slow_grid=request.slow_grid,
        lookback_grid=request.lookback_grid,
        ma_grid=request.ma_grid,
    )


@router.post("/backtest/multi-asset", summary="Multi-asset simulation with rebalancing, costs, and cash")
def multi_asset(request: MultiAssetRequest) -> dict:
    return multiasset.simulate(
        request.tickers,
        start=request.start,
        end=request.end,
        mode=request.mode,
        rebalance_days=request.rebalance_days,
        lookback=request.lookback,
        cost_bps=request.cost_bps,
        slippage_bps=request.slippage_bps,
        execution_delay=request.execution_delay,
        max_weight=request.max_weight,
        initial_capital=request.initial_capital,
        risk_free=request.risk_free,
        benchmark=request.benchmark,
    )
