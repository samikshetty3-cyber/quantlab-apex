"""Multi-asset strategy simulation with cash accounting and execution delay.

Weights are decided using closes through ``t`` and traded at the close ``t+1``
by default. Holdings drift with prices between rebalances; turnover is measured
against current dollar holdings, not against the prior target. Costs (commission
plus slippage) are deducted from cash. This is a research simulator, not an
execution system.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy.optimize import minimize

from . import data as data_module
from . import metrics
from .errors import DataError, OptimizationError

TRADING_DAYS = metrics.TRADING_DAYS
MODES = ("equal", "inverse_vol", "risk_parity", "max_diversification", "momentum")


def _cap(weights: np.ndarray, cap: float) -> np.ndarray:
    """Iteratively cap weights and redistribute excess pro rata to uncapped names."""
    w = np.clip(weights.astype(float), 0.0, None)
    total = w.sum()
    if total <= 0:
        return np.full(len(w), 1.0 / len(w))
    w = w / total
    if cap >= 1.0 or len(w) * cap < 1.0 - 1e-12:
        return w
    for _ in range(100):
        over = w > cap + 1e-12
        if not over.any():
            break
        excess = float((w[over] - cap).sum())
        w[over] = cap
        room = ~over
        if not room.any():
            break
        base = w[room]
        if base.sum() <= 0:
            w[room] += excess / room.sum()
        else:
            w[room] += excess * base / base.sum()
    return w / w.sum()


def _cov(returns: pd.DataFrame) -> np.ndarray:
    cov = returns.cov().to_numpy() * TRADING_DAYS
    cov = (cov + cov.T) / 2
    eig = np.linalg.eigvalsh(cov)
    if eig.min() <= 0:
        cov += np.eye(len(cov)) * (abs(eig.min()) + 1e-10)
    return cov


def risk_parity_weights(cov: np.ndarray) -> np.ndarray:
    """Equal risk-contribution weights via constrained SLSQP."""
    n = len(cov)
    target = np.full(n, 1.0 / n)

    def objective(w: np.ndarray) -> float:
        var = float(w @ cov @ w)
        if var <= 0:
            return 1e6
        rc = w * (cov @ w) / var
        return float(np.sum((rc - target) ** 2))

    result = minimize(
        objective,
        x0=np.full(n, 1.0 / n),
        method="SLSQP",
        bounds=[(1e-8, 1.0)] * n,
        constraints=[{"type": "eq", "fun": lambda w: float(w.sum() - 1.0)}],
        options={"maxiter": 1000, "ftol": 1e-14},
    )
    if not result.success:
        raise OptimizationError(f"Risk parity did not converge: {result.message}")
    w = np.clip(result.x, 0, None)
    return w / w.sum()


def max_diversification_weights(cov: np.ndarray) -> np.ndarray:
    """Maximize sum(w*sigma) / portfolio_vol (Choueifaty & Coignard ratio)."""
    sigma = np.sqrt(np.diag(cov))

    def objective(w: np.ndarray) -> float:
        vol = math.sqrt(max(float(w @ cov @ w), 1e-18))
        return -float(w @ sigma) / vol

    result = minimize(
        objective,
        x0=np.full(len(cov), 1.0 / len(cov)),
        method="SLSQP",
        bounds=[(0.0, 1.0)] * len(cov),
        constraints=[{"type": "eq", "fun": lambda w: float(w.sum() - 1.0)}],
        options={"maxiter": 1000, "ftol": 1e-12},
    )
    if not result.success:
        raise OptimizationError(f"Max-diversification did not converge: {result.message}")
    w = np.clip(result.x, 0, None)
    return w / w.sum()


def target_weights(
    closes: pd.DataFrame,
    mode: str,
    *,
    lookback: int = 126,
    max_weight: float = 1.0,
    risk_free: float = 0.02,
) -> tuple[np.ndarray, float]:
    """Allocate at a decision close. Returns (risky weights, cash weight)."""
    if mode not in MODES:
        raise DataError(f"Unknown weighting mode '{mode}'.")
    n = closes.shape[1]
    if mode == "equal":
        w = np.full(n, 1.0 / n)
        return _cap(w, max_weight), 1.0 - float(_cap(w, max_weight).sum())
    if len(closes) < max(40, min(lookback, len(closes))):
        raise DataError("Not enough history to estimate allocation weights.")
    returns = closes.pct_change().dropna()
    window = returns.tail(min(lookback, len(returns)))
    cov = _cov(window)
    if mode == "inverse_vol":
        vol = np.sqrt(np.diag(cov))
        w = (1.0 / np.maximum(vol, 1e-12))
    elif mode == "risk_parity":
        w = risk_parity_weights(cov)
    elif mode == "max_diversification":
        w = max_diversification_weights(cov)
    else:  # momentum
        trailing = closes.iloc[-1] / closes.iloc[0] - 1.0
        positive = trailing[trailing > 0].sort_values(ascending=False)
        if positive.empty:
            return np.zeros(n), 1.0
        k = max(1, min(len(positive), math.ceil(n / 2)))
        chosen = positive.index[:k]
        w = np.array([1.0 / k if col in chosen else 0.0 for col in closes.columns])
    w = _cap(w, max_weight)
    risky = float(w.sum())
    return w, 1.0 - risky


def simulate(
    tickers: list[str],
    *,
    start=None,
    end=None,
    mode: str = "equal",
    rebalance_days: int = 63,
    lookback: int = 126,
    cost_bps: float = 10.0,
    slippage_bps: float = 0.0,
    execution_delay: int = 1,
    max_weight: float = 1.0,
    initial_capital: float = 1_000_000.0,
    risk_free: float = 0.02,
    benchmark: str | None = None,
) -> dict:
    if len(tickers) < 2:
        raise DataError("Select at least two assets for a multi-asset simulation.")
    if len(tickers) > 10:
        raise DataError("At most 10 assets are supported.")
    if not 5 <= rebalance_days <= 504:
        raise DataError("rebalance_days must be between 5 and 504.")
    if not 20 <= lookback <= 756:
        raise DataError("lookback must be between 20 and 756.")
    if execution_delay not in (0, 1):
        raise DataError("execution_delay must be 0 or 1 bars.")
    if not 0.05 <= max_weight <= 1.0:
        raise DataError("max_weight must be between 0.05 and 1.0.")
    if len(tickers) * max_weight < 1.0:
        raise DataError("max_weight is too low to be fully invested across the selected assets.")
    if not 0 <= cost_bps <= 500 or not 0 <= slippage_bps <= 500:
        raise DataError("cost_bps and slippage_bps must be between 0 and 500.")
    if initial_capital <= 0:
        raise DataError("initial_capital must be positive.")
    closes = data_module.align_closes(tickers, start, end)
    assets = [str(c).upper() for c in closes.columns]
    closes.columns = assets
    n_days, n_assets = closes.shape
    if n_days < max(120, lookback + 5):
        raise DataError("Not enough overlapping history for the selected lookback.")
    prices = closes.to_numpy(dtype=float)
    rate = (cost_bps + slippage_bps) / 10_000.0

    decision_indices = list(range(max(lookback, 60), n_days - 1, rebalance_days))
    trade_indices = [min(i + execution_delay, n_days - 1) for i in decision_indices]
    schedule = dict(zip(trade_indices, decision_indices))
    first_exec = trade_indices[0]

    cash = float(initial_capital)
    shares = np.zeros(n_assets)
    sim_index = closes.index[first_exec:]
    equity = np.zeros(len(sim_index))
    equity[0] = initial_capital
    weights_rows: list[dict] = []
    trades: list[dict] = []
    total_cost = 0.0
    total_turnover = 0.0

    def rebalance(day: int, slot: int) -> None:
        nonlocal cash, shares, total_cost, total_turnover
        decision = schedule[day]
        try:
            w, cash_w = target_weights(
                closes.iloc[: decision + 1],
                mode,
                lookback=lookback,
                max_weight=max_weight,
                risk_free=risk_free,
            )
        except (DataError, OptimizationError):
            w, cash_w = np.zeros(n_assets), 1.0
        cash_w = max(0.0, min(1.0, cash_w))
        value_before = cash + float(shares @ prices[day])
        current_dollars = shares * prices[day]
        target_w = np.append(w, cash_w)
        current_w = np.append(current_dollars, cash) / value_before
        trade_notional = float(np.abs(target_w - current_w).sum() * value_before)
        cost = trade_notional * rate
        cash -= cost
        total_cost += cost
        total_turnover += trade_notional / value_before
        value_after = cash + float(shares @ prices[day])
        target_dollars = w * value_after
        shares = np.divide(target_dollars, prices[day], out=np.zeros_like(shares), where=prices[day] > 0)
        cash = value_after * cash_w
        equity[slot] = cash + float(shares @ prices[day])
        weights_rows.append(
            {
                "decision_date": str(closes.index[decision].date()),
                "execution_date": str(closes.index[day].date()),
                "weights": {asset: float(x) for asset, x in zip(assets, w)},
                "cash_weight": float(cash_w),
                "portfolio_value": float(equity[slot]),
                "turnover": float(trade_notional / value_before),
                "cost": float(cost),
            }
        )
        trades.append(
            {
                "date": str(closes.index[day].date()),
                "decision_date": str(closes.index[decision].date()),
                "notional": float(trade_notional),
                "turnover_pct": float(trade_notional / value_before),
                "cost": float(cost),
            }
        )

    for day in range(first_exec, n_days):
        slot = day - first_exec
        if slot == 0:
            rebalance(day, slot)
            # Rebalancing at the start sets the initial holdings; its cost is a
            # capital charge reflected in the first equity observation.
        else:
            equity[slot] = cash + float(shares @ prices[day])
            if day in schedule:
                rebalance(day, slot)

    eq = pd.Series(equity, index=sim_index)
    daily_returns = eq.pct_change().fillna(0.0)
    dd = metrics.drawdown_series(eq)

    # Costless equal-weight buy-and-hold benchmark over the same window.
    if benchmark:
        try:
            bench_close = data_module.load_close(benchmark, start, end, min_obs=60).reindex(sim_index).ffill().dropna()
            bench_returns = bench_close.pct_change().fillna(0.0)
            benchmark_ticker = str(benchmark).upper()
        except DataError:
            bench_returns = closes.loc[sim_index].pct_change().fillna(0.0).mean(axis=1)
            benchmark_ticker = "equal_weight"
    else:
        bench_returns = closes.loc[sim_index].pct_change().fillna(0.0).mean(axis=1)
        benchmark_ticker = "equal_weight_buy_hold"
    bench_eq = metrics.equity_curve(bench_returns) * initial_capital
    summary = metrics.summarize_returns(daily_returns, bench_returns, risk_free)
    yearly = metrics.calendar_year_returns(daily_returns, bench_returns)

    return {
        "assets": assets,
        "mode": mode,
        "mode_label": {
            "equal": "Equal weight",
            "inverse_vol": "Inverse volatility",
            "risk_parity": "Risk parity",
            "max_diversification": "Maximum diversification",
            "momentum": "Cross-sectional momentum with cash",
        }[mode],
        "benchmark_ticker": benchmark_ticker,
        "parameters": {
            "rebalance_days": rebalance_days,
            "lookback": lookback,
            "cost_bps": cost_bps,
            "slippage_bps": slippage_bps,
            "execution_delay_bars": execution_delay,
            "max_weight": max_weight,
            "initial_capital": initial_capital,
            "risk_free": risk_free,
        },
        "window": {
            "start": str(sim_index[0].date()),
            "end": str(sim_index[-1].date()),
            "observations": int(len(sim_index)),
            "rebalances": len(weights_rows),
        },
        "dates": [str(ts.date()) for ts in sim_index],
        "equity": {"strategy": [float(v) for v in eq.to_numpy()], "benchmark": [float(v) for v in bench_eq.to_numpy()]},
        "drawdown": {"strategy": [float(v) for v in dd.to_numpy()]},
        "weights_history": weights_rows,
        "trades": trades[-200:],
        "trades_truncated": max(0, len(trades) - 200),
        "total_cost": float(total_cost),
        "cost_drag_pct_of_initial": float(total_cost / initial_capital),
        "turnover": {
            "total": float(total_turnover),
            "per_rebalance": float(total_turnover / max(len(weights_rows), 1)),
            "annualized": float(total_turnover / max((len(sim_index) / TRADING_DAYS), 1e-9)),
        },
        "metrics": summary,
        "yearly": [
            {"year": y.year, "strategy_return": y.strategy_return, "benchmark_return": y.benchmark_return}
            for y in yearly
        ],
        "constraints": {
            "long_only": True,
            "max_weight": max_weight,
            "cash_allowed": True,
            "leverage": False,
            "shorting": False,
        },
        "assumptions": [
            "Allocation uses trailing closes through the decision date; execution occurs at the next close by default.",
            "Holdings drift between rebalances; turnover is measured on dollar holdings at execution.",
            "Costs combine commission and slippage in basis points of traded notional and are deducted from cash.",
            "No market impact, borrow, taxes, dividends, or intraday execution; fills occur at the close.",
            "The benchmark is a costless equal-weight buy-and-hold portfolio unless a benchmark ticker is supplied.",
            "Risk-parity and max-diversification use sample covariance over the trailing window and are estimation-sensitive.",
        ],
        "data_notice": data_module.notice_for_many(assets),
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }
