"""Volatility, risk, Monte Carlo, portfolio, and factor analytics endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter

from ...core import factors as factor_engine
from ...core import ml as ml_engine
from ...core import montecarlo
from ...core import options as options_engine
from ...core import portfolio as portfolio_engine
from ...core import risk as risk_engine
from ...core import volatility as vol_engine
from ...schemas import (
    AdvancedMonteCarloRequest,
    FactorRequest,
    MLRequest,
    MonteCarloRequest,
    OptionRequest,
    PortfolioRequest,
    RiskRequest,
    VolatilityRequest,
)

router = APIRouter(tags=["analytics"])


@router.post("/volatility/analyze", summary="Rolling volatility, regimes, tails, and GARCH")
def volatility(request: VolatilityRequest) -> dict:
    return vol_engine.analyze(
        request.ticker,
        start=request.start,
        end=request.end,
        windows=tuple(request.windows),
        ewma_decay=request.ewma_decay,
    )


@router.post("/risk/analyze", summary="Risk metrics, VaR/CVaR, beta, and correlations")
def risk(request: RiskRequest) -> dict:
    return risk_engine.analyze(
        request.ticker,
        benchmark=request.benchmark,
        start=request.start,
        end=request.end,
        risk_free=request.risk_free,
        confidences=tuple(request.confidences),
        corr_tickers=request.corr_tickers,
    )


@router.post("/montecarlo/simulate", summary="Seeded GBM Monte Carlo simulation")
def monte_carlo(request: MonteCarloRequest) -> dict:
    return montecarlo.simulate(
        request.ticker,
        horizon_days=request.horizon_days,
        simulations=request.simulations,
        seed=request.seed,
        mu=request.mu,
        sigma=request.sigma,
        initial_value=request.initial_value,
        start=request.start,
        end=request.end,
        percentiles=tuple(request.percentiles),
    )


@router.post("/ml/run", summary="Leakage-safe chronological ML benchmark with model cards")
def machine_learning(request: MLRequest) -> dict:
    return ml_engine.run(
        request.ticker,
        start=request.start,
        end=request.end,
        task=request.task,
        test_fraction=request.test_fraction,
        seed=request.seed,
        include_ensemble=request.include_ensemble,
    )


@router.get("/ml/features", summary="Inspect feature and target alignment")
def ml_features(
    ticker: str,
    start: date | None = None,
    end: date | None = None,
) -> dict:
    return ml_engine.feature_audit(ticker, start, end)


@router.post("/montecarlo/advanced", summary="Bootstrap or correlated multi-asset simulation with drawdowns")
def monte_carlo_advanced(request: AdvancedMonteCarloRequest) -> dict:
    return montecarlo.simulate_advanced(
        request.tickers,
        method=request.method,
        start=request.start,
        end=request.end,
        horizon_days=request.horizon_days,
        simulations=request.simulations,
        seed=request.seed,
        initial_value=request.initial_value,
        block_size=request.block_size,
        percentiles=tuple(request.percentiles),
    )


@router.post("/options/black-scholes", summary="Black-Scholes European option price, Greeks, and optional implied volatility")
def black_scholes(request: OptionRequest) -> dict:
    result = options_engine.price(
        spot=request.spot,
        strike=request.strike,
        time_years=request.time_years,
        rate=request.rate,
        volatility=request.volatility,
        dividend_yield=request.dividend_yield,
        option_type=request.option_type,
    )
    if request.implied_price is not None:
        result["implied_volatility"] = options_engine.implied_volatility(
            target_price=request.implied_price,
            spot=request.spot,
            strike=request.strike,
            time_years=request.time_years,
            rate=request.rate,
            dividend_yield=request.dividend_yield,
            option_type=request.option_type,
        )
    return result


@router.post("/portfolio/optimize", summary="Long-only mean-variance optimization and efficient frontier")
def portfolio(request: PortfolioRequest) -> dict:
    return portfolio_engine.optimize(
        request.tickers,
        start=request.start,
        end=request.end,
        risk_free=request.risk_free,
        frontier_points=request.frontier_points,
        max_weight=request.max_weight,
        covariance=request.covariance,
    )


@router.post("/factors/regress", summary="Factor regression with HAC standard errors")
def factors(request: FactorRequest) -> dict:
    return factor_engine.regress(
        request.ticker,
        start=request.start,
        end=request.end,
        risk_free=request.risk_free,
        momentum_lookback=request.momentum_lookback,
        factors_requested=list(request.factors),
    )
