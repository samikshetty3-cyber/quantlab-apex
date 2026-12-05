"""Out-of-sample validation, sensitivity, and multiple-testing diagnostics.

Method summary
--------------
Walk-forward: for each fold, candidate parameters are ranked on a trailing
training block only. The chosen configuration is applied to the next block after
an embargo gap. Test positions are generated causally from data available at each
close and applied one bar later. Turnover costs are charged across the stitched
out-of-sample path, including parameter-change boundaries.

This is a **rolling** (not anchored) walk-forward. It does not solve every form
of selection bias: overlapping test windows are absent, but repeated selection
across folds still means the aggregate OOS result is not a single independent
test. The deflated Sharpe ratio quantifies one specific selection channel.
"""

from __future__ import annotations

import math
from itertools import product

import numpy as np
import pandas as pd
from scipy import stats

from . import backtest as engine
from . import data as data_module
from . import metrics
from .errors import DataError

MIN_TRAIN = 120
MIN_TEST = 40


def _sharpe(returns: pd.Series, risk_free: float) -> float:
    return metrics.sharpe_ratio(returns.dropna(), risk_free)


def _grid(strategy: str, fast_grid, slow_grid, lookback_grid, ma_grid) -> list[dict]:
    if strategy == "buy_hold":
        return [{}]
    if strategy == "ma_crossover":
        pairs = [(f, s) for f, s in product(fast_grid, slow_grid) if f < s]
        if not pairs:
            raise DataError("The moving-average grid needs at least one fast < slow pair.")
        return [{"fast_window": int(f), "slow_window": int(s)} for f, s in pairs][:120]
    if strategy == "momentum":
        return [{"lookback": int(v)} for v in lookback_grid][:60]
    if strategy == "mean_reversion":
        return [{"ma_window": int(v)} for v in ma_grid][:60]
    raise DataError(f"Unknown strategy '{strategy}'.")


def _net_returns(close: pd.Series, cfg: engine.BacktestConfig) -> pd.Series:
    """Causal net returns for a close slice, including initial entry cost."""
    cfg.validate(len(close))
    asset = close.pct_change().fillna(0.0)
    signal, _ = engine.generate_signal(close, cfg)
    position = signal.copy() if cfg.strategy == "buy_hold" else signal.shift(1).fillna(0.0)
    turnover = position.diff().abs()
    turnover.iloc[0] = abs(float(position.iloc[0]))
    return position * asset - turnover * (cfg.cost_bps / 10_000.0)


def _positions(close: pd.Series, cfg: engine.BacktestConfig) -> pd.Series:
    signal, _ = engine.generate_signal(close, cfg)
    return signal.copy() if cfg.strategy == "buy_hold" else signal.shift(1).fillna(0.0)


def walk_forward(
    ticker: str,
    *,
    strategy: str,
    start=None,
    end=None,
    benchmark: str | None = None,
    cost_bps: float = 10.0,
    risk_free: float = 0.02,
    train_days: int = 756,
    test_days: int = 252,
    embargo_days: int = 5,
    fast_grid: list[int] | None = None,
    slow_grid: list[int] | None = None,
    lookback_grid: list[int] | None = None,
    ma_grid: list[int] | None = None,
) -> dict:
    if train_days < MIN_TRAIN:
        raise DataError(f"train_days must be at least {MIN_TRAIN}.")
    if test_days < MIN_TEST:
        raise DataError(f"test_days must be at least {MIN_TEST}.")
    if not 0 <= embargo_days <= 60:
        raise DataError("embargo_days must be between 0 and 60.")
    close = data_module.load_close(ticker, start, end, min_obs=MIN_TRAIN + MIN_TEST + embargo_days + 2)
    n = len(close)
    candidates = _grid(
        strategy,
        fast_grid or [5, 10, 20, 50],
        slow_grid or [50, 100, 150, 200],
        lookback_grid or [21, 63, 126, 252],
        ma_grid or [10, 20, 50, 100],
    )
    asset_returns = close.pct_change().fillna(0.0)
    oos_positions = pd.Series(np.nan, index=close.index)
    folds: list[dict] = []
    selection_counts: dict[str, int] = {}
    cursor = 0
    while cursor + train_days + embargo_days + MIN_TEST <= n:
        train_start = cursor
        train_end = cursor + train_days
        test_start = train_end + embargo_days
        test_end = min(test_start + test_days, n)
        if test_end - test_start < MIN_TEST:
            break
        train_close = close.iloc[train_start:train_end]
        best = None
        trial_rows = []
        for candidate in candidates:
            cfg = engine.BacktestConfig(
                strategy=strategy, cost_bps=cost_bps, risk_free=risk_free, **candidate
            )
            try:
                ret = _net_returns(train_close, cfg).dropna()
            except DataError:
                continue
            if len(ret) < MIN_TEST:
                continue
            score = _sharpe(ret, risk_free)
            key = ",".join(f"{k}={v}" for k, v in candidate.items()) or "buy_hold"
            trial_rows.append({"params": candidate, "train_sharpe": score})
            if best is None or score > best[0]:
                best = (score, candidate, key)
        if best is None:
            cursor += test_days
            continue
        train_sharpe, chosen, key = best
        selection_counts[key] = selection_counts.get(key, 0) + 1
        cfg = engine.BacktestConfig(strategy=strategy, cost_bps=cost_bps, risk_free=risk_free, **chosen)
        # Generate positions on all information available through each test close,
        # then retain only the test days. Shifting happens inside _positions.
        prefix = close.iloc[:test_end]
        position = _positions(prefix, cfg).reindex(close.index[test_start:test_end])
        oos_positions.iloc[test_start:test_end] = position.to_numpy()
        test_returns = position * asset_returns.reindex(position.index)
        folds.append(
            {
                "fold": len(folds) + 1,
                "train_start": str(close.index[train_start].date()),
                "train_end": str(close.index[train_end - 1].date()),
                "test_start": str(close.index[test_start].date()),
                "test_end": str(close.index[test_end - 1].date()),
                "embargo_days": embargo_days,
                "selected_params": chosen,
                "selection_key": key,
                "train_sharpe": float(train_sharpe),
                "train_observations": int(train_days),
                "test_observations": int(test_end - test_start),
                "test_total_return": float((1 + test_returns).prod() - 1),
                "test_sharpe": float(_sharpe(test_returns, risk_free)),
                "test_max_drawdown": metrics.max_drawdown(metrics.equity_curve(test_returns)),
                "trials": len(trial_rows),
            }
        )
        cursor += test_days

    if not folds:
        raise DataError(
            "Not enough observations for one walk-forward fold. Reduce train_days/test_days or extend the window."
        )

    valid = oos_positions.dropna()
    position = oos_positions.loc[valid.index]
    turnover = position.diff().abs()
    turnover.iloc[0] = abs(float(position.iloc[0]))
    net = position * asset_returns.reindex(position.index) - turnover * (cost_bps / 10_000.0)
    equity = metrics.equity_curve(net)
    drawdown = metrics.drawdown_series(equity)

    benchmark_ticker = benchmark or data_module.benchmark_ticker()
    try:
        bench_close = data_module.load_close(benchmark_ticker, start, end, min_obs=2).reindex(close.index).dropna()
        bench_returns = bench_close.pct_change().dropna()
        bench_equity = metrics.equity_curve(bench_returns).reindex(position.index).ffill().fillna(1.0)
        bench_returns = bench_returns.reindex(position.index).dropna()
    except DataError:
        bench_returns = asset_returns.reindex(position.index)
        bench_equity = metrics.equity_curve(bench_returns)
        benchmark_ticker = str(ticker).upper()

    summary = metrics.summarize_returns(net, bench_returns, risk_free)
    return {
        "ticker": str(ticker).upper(),
        "strategy": strategy,
        "strategy_label": engine.STRATEGY_LABELS[strategy],
        "benchmark_ticker": benchmark_ticker,
        "method": "Rolling walk-forward with embargo; parameters selected on trailing block only.",
        "parameters": {
            "train_days": train_days,
            "test_days": test_days,
            "embargo_days": embargo_days,
            "cost_bps": cost_bps,
            "risk_free": risk_free,
            "candidate_count": len(candidates),
            "folds": len(folds),
            "candidates": candidates,
        },
        "coverage": {
            "start": str(position.index[0].date()),
            "end": str(position.index[-1].date()),
            "observations": int(len(net)),
            "share_of_available_sample": float(len(net) / n),
        },
        "folds": folds,
        "selection_stability": [
            {"params": key, "folds_selected": count, "share": count / len(folds)}
            for key, count in sorted(selection_counts.items(), key=lambda item: -item[1])
        ],
        "dates": [str(ts.date()) for ts in position.index],
        "equity": {"strategy": [float(v) for v in equity.to_numpy()], "benchmark": [float(v) for v in bench_equity.to_numpy()]},
        "drawdown": {"strategy": [float(v) for v in drawdown.to_numpy()]},
        "position": [float(v) for v in position.to_numpy()],
        "returns": [float(v) for v in net.to_numpy()],
        "metrics": summary,
        "turnover": {
            "average_daily": float(turnover.mean()),
            "annualized": float(turnover.mean() * metrics.TRADING_DAYS),
            "total": float(turnover.sum()),
        },
        "caveats": [
            "Parameter selection repeats across folds; aggregate OOS performance is not a clean single test.",
            "Costs are charged on the stitched path, including parameter-change boundaries.",
            "The embargo defaults to five trading days; it is not a full purged k-fold design for overlapping labels.",
            "No survivorship-bias-free universe, delisting returns, taxes, dividends, or market impact.",
            f"{len(candidates)} configurations were searched; see the deflated Sharpe diagnostic for selection adjustment.",
        ],
        "data_notice": data_module.notice_for(str(ticker).upper()),
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }


def sensitivity(
    ticker: str,
    *,
    strategy: str,
    start=None,
    end=None,
    cost_bps: float = 10.0,
    risk_free: float = 0.02,
    fast_grid: list[int] | None = None,
    slow_grid: list[int] | None = None,
    lookback_grid: list[int] | None = None,
    ma_grid: list[int] | None = None,
) -> dict:
    close = data_module.load_close(ticker, start, end, min_obs=MIN_TRAIN)
    fast_grid = fast_grid or [5, 10, 20, 50]
    slow_grid = slow_grid or [50, 100, 150, 200]
    candidates = _grid(strategy, fast_grid, slow_grid, lookback_grid or [21, 63, 126, 252], ma_grid or [10, 20, 50, 100])
    rows = []
    for candidate in candidates:
        cfg = engine.BacktestConfig(strategy=strategy, cost_bps=cost_bps, risk_free=risk_free, **candidate)
        try:
            ret = _net_returns(close, cfg).dropna()
        except DataError:
            continue
        rows.append(
            {
                **candidate,
                "total_return": float((1 + ret).prod() - 1),
                "annualized_return": metrics.annualized_return(ret),
                "annualized_volatility": metrics.annualized_volatility(ret),
                "sharpe_ratio": _sharpe(ret, risk_free),
                "max_drawdown": metrics.max_drawdown(metrics.equity_curve(ret)),
                "observations": int(len(ret)),
            }
        )
    if not rows:
        raise DataError("No valid parameter combinations for this sample.")
    heatmap = None
    if strategy == "ma_crossover":
        fast_values = sorted({r["fast_window"] for r in rows})
        slow_values = sorted({r["slow_window"] for r in rows})
        lookup = {(r["fast_window"], r["slow_window"]): r["sharpe_ratio"] for r in rows}
        heatmap = {
            "x": fast_values,
            "y": slow_values,
            "z": [[lookup.get((f, s)) for f in fast_values] for s in slow_values],
            "metric": "sharpe_ratio",
        }
    best = max(rows, key=lambda row: row["sharpe_ratio"])
    return {
        "ticker": str(ticker).upper(),
        "strategy": strategy,
        "rows": rows,
        "heatmap": heatmap,
        "best": best,
        "trials": len(rows),
        "method": "Full-sample grid evaluation. This is an in-sample surface, not evidence of robustness.",
        "caveats": [
            "Every cell reuses the same sample; the best cell is selected with hindsight.",
            "Flat regions are preferable to isolated peaks, but neither guarantees future performance.",
        ],
        "data_notice": data_module.notice_for(str(ticker).upper()),
    }


