"""Long-only mean-variance portfolio optimization for educational simulations.

Estimates arithmetic annualized expected returns and sample covariance from
aligned daily simple returns. Constraints: fully invested (sum w = 1) and
no shorting (0 <= w_i <= 1). No transaction costs, taxes, or position limits.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import fcluster, leaves_list, linkage
from scipy.optimize import minimize
from scipy.spatial.distance import squareform
from sklearn.covariance import ledoit_wolf

from . import data as data_module
from . import metrics
from .errors import DataError, OptimizationError

TRADING_DAYS = metrics.TRADING_DAYS


def _ensure_psd(cov: np.ndarray) -> np.ndarray:
    cov = (cov + cov.T) / 2.0
    eig = np.linalg.eigvalsh(cov)
    if eig.min() <= 0:
        cov = cov + np.eye(len(cov)) * (abs(eig.min()) + 1e-12)
    return cov


def _stats(weights: np.ndarray, mu: np.ndarray, cov: np.ndarray, risk_free: float) -> dict:
    ret = float(weights @ mu)
    var = float(weights @ cov @ weights)
    vol = float(np.sqrt(max(var, 0.0)))
    sharpe = (ret - risk_free) / vol if vol > 0 else 0.0
    return {
        "expected_annual_return": ret,
        "annual_volatility": vol,
        "sharpe_ratio": float(sharpe),
    }


def _risk_contributions(weights: np.ndarray, cov: np.ndarray) -> tuple[list[float], list[float]]:
    port_var = float(weights @ cov @ weights)
    if port_var <= 0:
        return [0.0] * len(weights), [0.0] * len(weights)
    marginal = cov @ weights
    component_var = weights * marginal
    pct = component_var / port_var
    port_vol = float(np.sqrt(port_var))
    vol_contrib = component_var / port_vol if port_vol > 0 else np.zeros_like(weights)
    return [float(x) for x in pct], [float(x) for x in vol_contrib]


def _solve(objective, n: int, extra_constraints=None, max_weight: float = 1.0) -> np.ndarray:
    if n * max_weight < 1.0 - 1e-12:
        raise DataError("max_weight is too low to be fully invested across the selected assets.")
    constraints = [{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}]
    if extra_constraints:
        constraints.extend(extra_constraints)
    result = minimize(
        objective,
        x0=np.full(n, min(1.0 / n, max_weight - 1e-9)),
        method="SLSQP",
        bounds=[(0.0, max_weight)] * n,
        constraints=constraints,
        options={"maxiter": 1000, "ftol": 1e-12},
    )
    if not result.success:
        raise OptimizationError(f"Portfolio optimization did not converge: {result.message}")
    weights = np.clip(result.x, 0.0, max_weight)
    total = weights.sum()
    if total <= 0:
        raise OptimizationError("Optimizer returned a degenerate portfolio.")
    return weights / total


def _risk_parity(cov: np.ndarray, max_weight: float) -> np.ndarray:
    n = len(cov)
    target = np.full(n, 1.0 / n)

    def objective(w: np.ndarray) -> float:
        var = float(w @ cov @ w)
        if var <= 0:
            return 1e6
        rc = w * (cov @ w) / var
        return float(np.sum((rc - target) ** 2))

    return _solve(objective, n, max_weight=max_weight)


def _max_diversification(cov: np.ndarray, max_weight: float) -> np.ndarray:
    sigma = np.sqrt(np.diag(cov))

    def objective(w: np.ndarray) -> float:
        vol = float(np.sqrt(max(w @ cov @ w, 1e-18)))
        return -float(w @ sigma) / vol

    return _solve(objective, len(cov), max_weight=max_weight)


def _covariance(returns: pd.DataFrame, method: str) -> tuple[np.ndarray, dict]:
    if method == "ledoit_wolf":
        cov_daily, shrinkage = ledoit_wolf(returns.to_numpy(), assume_centered=False)
        cov = cov_daily * TRADING_DAYS
        detail = {
            "method": "Ledoit-Wolf analytical shrinkage toward a scaled identity",
            "shrinkage_intensity": float(shrinkage),
        }
    elif method == "sample":
        cov = returns.cov().to_numpy() * TRADING_DAYS
        detail = {"method": "Sample covariance", "shrinkage_intensity": 0.0}
    else:
        raise DataError("covariance must be 'sample' or 'ledoit_wolf'.")
    return _ensure_psd(cov), detail


def _clusters(returns: pd.DataFrame) -> dict:
    corr = returns.corr()
    distance = np.sqrt(np.clip(0.5 * (1.0 - corr.to_numpy()), 0.0, 1.0))
    condensed = squareform(distance, checks=False)
    tree = linkage(condensed, method="average")
    order = [str(returns.columns[i]).upper() for i in leaves_list(tree)]
    labels = fcluster(tree, t=0.7, criterion="distance")
    return {
        "order": order,
        "clusters": [
            {"asset": str(name).upper(), "cluster": int(label)}
            for name, label in zip(returns.columns, labels)
        ],
        "merge_rows": [
            {
                "left": int(row[0]),
                "right": int(row[1]),
                "distance": float(row[2]),
                "cluster_size": int(row[3]),
            }
            for row in tree
        ],
        "method": "Average-linkage hierarchical clustering on sqrt(0.5*(1-correlation)) distance; cluster cut at 0.7.",
        "caveat": "Cluster labels are descriptive and sample-dependent, not stable asset classifications.",
    }


def _oos_evaluation(returns: pd.DataFrame, weights: dict[str, np.ndarray], risk_free: float) -> dict:
    split = int(len(returns) * 0.7)
    train = returns.iloc[:split]
    test = returns.iloc[split:]
    if len(test) < 40:
        return {"available": False, "reason": "Fewer than 40 out-of-sample observations."}
    rows = []
    for name, w in weights.items():
        test_returns = pd.Series(test.to_numpy() @ w, index=test.index)
        stats = _stats(w, train.mean().to_numpy() * TRADING_DAYS, train.cov().to_numpy() * TRADING_DAYS, risk_free)
        summary = metrics.summarize_returns(test_returns, None, risk_free)
        rows.append(
            {
                "portfolio": name,
                "train_expected_return": stats["expected_annual_return"],
                "test_total_return": summary["total_return"],
                "test_annualized_return": summary["annualized_return"],
                "test_annualized_volatility": summary["annualized_volatility"],
                "test_sharpe_ratio": summary["sharpe_ratio"],
                "test_max_drawdown": summary["max_drawdown"],
            }
        )
    return {
        "available": True,
        "split_date": str(train.index[-1].date()),
        "test_start": str(test.index[0].date()),
        "train_observations": int(len(train)),
        "test_observations": int(len(test)),
        "method": "Weights estimated on the first 70% of returns and held without rebalancing through the final 30%.",
        "rows": rows,
        "caveat": "A single chronological split is one realization; it does not establish robustness.",
    }


def _return_sensitivity(returns: pd.DataFrame, cov: np.ndarray, risk_free: float, max_weight: float) -> dict:
    mu = returns.mean().to_numpy() * TRADING_DAYS
    rows = []
    for scale in (0.5, 0.75, 1.0, 1.25, 1.5):
        scaled = mu * scale
        weights = _solve(
            lambda w, m=scaled: float(-((w @ m - risk_free) / max(np.sqrt(w @ cov @ w), 1e-12))),
            len(mu),
            max_weight=max_weight,
        )
        rows.append(
            {
                "return_scale": scale,
                "expected_return": float(weights @ scaled),
                "annual_volatility": float(np.sqrt(weights @ cov @ weights)),
                "sharpe_ratio": float((weights @ scaled - risk_free) / max(np.sqrt(weights @ cov @ weights), 1e-12)),
                "weights": [float(w) for w in weights],
            }
        )
    return {
        "rows": rows,
        "note": "Covariance is held fixed while expected returns are scaled; allocations show sensitivity to return forecasts.",
        "caveat": "Scaling all means does not represent a coherent forecast scenario because relative expected returns remain unchanged.",
    }


def optimize(
    tickers: list[str],
    start=None,
    end=None,
    risk_free: float = 0.02,
    frontier_points: int = 30,
    max_weight: float = 1.0,
    covariance: str = "sample",
) -> dict:
    if len(tickers) < 2:
        raise DataError("Select at least two assets for portfolio optimization.")
    if len(tickers) > 10:
        raise DataError("At most 10 assets are supported.")
    if not 5 <= frontier_points <= 100:
        raise DataError("frontier_points must be between 5 and 100.")
    if not -0.1 <= risk_free <= 0.5:
        raise DataError("risk_free must be between -10% and 50%.")
    if not 0.1 <= max_weight <= 1.0:
        raise DataError("max_weight must be between 0.1 and 1.0.")
    if len(set(tickers)) * max_weight < 1.0 - 1e-12:
        raise DataError("max_weight is too low to be fully invested across the selected assets.")

    closes = data_module.align_closes(tickers, start, end)
    returns = closes.pct_change().dropna()
    if len(returns) < 60:
        raise DataError("At least 60 common return observations are required.")
    names = [str(c).upper() for c in closes.columns]
    mu = returns.mean().to_numpy() * TRADING_DAYS
    cov, cov_detail = _covariance(returns, covariance)
    n = len(names)

    min_var = _solve(lambda w: float(w @ cov @ w), n, max_weight=max_weight)
    max_sharpe = _solve(
        lambda w: float(-((w @ mu - risk_free) / max(np.sqrt(w @ cov @ w), 1e-12))),
        n,
        max_weight=max_weight,
    )
    risk_parity = _risk_parity(cov, max_weight)
    max_div = _max_diversification(cov, max_weight)
    equal = np.full(n, 1.0 / n)

    weights_payload = {
        "min_variance": [float(w) for w in min_var],
        "max_sharpe": [float(w) for w in max_sharpe],
        "risk_parity": [float(w) for w in risk_parity],
        "max_diversification": [float(w) for w in max_div],
        "equal_weight": [float(w) for w in equal],
    }
    stats_payload = {
        "min_variance": _stats(min_var, mu, cov, risk_free),
        "max_sharpe": _stats(max_sharpe, mu, cov, risk_free),
        "risk_parity": _stats(risk_parity, mu, cov, risk_free),
        "max_diversification": _stats(max_div, mu, cov, risk_free),
        "equal_weight": _stats(equal, mu, cov, risk_free),
    }

    low = float(min_var @ mu)
    high = float(mu.max())
    targets = np.linspace(low, high, frontier_points) if high > low else np.array([low])
    frontier = []
    for target in targets:
        try:
            w = _solve(
                lambda w: float(w @ cov @ w),
                n,
                extra_constraints=[{"type": "eq", "fun": lambda w, t=float(target): float(w @ mu - t)}],
                max_weight=max_weight,
            )
        except OptimizationError:
            continue
        st = _stats(w, mu, cov, risk_free)
        frontier.append(
            {
                "target_return": float(target),
                "volatility": st["annual_volatility"],
                "sharpe_ratio": st["sharpe_ratio"],
                "weights": [float(x) for x in w],
            }
        )

    corr = returns.corr()
    component_pct, vol_contrib = _risk_contributions(max_sharpe, cov)
    minvar_pct, _ = _risk_contributions(min_var, cov)
    risk_parity_pct, _ = _risk_contributions(risk_parity, cov)
    div_ratio = (
        float((max_sharpe * np.sqrt(np.diag(cov))).sum() / max(np.sqrt(max_sharpe @ cov @ max_sharpe), 1e-12))
        if np.any(max_sharpe)
        else 0.0
    )
    oos = _oos_evaluation(returns, weights_payload, risk_free)
    sensitivity = _return_sensitivity(returns, cov, risk_free, max_weight)

    return {
        "assets": names,
        "window": {
            "start": str(closes.index[0].date()),
            "end": str(closes.index[-1].date()),
            "observations": int(len(closes)),
            "return_observations": int(len(returns)),
        },
        "risk_free": risk_free,
        "annualization": TRADING_DAYS,
        "inputs": {
            "expected_annual_returns": [float(x) for x in mu],
            "annual_volatilities": [float(x) for x in np.sqrt(np.diag(cov))],
            "correlation": {
                "tickers": names,
                "matrix": [[float(v) for v in row] for row in corr.to_numpy()],
            },
        },
        "weights": weights_payload,
        "portfolio_stats": stats_payload,
        "risk_contributions": {
            "portfolio": "max_sharpe",
            "variance_pct": {name: float(v) for name, v in zip(names, component_pct)},
            "annualized_volatility_contribution": {
                name: float(v) for name, v in zip(names, vol_contrib)
            },
            "min_variance_variance_pct": {name: float(v) for name, v in zip(names, minvar_pct)},
            "risk_parity_variance_pct": {name: float(v) for name, v in zip(names, risk_parity_pct)},
        },
        "diversification_ratio": div_ratio,
        "covariance_estimate": cov_detail,
        "clusters": _clusters(returns),
        "out_of_sample": oos,
        "return_sensitivity": sensitivity,
        "frontier": frontier,
        "constraints": {
            "long_only": True,
            "fully_invested": True,
            "max_weight": max_weight,
            "shorting": False,
            "leverage": False,
        },
        "assumptions": [
            "Expected returns are arithmetic means of daily simple returns annualized by 252; this estimator is noisy.",
            f"Covariance estimator: {cov_detail['method']}; annualized by 252 and ridge-regularized only if not positive definite.",
            "Long-only, fully invested, single-period optimization; no costs, taxes, or rebalancing path.",
            "Out-of-sample rows estimate weights on the first 70% and hold them through the final 30%; this is one split.",
            "In-sample optimization and return scaling are prone to estimation error and are not forecasts.",
            "Educational simulation only, not a personalized investment recommendation.",
        ],
        "data_notice": data_module.notice_for_many(list(names)),
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }
