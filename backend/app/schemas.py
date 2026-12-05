"""Pydantic request models with bounded inputs for every analytical endpoint."""

from __future__ import annotations

from datetime import date
from typing import Literal

from typing import Any

from pydantic import BaseModel, Field, field_validator

Strategy = Literal["buy_hold", "ma_crossover", "momentum", "mean_reversion"]
FactorName = Literal["MKT", "SMB", "HML", "RMW", "CMA", "MOM"]


class TickerRequest(BaseModel):
    ticker: str = Field(min_length=3, max_length=32, description="Dataset ticker, e.g. QLX-ALPHA")
    start: date | None = None
    end: date | None = None

    @field_validator("ticker")
    @classmethod
    def _strip(cls, value: str) -> str:
        return value.strip().upper()


class BacktestRequest(TickerRequest):
    strategy: Strategy = "ma_crossover"
    fast_window: int = Field(20, ge=2, le=500)
    slow_window: int = Field(100, ge=3, le=500)
    lookback: int = Field(126, ge=2, le=500)
    ma_window: int = Field(20, ge=5, le=250)
    entry_z: float = Field(1.0, gt=0, le=5)
    exit_z: float = Field(0.0, ge=-5, lt=5)
    cost_bps: float = Field(10.0, ge=0, le=500)
    risk_free: float = Field(0.02, ge=-0.1, le=0.5)
    benchmark: str | None = Field(None, min_length=3, max_length=32)

    @field_validator("benchmark")
    @classmethod
    def _bench(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None


class WalkForwardRequest(BacktestRequest):
    train_days: int = Field(756, ge=120, le=2520)
    test_days: int = Field(252, ge=40, le=1260)
    embargo_days: int = Field(5, ge=0, le=60)
    fast_grid: list[int] = Field(default_factory=lambda: [5, 10, 20, 50], min_length=1, max_length=12)
    slow_grid: list[int] = Field(default_factory=lambda: [50, 100, 150, 200], min_length=1, max_length=12)
    lookback_grid: list[int] = Field(default_factory=lambda: [21, 63, 126, 252], min_length=1, max_length=12)
    ma_grid: list[int] = Field(default_factory=lambda: [10, 20, 50, 100], min_length=1, max_length=12)

    @field_validator("fast_grid", "slow_grid", "lookback_grid", "ma_grid")
    @classmethod
    def _grid_bounds(cls, values: list[int]) -> list[int]:
        if any(v < 2 or v > 504 for v in values):
            raise ValueError("Parameter grid values must be between 2 and 504.")
        return sorted(set(values))


class DiagnosticsRequest(BacktestRequest):
    simulations: int = Field(1000, ge=10, le=5000)
    block_size: int = Field(20, ge=2, le=120)
    seed: int = Field(42, ge=0, le=2**32 - 1)
    confidence: float = Field(0.95, gt=0.5, lt=1.0)
    fast_grid: list[int] = Field(default_factory=lambda: [5, 10, 20, 50], min_length=1, max_length=12)
    slow_grid: list[int] = Field(default_factory=lambda: [50, 100, 150, 200], min_length=1, max_length=12)
    lookback_grid: list[int] = Field(default_factory=lambda: [21, 63, 126, 252], min_length=1, max_length=12)
    ma_grid: list[int] = Field(default_factory=lambda: [10, 20, 50, 100], min_length=1, max_length=12)

    @field_validator("fast_grid", "slow_grid", "lookback_grid", "ma_grid")
    @classmethod
    def _diag_grid_bounds(cls, values: list[int]) -> list[int]:
        if any(v < 2 or v > 504 for v in values):
            raise ValueError("Parameter grid values must be between 2 and 504.")
        return sorted(set(values))


class MultiAssetRequest(BaseModel):
    tickers: list[str] = Field(min_length=2, max_length=10)
    start: date | None = None
    end: date | None = None
    mode: Literal["equal", "inverse_vol", "risk_parity", "max_diversification", "momentum"] = "equal"
    rebalance_days: int = Field(63, ge=5, le=504)
    lookback: int = Field(126, ge=20, le=756)
    cost_bps: float = Field(10.0, ge=0, le=500)
    slippage_bps: float = Field(0.0, ge=0, le=500)
    execution_delay: int = Field(1, ge=0, le=1)
    max_weight: float = Field(1.0, ge=0.05, le=1.0)
    initial_capital: float = Field(1_000_000.0, gt=0, le=1_000_000_000)
    risk_free: float = Field(0.02, ge=-0.1, le=0.5)
    benchmark: str | None = Field(None, min_length=3, max_length=32)

    @field_validator("tickers", mode="before")
    @classmethod
    def _ma_tickers(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip().upper() for v in values if str(v).strip()]
        if len(cleaned) < 2:
            raise ValueError("Select at least two assets.")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Tickers must be unique.")
        return cleaned

    @field_validator("benchmark")
    @classmethod
    def _ma_bench(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None


class ExperimentRequest(BacktestRequest):
    name: str = Field(min_length=1, max_length=200)
    notes: str = Field("", max_length=5000)


class VolatilityRequest(TickerRequest):
    windows: list[int] = Field(default_factory=lambda: [21, 63], min_length=1, max_length=4)
    ewma_decay: float = Field(0.94, ge=0.8, lt=1.0)

    @field_validator("windows")
    @classmethod
    def _windows(cls, value: list[int]) -> list[int]:
        if any(w < 5 or w > 500 for w in value):
            raise ValueError("Each rolling window must be between 5 and 500 days.")
        if len(set(value)) != len(value):
            raise ValueError("Rolling windows must be unique.")
        return sorted(value)


class RiskRequest(TickerRequest):
    benchmark: str | None = Field(None, min_length=3, max_length=32)
    risk_free: float = Field(0.02, ge=-0.1, le=0.5)
    confidences: list[float] = Field(default_factory=lambda: [0.95, 0.99], min_length=1, max_length=3)
    corr_tickers: list[str] | None = Field(None, max_length=8)

    @field_validator("benchmark")
    @classmethod
    def _bench(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None

    @field_validator("confidences")
    @classmethod
    def _conf(cls, values: list[float]) -> list[float]:
        if any(not 0.5 < c < 1.0 for c in values):
            raise ValueError("Confidence levels must be between 0.5 and 1.0.")
        return sorted(set(values))

    @field_validator("corr_tickers")
    @classmethod
    def _corr(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        cleaned = [v.strip().upper() for v in values if v.strip()]
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Correlation tickers must be unique.")
        return cleaned


class MonteCarloRequest(TickerRequest):
    horizon_days: int = Field(252, ge=1, le=2520)
    simulations: int = Field(2000, ge=10, le=20000)
    seed: int = Field(42, ge=0, le=2**32 - 1)
    mu: float | None = Field(None, ge=-1.0, le=1.0)
    sigma: float | None = Field(None, gt=0, le=3.0)
    initial_value: float | None = Field(None, gt=0, le=1_000_000)
    percentiles: list[float] = Field(default_factory=lambda: [5, 25, 50, 75, 95], min_length=2, max_length=9)

    @field_validator("percentiles")
    @classmethod
    def _pct(cls, values: list[float]) -> list[float]:
        if any(not 0 < p < 100 for p in values):
            raise ValueError("Percentiles must be between 0 and 100.")
        if values != sorted(values):
            raise ValueError("Percentiles must be sorted ascending.")
        return values


class AdvancedMonteCarloRequest(BaseModel):
    tickers: list[str] = Field(min_length=1, max_length=10)
    method: Literal["gbm", "historical", "block_bootstrap", "correlated_gbm"] = "historical"
    start: date | None = None
    end: date | None = None
    horizon_days: int = Field(252, ge=1, le=2520)
    simulations: int = Field(2000, ge=10, le=20000)
    seed: int = Field(42, ge=0, le=2**32 - 1)
    initial_value: float = Field(100.0, gt=0, le=1_000_000)
    block_size: int = Field(20, ge=2, le=120)
    percentiles: list[float] = Field(default_factory=lambda: [5, 25, 50, 75, 95], min_length=2, max_length=9)

    @field_validator("tickers", mode="before")
    @classmethod
    def _sim_tickers(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip().upper() for v in values if str(v).strip()]
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Tickers must be unique.")
        return cleaned

    @field_validator("percentiles")
    @classmethod
    def _sim_pct(cls, values: list[float]) -> list[float]:
        if any(not 0 < p < 100 for p in values):
            raise ValueError("Percentiles must be between 0 and 100.")
        if values != sorted(values):
            raise ValueError("Percentiles must be sorted ascending.")
        return values


class OptionRequest(BaseModel):
    spot: float = Field(100.0, gt=0, le=1_000_000)
    strike: float = Field(100.0, gt=0, le=1_000_000)
    time_years: float = Field(1.0, gt=0, le=30)
    rate: float = Field(0.04, ge=-0.1, le=0.5)
    volatility: float = Field(0.2, gt=0, le=3.0)
    dividend_yield: float = Field(0.0, ge=0, le=0.5)
    option_type: Literal["call", "put"] = "call"
    implied_price: float | None = Field(None, gt=0, le=1_000_000)


class ProjectCreateRequest(BaseModel):
    name: str = Field(min_length=3, max_length=200)
    hypothesis: str = Field(min_length=10, max_length=4000)
    description: str = Field("", max_length=5000)
    assumptions: list[str] = Field(default_factory=list, max_length=20)
    limitations: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("assumptions", "limitations")
    @classmethod
    def _nonempty(cls, values: list[str]) -> list[str]:
        cleaned = [value.strip() for value in values if value.strip()]
        if any(len(value) > 1000 for value in cleaned):
            raise ValueError("Each assumption or limitation must be at most 1000 characters.")
        return cleaned


class ProjectBacktestRequest(ExperimentRequest):
    pass


class ProjectVolatilityRequest(VolatilityRequest):
    name: str = Field(min_length=1, max_length=200)
    notes: str = Field("", max_length=5000)


class ProjectRiskRequest(RiskRequest):
    name: str = Field(min_length=1, max_length=200)
    notes: str = Field("", max_length=5000)


class MLRequest(TickerRequest):
    task: Literal["direction", "return"] = "direction"
    test_fraction: float = Field(0.3, ge=0.15, le=0.4)
    seed: int = Field(42, ge=0, le=2**32 - 1)
    include_ensemble: bool = True


class PortfolioRequest(BaseModel):
    tickers: list[str] = Field(min_length=2, max_length=10)
    start: date | None = None
    end: date | None = None
    risk_free: float = Field(0.02, ge=-0.1, le=0.5)
    frontier_points: int = Field(30, ge=5, le=100)
    max_weight: float = Field(1.0, ge=0.1, le=1.0)
    covariance: Literal["sample", "ledoit_wolf"] = "sample"

    @field_validator("tickers")
    @classmethod
    def _tickers(cls, values: list[str]) -> list[str]:
        cleaned = [v.strip().upper() for v in values if v.strip()]
        if len(cleaned) < 2:
            raise ValueError("Select at least two assets.")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Tickers must be unique.")
        return cleaned


class ProjectPortfolioRequest(PortfolioRequest):
    name: str = Field(min_length=1, max_length=200)
    notes: str = Field("", max_length=5000)


class NetworkNode(BaseModel):
    id: str = Field(min_length=1, max_length=16)
    name: str = Field(min_length=1, max_length=80)
    kind: Literal["bank", "fund", "sector", "asset_class"] = "bank"
    external_assets: float = Field(ge=0, le=1_000_000_000)
    external_liabilities: float = Field(0.0, ge=0, le=1_000_000_000)
    asset_class_exposures: dict[str, float] = Field(default_factory=dict)
    x: float = Field(0.5, ge=0, le=1)
    y: float = Field(0.5, ge=0, le=1)

    @field_validator("asset_class_exposures")
    @classmethod
    def _exposure_weights(cls, values: dict[str, float]) -> dict[str, float]:
        if len(values) > 12:
            raise ValueError("At most 12 asset-class exposures are supported.")
        for key, value in values.items():
            if not -1 <= value <= 1:
                raise ValueError("Asset-class weights must be between -100% and 100%.")
        return values


class NetworkEdge(BaseModel):
    source: str = Field(min_length=1, max_length=16)
    target: str = Field(min_length=1, max_length=16)
    amount: float = Field(ge=0, le=1_000_000_000)


class NetworkSimulateRequest(BaseModel):
    preset: str = Field("ring-6", max_length=64)
    nodes: list[NetworkNode] | None = Field(None, max_length=40)
    edges: list[NetworkEdge] | None = Field(None, max_length=200)
    shock: dict[str, float] = Field(default_factory=dict)
    lgd: float = Field(0.6, ge=0, le=1)
    model: Literal["clearing", "threshold"] = "clearing"

    @field_validator("shock")
    @classmethod
    def _shock_bounds(cls, values: dict[str, float]) -> dict[str, float]:
        if len(values) > 12:
            raise ValueError("At most 12 asset-class shocks are supported.")
        for key, value in values.items():
            if not -1 <= value <= 0:
                raise ValueError("Asset-class shocks must be between -100% and 0%.")
        return values


class NetworkCompareRequest(BaseModel):
    presets: list[str] | None = Field(None, max_length=10)
    shock: dict[str, float] = Field(default_factory=dict)
    lgd: float = Field(0.6, ge=0, le=1)

    @field_validator("shock")
    @classmethod
    def _shock(cls, values: dict[str, float]) -> dict[str, float]:
        for value in values.values():
            if not -1 <= value <= 0:
                raise ValueError("Asset-class shocks must be between -100% and 0%.")
        return values


class ResearchAuditRequest(TickerRequest):
    strategy: str = Field("ma_crossover", max_length=32)
    cost_bps: float = Field(10.0, ge=0, le=500)
    signal_lag: int = Field(1, ge=0, le=5)
    parameter_trials: int = Field(1, ge=1, le=100_000)
    trial_sharpes: list[float] | None = Field(None, max_length=500)
    train_start: date | None = None
    train_end: date | None = None
    test_start: date | None = None
    test_end: date | None = None
    stated_out_of_sample: bool = False
    risk_free: float = Field(0.02, ge=-0.1, le=0.5)
    minimum_observations: int = Field(252, ge=30, le=10_000)

    @field_validator("trial_sharpes")
    @classmethod
    def _sharpes(cls, values: list[float] | None) -> list[float] | None:
        if values is None:
            return None
        for value in values:
            if not -20 <= value <= 20:
                raise ValueError("Trial Sharpe ratios must be between -20 and 20.")
        return values


class WorkflowRequest(BaseModel):
    name: str = Field("Untitled workflow", min_length=1, max_length=120)
    nodes: list[dict[str, Any]] = Field(min_length=1, max_length=20)
    edges: list[dict[str, Any]] = Field(default_factory=list, max_length=40)


class FactorRequest(TickerRequest):
    risk_free: float = Field(0.02, ge=-0.1, le=0.5)
    momentum_lookback: int = Field(126, ge=20, le=504)
    factors: list[FactorName] = Field(
        default_factory=lambda: ["MKT", "SMB", "HML", "RMW", "CMA"], min_length=1, max_length=6
    )

    @field_validator("factors")
    @classmethod
    def _factors(cls, values: list[str]) -> list[str]:
        order = ["MKT", "SMB", "HML", "RMW", "CMA", "MOM"]
        if any(v not in order for v in values):
            raise ValueError(f"Unknown factor. Allowed: {', '.join(order)}.")
        return sorted(set(values), key=order.index)
