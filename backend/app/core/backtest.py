"""Long-only single-asset backtesting engine with explicit look-ahead controls.

Timing convention
-----------------
A strategy signal at close ``t`` uses only data available through ``t``. The
position is applied to the return from close ``t`` to close ``t+1`` by shifting
the signal one bar. Turnover is charged on the execution bar at ``cost_bps``
per unit of notional traded. Buy-and-hold is invested from the first bar (it
requires no signal), while the benchmark is the underlying asset's buy-and-hold
return series without costs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

from . import data as data_module
from . import metrics
from .errors import DataError

StrategyName = Literal["buy_hold", "ma_crossover", "momentum", "mean_reversion"]

STRATEGY_LABELS = {
    "buy_hold": "Buy & hold",
    "ma_crossover": "Moving-average crossover",
    "momentum": "Time-series momentum",
    "mean_reversion": "Mean reversion",
}

STRATEGY_DESCRIPTIONS = {
    "buy_hold": "Fully invested from the first observation; a cost-adjusted passive baseline.",
    "ma_crossover": "Long when the fast simple moving average is above the slow simple moving average.",
    "momentum": "Long when the trailing lookback return is positive.",
    "mean_reversion": "Enter long when close is `entry_z` standard deviations below its rolling mean; exit when the z-score recovers to `exit_z`.",
}


@dataclass
class BacktestConfig:
    strategy: StrategyName = "ma_crossover"
    fast_window: int = 20
    slow_window: int = 100
    lookback: int = 126
    ma_window: int = 20
    entry_z: float = 1.0
    exit_z: float = 0.0
    cost_bps: float = 10.0
    risk_free: float = 0.02

    def validate(self, n_obs: int) -> None:
        if self.strategy not in STRATEGY_LABELS:
            raise DataError(f"Unknown strategy '{self.strategy}'.")
        if self.cost_bps < 0 or self.cost_bps > 500:
            raise DataError("cost_bps must be between 0 and 500.")
        if not -0.1 <= self.risk_free <= 0.5:
            raise DataError("risk_free must be between -10% and 50%.")
        used = {
            "ma_crossover": ("fast_window", "slow_window"),
            "momentum": ("lookback",),
            "mean_reversion": ("ma_window",),
        }.get(self.strategy, ())
        for name in used:
            value = int(getattr(self, name))
            if value < 2:
                raise DataError(f"{name} must be at least 2.")
            if value >= n_obs:
                raise DataError(f"{name} ({value}) must be smaller than the number of observations ({n_obs}).")
        if self.strategy == "ma_crossover" and self.fast_window >= self.slow_window:
            raise DataError("fast_window must be smaller than slow_window.")
        if self.strategy == "mean_reversion" and self.ma_window < 5:
            raise DataError("ma_window must be at least 5 for mean reversion.")
        if self.entry_z <= 0 or self.entry_z > 5:
            raise DataError("entry_z must be in (0, 5].")
        if not -5 <= self.exit_z < self.entry_z:
            raise DataError("exit_z must be smaller than entry_z (typically 0).")

    def params(self) -> dict:
        keys = ["fast_window", "slow_window", "lookback", "ma_window", "entry_z", "exit_z", "cost_bps", "risk_free"]
        return {k: getattr(self, k) for k in keys}


@dataclass
class BacktestResult:
    payload: dict
    equity: pd.Series
    returns: pd.Series = field(repr=False, default_factory=lambda: pd.Series(dtype=float))


def catalogue() -> dict:
    defaults = BacktestConfig()
    return {
        "strategies": [
            {
                "id": name,
                "label": STRATEGY_LABELS[name],
                "description": STRATEGY_DESCRIPTIONS[name],
                "parameters": _strategy_parameters(name, defaults),
            }
            for name in STRATEGY_LABELS
        ],
        "cost_bps": {"default": defaults.cost_bps, "range": [0, 500]},
        "notes": [
            "Signals are lagged one bar; positions earn next-bar returns.",
            "Long-only 0/1 exposure; costs charged on turnover.",
        ],
    }


def _strategy_parameters(name: str, defaults: BacktestConfig) -> list[str]:
    if name == "ma_crossover":
        return ["fast_window", "slow_window"]
    if name == "momentum":
        return ["lookback"]
    if name == "mean_reversion":
        return ["ma_window", "entry_z", "exit_z"]
    return []


def _warmup_flat(series: pd.Series) -> pd.Series:
    return series.fillna(0.0).clip(0.0, 1.0)


def generate_signal(close: pd.Series, cfg: BacktestConfig) -> tuple[pd.Series, dict]:
    """Signal in {0,1} observed at the close of each bar, before the one-bar lag."""
    indicators: dict[str, pd.Series] = {}
    if cfg.strategy == "buy_hold":
        signal = pd.Series(1.0, index=close.index)
    elif cfg.strategy == "ma_crossover":
        fast = close.rolling(cfg.fast_window, min_periods=cfg.fast_window).mean()
        slow = close.rolling(cfg.slow_window, min_periods=cfg.slow_window).mean()
        indicators["fast_ma"] = fast
        indicators["slow_ma"] = slow
        signal = _warmup_flat((fast > slow).astype(float))
    elif cfg.strategy == "momentum":
        trailing = close.pct_change(cfg.lookback)
        indicators["trailing_return"] = trailing
        signal = _warmup_flat((trailing > 0).astype(float))
    elif cfg.strategy == "mean_reversion":
        mean = close.rolling(cfg.ma_window, min_periods=cfg.ma_window).mean()
        std = close.rolling(cfg.ma_window, min_periods=cfg.ma_window).std(ddof=1)
        z = (close - mean) / std.replace(0.0, np.nan)
        indicators["rolling_mean"] = mean
        indicators["zscore"] = z
        position = 0.0
        values: list[float] = []
        for zt in z.to_numpy(dtype=float):
            if np.isnan(zt):
                values.append(position)
                continue
            if position == 0.0 and zt <= -cfg.entry_z:
                position = 1.0
            elif position == 1.0 and zt >= cfg.exit_z:
                position = 0.0
            values.append(position)
        signal = pd.Series(values, index=close.index)
    else:  # pragma: no cover - guarded by validate
        raise DataError(f"Unknown strategy '{cfg.strategy}'.")
    return signal.astype(float), indicators


def _trade_log(close: pd.Series, position: pd.Series, cost_rate: float) -> list[dict]:
    """Reconstruct executions consistent with the return accounting.

    ``position_t`` is the exposure that earns return ``t``; it was established at
    the close of ``t-1`` (except buy-and-hold from bar 0). A run of ones starting
    at ``i`` therefore executed at close ``i-1``, and a run ending at ``j-1`` was
    sold at close ``j-1``. The previous implementation dated fills one bar late.
    """
    trades: list[dict] = []
    n = len(position)
    values = position.to_numpy()
    i = 0
    while i < n:
        if values[i] == 1.0 and (i == 0 or values[i - 1] == 0.0):
            entry_exec = 0 if i == 0 else i - 1
            j = i
            while j < n and values[j] == 1.0:
                j += 1
            is_open = j >= n
            exit_exec = j - 1
            entry_px = float(close.iloc[entry_exec])
            exit_px = float(close.iloc[exit_exec])
            gross = exit_px / entry_px - 1.0
            trades.append(
                {
                    "entry_date": str(close.index[entry_exec].date()),
                    "exit_date": None if is_open else str(close.index[exit_exec].date()),
                    "entry_price": entry_px,
                    "exit_price": exit_px,
                    "holding_days": int((close.index[exit_exec] - close.index[entry_exec]).days),
                    "gross_return": gross,
                    "net_return": gross - (cost_rate if is_open else 2.0 * cost_rate),
                    **({"open": True} if is_open else {}),
                }
            )
            i = j
        else:
            i += 1
    return trades


def run_backtest(ticker: str, start=None, end=None, cfg: BacktestConfig | None = None, benchmark: str | None = None) -> BacktestResult:
    cfg = cfg or BacktestConfig()
    close = data_module.load_close(ticker, start, end, min_obs=data_module.MIN_OBSERVATIONS)
    cfg.validate(len(close))
    asset_returns = close.pct_change().fillna(0.0)
    signal, indicators = generate_signal(close, cfg)

    if cfg.strategy == "buy_hold":
        position = signal.copy()
    else:
        position = signal.shift(1).fillna(0.0)
    turnover = position.diff().abs()
    turnover.iloc[0] = abs(float(position.iloc[0]))
    cost_rate = cfg.cost_bps / 10_000.0
    gross_returns = position * asset_returns
    net_returns = gross_returns - turnover * cost_rate
    net_returns.index = close.index
    equity = metrics.equity_curve(net_returns)
    drawdown = metrics.drawdown_series(equity)

    benchmark_ticker = benchmark or data_module.benchmark_ticker()
    try:
        bench_close = data_module.load_close(benchmark_ticker, start, end, min_obs=2).reindex(close.index).dropna()
        bench_returns = bench_close.pct_change().dropna()
        bench_equity = metrics.equity_curve(bench_returns)
    except DataError:
        bench_returns = asset_returns.copy()
        bench_equity = metrics.equity_curve(bench_returns)
        benchmark_ticker = str(ticker)

    summary = metrics.summarize_returns(net_returns, bench_returns, cfg.risk_free)
    gross_cagr = metrics.annualized_return(gross_returns)
    net_cagr = metrics.annualized_return(net_returns)

    trades = _trade_log(close, position, cost_rate)
    yearly = metrics.calendar_year_returns(net_returns, bench_returns)

    indicator_payload = {}
    for name, series in indicators.items():
        if name in {"fast_ma", "slow_ma"}:
            indicator_payload[name] = [None if pd.isna(v) else float(v) for v in series.to_numpy()]

    result = {
        "ticker": str(ticker).upper(),
        "strategy": cfg.strategy,
        "strategy_label": STRATEGY_LABELS[cfg.strategy],
        "strategy_description": STRATEGY_DESCRIPTIONS[cfg.strategy],
        "benchmark_ticker": benchmark_ticker,
        "params": {"strategy": cfg.strategy, **cfg.params()},
        "dates": [str(ts.date()) for ts in close.index],
        "close": [float(v) for v in close.to_numpy()],
        "indicators": indicator_payload,
        "equity": {
            "strategy": [float(v) for v in equity.to_numpy()],
            "benchmark": [float(v) for v in bench_equity.reindex(close.index).ffill().fillna(1.0).to_numpy()],
        },
        "drawdown": {
            "strategy": [float(v) for v in drawdown.to_numpy()],
            "benchmark": [
                float(v)
                for v in metrics.drawdown_series(bench_equity.reindex(close.index).ffill().fillna(1.0)).to_numpy()
            ],
        },
        "position": [float(v) for v in position.to_numpy()],
        "metrics": summary,
        "cost_drag_annualized": float(gross_cagr - net_cagr),
        "turnover": {
            "average_daily": float(turnover.mean()),
            "annualized": float(turnover.mean() * metrics.TRADING_DAYS),
            "total": float(turnover.sum()),
        },
        "exposure": float(position.mean()),
        "num_trades": int(len(trades)),
        "trades": trades[-200:],
        "trades_truncated": max(0, len(trades) - 200),
        "yearly": [
            {"year": y.year, "strategy_return": y.strategy_return, "benchmark_return": y.benchmark_return}
            for y in yearly
        ],
        "assumptions": [
            "Signals use only information available at the signal bar's close; the position is applied one bar later.",
            "Execution is at the close of the bar on which the position changes; no intraday fills or slippage beyond cost_bps.",
            "Costs are charged on absolute position turnover at cost_bps per unit of notional.",
            "Buy-and-hold starts invested on the first bar; benchmark returns are costless.",
            "Single asset, long-only (0/1), no borrow, taxes, dividends, or market impact.",
            "Synthetic data is not a test of real-world strategy performance.",
        ],
        "data_notice": data_module.notice_for(str(ticker).upper()),
        "dataset": {
            "is_synthetic": data_module.is_synthetic_ticker(str(ticker).upper()),
            "ticker": str(ticker).upper(),
            "start": str(close.index[0].date()),
            "end": str(close.index[-1].date()),
            "observations": int(len(close)),
        },
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }
    return BacktestResult(payload=result, equity=equity, returns=net_returns)
