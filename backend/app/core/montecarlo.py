"""Reproducible geometric Brownian motion simulation.

GBM dynamics under the risk-neutral-free physical measure:

    S_t = S_0 * exp((mu - sigma^2 / 2) t + sigma * sqrt(t) Z),  Z ~ N(0, 1)

``mu`` and ``sigma`` are annualized continuously-compounded parameters. If the
caller does not supply them, they are estimated from daily log returns of the
selected series (mean * 252, std * sqrt(252)). Estimation error is real: the
UI discloses that the simulation is not a forecast.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from . import data as data_module
from .errors import DataError

TRADING_DAYS = 252
MAX_SIMULATIONS = 20_000
MAX_HORIZON_DAYS = 2_520


def simulate(
    ticker: str,
    horizon_days: int = 252,
    simulations: int = 2_000,
    seed: int = 42,
    mu: float | None = None,
    sigma: float | None = None,
    initial_value: float | None = None,
    start=None,
    end=None,
    percentiles: tuple[float, ...] = (5, 25, 50, 75, 95),
) -> dict:
    if not 1 <= horizon_days <= MAX_HORIZON_DAYS:
        raise DataError(f"horizon_days must be between 1 and {MAX_HORIZON_DAYS}.")
    if not 10 <= simulations <= MAX_SIMULATIONS:
        raise DataError(f"simulations must be between 10 and {MAX_SIMULATIONS}.")
    if not 0 <= seed < 2**32:
        raise DataError("seed must be in [0, 2^32).")
    percentiles = tuple(percentiles)
    close = data_module.load_close(ticker, start, end, min_obs=data_module.MIN_OBSERVATIONS)
    log_returns = np.log(close).diff().dropna()
    mu_hat = float(log_returns.mean() * TRADING_DAYS)
    sigma_hat = float(log_returns.std(ddof=1) * math.sqrt(TRADING_DAYS))
    mu_supplied = mu is not None
    sigma_supplied = sigma is not None
    if mu is None:
        mu = mu_hat
    if sigma is None:
        sigma = sigma_hat
    if not np.isfinite(mu) or abs(mu) > 1.0:
        raise DataError("mu must be a finite annualized rate within [-100%, 100%].")
    if not np.isfinite(sigma) or not 0 < sigma <= 3.0:
        raise DataError("sigma must be a finite annualized volatility in (0, 300%].")
    if not 0 < len(percentiles) <= 10 or any(not 0 < p < 100 for p in percentiles):
        raise DataError("percentiles must be between 0 and 100.")
    if initial_value is None:
        initial_value = float(close.iloc[-1])
    if initial_value <= 0:
        raise DataError("initial_value must be positive.")
    if percentiles != tuple(sorted(percentiles)):
        raise DataError("percentiles must be sorted ascending.")

    rng = np.random.default_rng(int(seed))
    dt = 1.0 / TRADING_DAYS
    drift = (mu - 0.5 * sigma**2) * dt
    diffusion = sigma * math.sqrt(dt)
    shocks = rng.standard_normal((simulations, horizon_days))
    log_paths = np.cumsum(drift + diffusion * shocks, axis=1)
    paths = initial_value * np.exp(log_paths)
    paths = np.concatenate([np.full((simulations, 1), initial_value), paths], axis=1)
    terminal = paths[:, -1]
    band = np.percentile(paths, percentiles, axis=0)
    future_bdays = pd.bdate_range(start=close.index[-1] + pd.offsets.BDay(1), periods=horizon_days)
    quantile_terminal = {str(p): float(np.percentile(terminal, p)) for p in percentiles}
    var_95 = max(0.0, initial_value - float(np.percentile(terminal, 5)))
    cvar_95 = max(0.0, initial_value - float(terminal[terminal <= np.percentile(terminal, 5)].mean()))

    # A thin deterministic sample of paths keeps chart payloads small.
    display_count = min(simulations, 60)
    display_idx = np.linspace(0, simulations - 1, display_count).astype(int)

    return {
        "ticker": str(ticker).upper(),
        "seed": int(seed),
        "horizon_days": int(horizon_days),
        "simulations": int(simulations),
        "initial_value": float(initial_value),
        "parameters": {
            "mu": float(mu),
            "sigma": float(sigma),
            "mu_source": "user" if mu_supplied else "estimated",
            "sigma_source": "user" if sigma_supplied else "estimated",
            "estimated_mu": mu_hat,
            "estimated_sigma": sigma_hat,
            "trading_days_per_year": TRADING_DAYS,
        },
        "percentile_bands": {
            str(p): [float(v) for v in band[i]] for i, p in enumerate(percentiles)
        },
        "dates": [str(close.index[-1].date()), *[str(ts.date()) for ts in future_bdays]],
        "sample_paths": [
            [float(v) for v in paths[i]] for i in display_idx
        ],
        "terminal": {
            "mean": float(terminal.mean()),
            "median": float(np.median(terminal)),
            "std": float(terminal.std(ddof=1)),
            "min": float(terminal.min()),
            "max": float(terminal.max()),
            "percentiles": quantile_terminal,
        },
        "probabilities": {
            "prob_loss": float((terminal < initial_value).mean()),
            "prob_gain_10pct": float((terminal > initial_value * 1.10).mean()),
            "prob_loss_10pct": float((terminal < initial_value * 0.90).mean()),
        },
        "risk": {
            "var_95_terminal_loss": var_95,
            "cvar_95_terminal_loss": cvar_95,
        },
        "as_of": str(close.index[-1].date()),
        "histogram": _histogram(terminal),
        "assumptions": [
            "Geometric Brownian motion with constant drift and volatility; log returns are independent and normal.",
            "No jumps, stochastic volatility, fat tails, dividends, taxes, or transaction costs.",
            "Parameters are held constant for the whole horizon; real parameters are unknown and time-varying.",
            "Simulated results are reproducible for a given seed and are not forecasts or advice.",
        ],
        "data_notice": data_module.notice_for(str(ticker).upper()),
    }


def _path_statistics(
    paths: np.ndarray,
    *,
    initial_value: float,
    percentiles: tuple[float, ...],
    price_dates: list[str],
) -> dict:
    terminal = paths[:, -1]
    band = np.percentile(paths, percentiles, axis=0)
    peaks = np.maximum.accumulate(paths, axis=1)
    drawdowns = paths / peaks - 1.0
    max_dd = -drawdowns.min(axis=1)
    var_95 = max(0.0, initial_value - float(np.percentile(terminal, 5)))
    tail = terminal[terminal <= np.percentile(terminal, 5)]
    cvar_95 = max(0.0, initial_value - float(tail.mean())) if len(tail) else 0.0
    display_count = min(len(paths), 60)
    display_idx = np.linspace(0, len(paths) - 1, display_count).astype(int)
    dd_quantiles = {str(p): float(np.percentile(max_dd, p)) for p in percentiles}
    return {
        "dates": price_dates,
        "percentile_bands": {str(p): [float(v) for v in band[i]] for i, p in enumerate(percentiles)},
        "sample_paths": [[float(v) for v in paths[i]] for i in display_idx],
        "terminal": {
            "mean": float(terminal.mean()),
            "median": float(np.median(terminal)),
            "std": float(terminal.std(ddof=1)),
            "min": float(terminal.min()),
            "max": float(terminal.max()),
            "percentiles": {str(p): float(np.percentile(terminal, p)) for p in percentiles},
        },
        "probabilities": {
            "prob_loss": float((terminal < initial_value).mean()),
            "prob_gain_10pct": float((terminal > initial_value * 1.10).mean()),
            "prob_loss_10pct": float((terminal < initial_value * 0.90).mean()),
            "prob_drawdown_over_10pct": float((max_dd > 0.10).mean()),
            "prob_drawdown_over_20pct": float((max_dd > 0.20).mean()),
            "prob_drawdown_over_30pct": float((max_dd > 0.30).mean()),
        },
        "risk": {
            "var_95_terminal_loss": var_95,
            "cvar_95_terminal_loss": cvar_95,
        },
        "drawdown_distribution": {
            "mean": float(max_dd.mean()),
            "median": float(np.median(max_dd)),
            "percentiles": dd_quantiles,
            "worst": float(max_dd.max()),
            "note": "Maximum drawdown per path, measured from running peaks.",
        },
        "histogram": _histogram(terminal),
        "drawdown_histogram": _histogram(max_dd),
    }


def _convergence(terminal: np.ndarray, checkpoints: int = 12) -> dict:
    n = len(terminal)
    points = sorted(set(max(10, int(n * i / checkpoints)) for i in range(1, checkpoints + 1)))
    running = []
    for count in points:
        subset = terminal[:count]
        running.append(
            {
                "simulations": int(count),
                "mean": float(subset.mean()),
                "median": float(np.median(subset)),
                "std_error_mean": float(subset.std(ddof=1) / np.sqrt(count)) if count > 1 else None,
            }
        )
    changes = []
    for prev, current in zip(running, running[1:]):
        if prev["median"] == 0:
            continue
        changes.append(abs(current["median"] / prev["median"] - 1.0))
    recent = changes[-3:]
    converged = bool(recent and max(recent) < 0.005)
    return {
        "running": running,
        "last_relative_median_changes": changes[-5:],
        "converged_heuristic": converged,
        "relative_standard_error_of_mean": float(terminal.std(ddof=1) / np.sqrt(n) / max(abs(terminal.mean()), 1e-12)),
        "note": "Convergence is a stability heuristic, not proof that the simulation represents the future.",
    }


def _validate_advanced(tickers: list[str], method: str, horizon: int, simulations: int) -> None:
    if method not in {"gbm", "historical", "block_bootstrap", "correlated_gbm"}:
        raise DataError("Unknown simulation method.")
    if method == "correlated_gbm" and len(tickers) < 2:
        raise DataError("Correlated GBM requires at least two tickers.")
    if method != "correlated_gbm" and len(tickers) != 1:
        raise DataError("This method accepts exactly one ticker; use correlated_gbm for multiple assets.")
    if simulations * (horizon + 1) > 4_000_000:
        raise DataError(
            "simulations x horizon is too large; reduce to at most 4,000,000 path observations for local memory safety."
        )


def simulate_advanced(
    tickers: list[str],
    *,
    method: str = "historical",
    start=None,
    end=None,
    horizon_days: int = 252,
    simulations: int = 2000,
    seed: int = 42,
    initial_value: float = 100.0,
    block_size: int = 20,
    percentiles: tuple[float, ...] = (5, 25, 50, 75, 95),
) -> dict:
    _validate_advanced(tickers, method, horizon_days, simulations)
    if initial_value <= 0:
        raise DataError("initial_value must be positive.")
    percentiles = tuple(percentiles)
    if not 0 < len(percentiles) <= 10 or any(not 0 < p < 100 for p in percentiles):
        raise DataError("percentiles must contain between 1 and 10 values in (0, 100).")
    if percentiles != tuple(sorted(percentiles)):
        raise DataError("percentiles must be sorted ascending.")
    rng = np.random.default_rng(int(seed))
    dt = 1.0 / TRADING_DAYS
    asset_details: list[dict] = []
    if method == "correlated_gbm":
        closes = data_module.align_closes(tickers, start, end)
        log_returns = np.log(closes).diff().dropna()
        if len(log_returns) < 60:
            raise DataError("At least 60 aligned return observations are required.")
        names = [str(c).upper() for c in closes.columns]
        mu = log_returns.mean().to_numpy() * TRADING_DAYS
        cov = log_returns.cov().to_numpy() * TRADING_DAYS
        cov = (cov + cov.T) / 2
        eig = np.linalg.eigvalsh(cov)
        if eig.min() <= 0:
            cov += np.eye(len(cov)) * (abs(eig.min()) + 1e-12)
        try:
            chol = np.linalg.cholesky(cov)
        except np.linalg.LinAlgError as exc:
            raise DataError("Covariance matrix is not positive definite after regularization.") from exc
        z = rng.standard_normal((simulations, horizon_days, len(names)))
        shocks = z @ chol.T
        increments = (mu - 0.5 * np.diag(cov)) * dt + np.sqrt(dt) * shocks
        asset_paths = np.exp(np.cumsum(increments, axis=1))
        portfolio_rel = asset_paths.mean(axis=2)
        paths = initial_value * np.concatenate([np.ones((simulations, 1)), portfolio_rel], axis=1)
        correlation = log_returns.corr().to_numpy().tolist()
        asset_details = [
            {
                "ticker": name,
                "annualized_log_return": float(mu[i]),
                "annualized_volatility": float(math.sqrt(cov[i, i])),
                "terminal_median_multiple": float(np.median(asset_paths[:, -1, i])),
            }
            for i, name in enumerate(names)
        ]
        last_date = closes.index[-1]
        portfolio_label = "Equal-weight buy-and-hold of " + " / ".join(names)
        notice = data_module.notice_for_many(names)
    else:
        ticker = tickers[0]
        close = data_module.load_close(ticker, start, end, min_obs=60)
        returns = close.pct_change().dropna()
        log_returns = np.log(close).diff().dropna()
        mu_hat = float(log_returns.mean() * TRADING_DAYS)
        sigma_hat = float(log_returns.std(ddof=1) * math.sqrt(TRADING_DAYS))
        if method == "gbm":
            drift = (mu_hat - 0.5 * sigma_hat**2) * dt
            shocks = rng.standard_normal((simulations, horizon_days))
            log_paths = np.cumsum(drift + sigma_hat * math.sqrt(dt) * shocks, axis=1)
            rel = np.exp(log_paths)
        elif method == "historical":
            sample = returns.to_numpy()
            idx = rng.integers(0, len(sample), size=(simulations, horizon_days))
            rel = np.cumprod(1.0 + sample[idx], axis=1)
        else:
            if not 2 <= block_size <= max(2, min(120, len(returns) // 3)):
                raise DataError(f"block_size must be between 2 and {max(2, min(120, len(returns) // 3))}.")
            sample = returns.to_numpy()
            blocks = math.ceil(horizon_days / block_size)
            starts = rng.integers(0, len(sample), size=(simulations, blocks))
            offsets = np.arange(block_size)
            indices = (starts[:, :, None] + offsets[None, None, :]) % len(sample)
            sampled = sample[indices.reshape(simulations, -1)][:, :horizon_days]
            rel = np.cumprod(1.0 + sampled, axis=1)
        paths = initial_value * np.concatenate([np.ones((simulations, 1)), rel], axis=1)
        names = [str(ticker).upper()]
        last_date = close.index[-1]
        portfolio_label = names[0]
        notice = data_module.notice_for(names[0])
        asset_details = [
            {
                "ticker": names[0],
                "annualized_log_return": mu_hat,
                "annualized_volatility": sigma_hat,
                "terminal_median_multiple": float(np.median(paths[:, -1] / initial_value)),
            }
        ]
        correlation = [[1.0]]
    future = pd.bdate_range(start=last_date + pd.offsets.BDay(1), periods=horizon_days)
    price_dates = [str(last_date.date())] + [str(ts.date()) for ts in future]
    stats = _path_statistics(
        paths, initial_value=initial_value, percentiles=percentiles, price_dates=price_dates
    )
    return {
        "tickers": names,
        "portfolio_label": portfolio_label,
        "method": method,
        "method_label": {
            "gbm": "Geometric Brownian motion with estimated drift and volatility",
            "historical": "IID historical return bootstrap",
            "block_bootstrap": f"Circular block bootstrap (block size {block_size})",
            "correlated_gbm": "Correlated multi-asset GBM with equal-weight portfolio",
        }[method],
        "seed": int(seed),
        "horizon_days": int(horizon_days),
        "simulations": int(simulations),
        "initial_value": float(initial_value),
        "block_size": int(block_size) if method == "block_bootstrap" else None,
        "as_of": str(last_date.date()),
        "assets": asset_details,
        "correlation": {"tickers": names, "matrix": correlation} if method == "correlated_gbm" else None,
        **stats,
        "convergence": _convergence(paths[:, -1]),
        "assumptions": [
            "Simulation parameters are estimated from the selected historical window and held constant.",
            "Bootstrap methods resample observed returns; they cannot generate unobserved regimes.",
            "Correlated GBM assumes constant correlations and jointly normal innovations.",
            "No taxes, dividends, transaction costs, or trading strategy is modeled unless stated.",
            "Percentile bands and probabilities are simulation artifacts, not forecasts or guarantees.",
        ],
        "data_notice": notice,
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }


def _histogram(values: np.ndarray, bins: int = 40) -> dict:
    counts, edges = np.histogram(values, bins=bins)
    centers = (edges[:-1] + edges[1:]) / 2
    return {
        "bin_centers": [float(c) for c in centers],
        "counts": [int(c) for c in counts],
    }