def _max_drawdown_from_paths(paths: np.ndarray) -> np.ndarray:
    peaks = np.maximum.accumulate(paths, axis=1)
    drawdowns = paths / peaks - 1.0
    return -drawdowns.min(axis=1)


def block_bootstrap(
    returns: pd.Series,
    *,
    simulations: int = 1000,
    block_size: int = 20,
    seed: int = 42,
    confidence: float = 0.95,
    risk_free: float = 0.02,
) -> dict:
    """Circular block bootstrap of a return path.

    Blocks preserve short-range autocorrelation and volatility clustering within
    each block. The method still assumes the sample is representative and does
    not reproduce regime shifts or structural breaks.
    """
    r = returns.dropna().to_numpy(dtype=float)
    n = len(r)
    if n < 60:
        raise DataError("Block bootstrap needs at least 60 returns.")
    if not 10 <= simulations <= 5000:
        raise DataError("simulations must be between 10 and 5000.")
    if not 2 <= block_size <= max(2, n // 3):
        raise DataError(f"block_size must be between 2 and {max(2, n // 3)}.")
    if not 0.5 < confidence < 1.0:
        raise DataError("confidence must be between 0.5 and 1.0.")
    rng = np.random.default_rng(int(seed))
    blocks_needed = math.ceil(n / block_size)
    starts = rng.integers(0, n, size=(simulations, blocks_needed))
    sampled = np.empty((simulations, blocks_needed * block_size))
    offsets = np.arange(block_size)
    for i in range(blocks_needed):
        idx = (starts[:, i, None] + offsets[None, :]) % n
        sampled[:, i * block_size : (i + 1) * block_size] = r[idx]
    sampled = sampled[:, :n]
    stats_rows = []
    for path in sampled:
        eq = np.cumprod(1 + path)
        std = path.std(ddof=1)
        sh = (path.mean() - risk_free / 252) / std * math.sqrt(252) if std > 0 else 0.0
        years = n / 252
        cagr = eq[-1] ** (1 / years) - 1 if eq[-1] > 0 else -1.0
        stats_rows.append((sh, float(eq[-1] - 1), float(cagr), float(_max_drawdown_from_paths(eq[None, :])[0])))
    arr = np.array(stats_rows)
    alpha = 1 - confidence
    observed = {
        "sharpe_ratio": _sharpe(pd.Series(r), risk_free),
        "total_return": float(np.prod(1 + r) - 1),
        "annualized_return": metrics.annualized_return(pd.Series(r)),
        "max_drawdown": metrics.max_drawdown(metrics.equity_curve(pd.Series(r))),
    }
    names = ["sharpe_ratio", "total_return", "annualized_return", "max_drawdown"]
    intervals = {}
    for j, name in enumerate(names):
        intervals[name] = {
            "low": float(np.quantile(arr[:, j], alpha / 2)),
            "high": float(np.quantile(arr[:, j], 1 - alpha / 2)),
            "median": float(np.median(arr[:, j])),
            "observed": observed[name],
        }
    return {
        "method": f"Circular block bootstrap, block_size={block_size}, {simulations} resamples, seed={seed}.",
        "confidence": confidence,
        "block_size": block_size,
        "simulations": simulations,
        "seed": seed,
        "intervals": intervals,
        "probability_sharpe_below_zero": float((arr[:, 0] <= 0).mean()),
        "probability_negative_total_return": float((arr[:, 1] <= 0).mean()),
        "caveats": [
            "The bootstrap distribution reflects sampling variation in this sample, not all uncertainty.",
            "Blocks preserve local dependence but not regime changes or structural breaks.",
            "Overlapping or serially dependent strategies may need longer blocks.",
        ],
    }


def deflated_sharpe(
    returns: pd.Series,
    *,
    trial_sharpes: list[float] | None = None,
    risk_free: float = 0.02,
) -> dict:
    """Bailey & López de Prado deflated Sharpe ratio.

    Inputs are daily returns. Trial Sharpes are annualized (as reported by the
    sensitivity surface) and converted to daily frequency before estimating the
    expected maximum under the null. This is an approximation; it assumes
    independent trials with a common variance of Sharpe estimates and normal
    returns for the probabilistic Sharpe ratio.
    """
    r = returns.dropna().to_numpy(dtype=float)
    n = len(r)
    if n < 60:
        raise DataError("Deflated Sharpe needs at least 60 returns.")
    std = r.std(ddof=1)
    if std == 0:
        raise DataError("Returns have zero variance; Sharpe is undefined.")
    sr = float((r.mean() - risk_free / 252) / std)
    skew = float(stats.skew(r, bias=False))
    kurt = float(stats.kurtosis(r, fisher=False, bias=False))
    trials = int(len(trial_sharpes)) if trial_sharpes else 1
    if trial_sharpes and len(trial_sharpes) > 1:
        daily_trials = np.asarray(trial_sharpes) / math.sqrt(252)
        variance = float(np.var(daily_trials, ddof=1))
        gamma = 0.5772156649015329
        z1 = stats.norm.ppf(1 - 1 / trials)
        z2 = stats.norm.ppf(1 - 1 / (trials * math.e))
        sr0 = math.sqrt(max(variance, 0.0)) * ((1 - gamma) * z1 + gamma * z2)
    else:
        sr0 = 0.0
    denom = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    if denom <= 0:
        raise DataError("Deflated Sharpe is undefined: return distribution produced a non-positive variance term.")
    z = (sr - sr0) * math.sqrt(n - 1) / math.sqrt(denom)
    psr = float(stats.norm.cdf(sr * math.sqrt(n - 1) / math.sqrt(denom)))
    dsr = float(stats.norm.cdf(z))
    return {
        "daily_sharpe": sr,
        "annualized_sharpe": float(sr * math.sqrt(252)),
        "trials": trials,
        "expected_max_daily_sharpe_under_null": float(sr0),
        "probabilistic_sharpe_ratio": psr,
        "deflated_sharpe_ratio": dsr,
        "observations": n,
        "skewness": skew,
        "kurtosis": kurt,
        "method": "Bailey & López de Prado (2014) probabilistic and deflated Sharpe ratios.",
        "caveats": [
            "Trials are assumed independent with a common Sharpe variance; real strategy searches violate this.",
            "Non-normal, autocorrelated, or regime-dependent returns make the probability approximate.",
            "A high deflated Sharpe does not establish economic significance or future performance.",
        ],
    }


def diagnostics(
    ticker: str,
    *,
    strategy: str,
    start=None,
    end=None,
    cost_bps: float = 10.0,
    risk_free: float = 0.02,
    simulations: int = 1000,
    block_size: int = 20,
    seed: int = 42,
    confidence: float = 0.95,
    fast_grid: list[int] | None = None,
    slow_grid: list[int] | None = None,
    lookback_grid: list[int] | None = None,
    ma_grid: list[int] | None = None,
) -> dict:
    close = data_module.load_close(ticker, start, end, min_obs=MIN_TRAIN)
    surf = sensitivity(
        ticker,
        strategy=strategy,
        start=start,
        end=end,
        cost_bps=cost_bps,
        risk_free=risk_free,
        fast_grid=fast_grid,
        slow_grid=slow_grid,
        lookback_grid=lookback_grid,
        ma_grid=ma_grid,
    )
    best_params = {k: surf["best"][k] for k in ("fast_window", "slow_window", "lookback", "ma_window") if k in surf["best"]}
    cfg = engine.BacktestConfig(strategy=strategy, cost_bps=cost_bps, risk_free=risk_free, **best_params)
    ret = _net_returns(close, cfg).dropna()
    boot = block_bootstrap(ret, simulations=simulations, block_size=block_size, seed=seed, confidence=confidence, risk_free=risk_free)
    dsr = deflated_sharpe(ret, trial_sharpes=[row["sharpe_ratio"] for row in surf["rows"]], risk_free=risk_free)
    return {
        "ticker": str(ticker).upper(),
        "strategy": strategy,
        "selected_params": best_params,
        "selection_basis": "Highest full-sample Sharpe across the sensitivity grid (in-sample).",
        "sensitivity": surf,
        "bootstrap": boot,
        "deflated_sharpe": dsr,
        "data_notice": data_module.notice_for(str(ticker).upper()),
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }
