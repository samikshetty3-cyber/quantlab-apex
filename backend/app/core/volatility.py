"""Volatility analytics: rolling/annualized volatility, regimes, tails, GARCH(1,1)."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.stattools import acf

from . import data as data_module
from . import metrics
from .errors import DataError

TRADING_DAYS = metrics.TRADING_DAYS


def _safe(value: float) -> float | None:
    value = float(value)
    return value if np.isfinite(value) else None


def _rolling_vol(log_returns: pd.Series, window: int) -> pd.Series:
    return log_returns.rolling(window, min_periods=window).std(ddof=1) * math.sqrt(TRADING_DAYS)


def _ewma_vol(log_returns: pd.Series, decay: float) -> pd.Series:
    """RiskMetrics-style EWMA variance: sigma2_t = lambda*sigma2_{t-1} + (1-lambda)*r_t^2."""
    variance = (log_returns**2).ewm(alpha=1.0 - decay, adjust=False, min_periods=20).mean()
    return np.sqrt(variance) * math.sqrt(TRADING_DAYS)


def _range_estimators(frame: pd.DataFrame, log_returns: pd.Series) -> dict:
    """Parkinson and Garman-Klass range volatility from OHLC data."""
    required = {"open", "high", "low", "close"}
    if not required.issubset(frame.columns):
        return {"available": False, "reason": "OHLC columns are unavailable."}
    ohlc = frame[list(required)].astype(float)
    valid = (ohlc > 0).all(axis=1) & np.isfinite(ohlc).all(axis=1)
    if valid.sum() < 63:
        return {"available": False, "reason": "At least 63 complete positive OHLC rows are required."}
    ohlc = ohlc[valid]
    hl = np.log(ohlc["high"] / ohlc["low"])
    co = np.log(ohlc["close"] / ohlc["open"])
    parkinson_var = hl**2 / (4.0 * math.log(2.0))
    gk_var = (0.5 * hl**2 - (2.0 * math.log(2.0) - 1.0) * co**2).clip(lower=0.0)
    rows = []
    for window in (21, 63, 126):
        if len(ohlc) < window:
            continue
        park = np.sqrt(parkinson_var.rolling(window, min_periods=window).mean()) * math.sqrt(TRADING_DAYS)
        gk = np.sqrt(gk_var.rolling(window, min_periods=window).mean()) * math.sqrt(TRADING_DAYS)
        close_vol = _rolling_vol(log_returns.reindex(ohlc.index), window)
        rows.append(
            {
                "window": window,
                "parkinson_current": _safe(park.dropna().iloc[-1]) if park.notna().any() else None,
                "parkinson_mean": _safe(park.mean()),
                "garman_klass_current": _safe(gk.dropna().iloc[-1]) if gk.notna().any() else None,
                "garman_klass_mean": _safe(gk.mean()),
                "close_to_close_current": _safe(close_vol.dropna().iloc[-1]) if close_vol.notna().any() else None,
                "close_to_close_mean": _safe(close_vol.mean()),
            }
        )
    primary = np.sqrt(parkinson_var.rolling(21, min_periods=21).mean()) * math.sqrt(TRADING_DAYS)
    return {
        "available": bool(rows),
        "rows": rows,
        "series": {
            "dates": [str(ts.date()) for ts in primary.index],
            "values": [None if pd.isna(v) else float(v) for v in primary.to_numpy()],
        },
        "estimator_notes": {
            "parkinson": "sqrt(mean(ln(H/L)^2 / (4 ln 2))) x sqrt(252); uses the high-low range.",
            "garman_klass": "sqrt(mean(0.5 ln(H/L)^2 - (2 ln 2 - 1) ln(C/O)^2)) x sqrt(252); negative daily variances clipped to zero.",
            "close_to_close": "Sample standard deviation of daily log returns x sqrt(252).",
        },
        "caveats": [
            "Range estimators assume continuous, frictionless trading and no overnight jumps.",
            "OHLC values here are supplied by the dataset and may be unadjusted for splits or dividends.",
        ],
    }


def _autocorrelation(log_returns: pd.Series) -> dict:
    r = log_returns.dropna()
    max_lag = 20
    if float(r.std(ddof=1)) == 0:
        return {"available": False, "reason": "Returns have zero variance; autocorrelation is undefined."}
    if len(r) < max_lag * 4:
        return {"available": False, "reason": "At least 80 observations are required for autocorrelation."}
    acf_returns = acf(r, nlags=max_lag, fft=False)
    acf_squared = acf(r**2, nlags=max_lag, fft=False)
    rows = [
        {"lag": lag, "return_acf": float(acf_returns[lag]), "squared_return_acf": float(acf_squared[lag])}
        for lag in range(1, max_lag + 1)
    ]
    lb_returns = acorr_ljungbox(r, lags=[5, 10, 20], return_df=True)
    lb_squared = acorr_ljungbox(r**2, lags=[5, 10, 20], return_df=True)
    return {
        "available": True,
        "max_lag": max_lag,
        "rows": rows,
        "ljung_box_returns": [
            {"lag": int(lag), "statistic": float(row["lb_stat"]), "p_value": float(row["lb_pvalue"])}
            for lag, row in lb_returns.iterrows()
        ],
        "ljung_box_squared_returns": [
            {"lag": int(lag), "statistic": float(row["lb_stat"]), "p_value": float(row["lb_pvalue"])}
            for lag, row in lb_squared.iterrows()
        ],
        "note": "Ljung-Box p-values below 0.05 reject no autocorrelation up to the stated lag; squared returns test volatility clustering.",
    }


def _forecast_evaluation(log_returns: pd.Series) -> dict:
    """One-step GARCH forecasts with parameters frozen from a chronological train split.

    The variance recursion is filtered recursively through the test period, but
    parameters never see test data. Squared daily returns are a noisy realized
    variance proxy, so differences should be interpreted cautiously.
    """
    r = log_returns.dropna()
    if len(r) < 600:
        return {"available": False, "reason": "At least 600 observations are required for forecast evaluation."}
    split = int(len(r) * 0.7)
    train = r.iloc[:split]
    test = r.iloc[split:]
    try:
        from arch import arch_model

        scaled = train.to_numpy() * 100.0
        res = arch_model(scaled, mean="Constant", vol="GARCH", p=1, q=1, dist="normal", rescale=False).fit(
            disp="off", show_warning=False
        )
        omega = float(res.params["omega"])
        alpha = float(res.params["alpha[1]"])
        beta = float(res.params["beta[1]"])
        mu = float(res.params["mu"])
    except Exception as exc:
        return {"available": False, "reason": f"Forecast model failed: {type(exc).__name__}: {exc}"}
    values = r.to_numpy() * 100.0
    variance = np.empty(len(values))
    variance[0] = float(np.var(scaled, ddof=1))
    for t in range(1, len(values)):
        variance[t] = omega + alpha * (values[t - 1] - mu) ** 2 + beta * variance[t - 1]
    forecast_var = variance[split:]
    realized = values[split:] ** 2
    if np.any(forecast_var <= 0):
        return {"available": False, "reason": "Forecast variance became non-positive."}
    mse = float(np.mean((realized - forecast_var) ** 2))
    qlike = float(np.mean(np.log(forecast_var) + realized / forecast_var))
    constant = float(np.var(scaled, ddof=1))
    bench_mse = float(np.mean((realized - constant) ** 2))
    bench_qlike = float(np.mean(np.log(constant) + realized / constant))
    return {
        "available": True,
        "split_date": str(train.index[-1].date()),
        "test_start": str(test.index[0].date()),
        "test_observations": int(len(test)),
        "mse": mse,
        "qlike": qlike,
        "constant_variance_mse": bench_mse,
        "constant_variance_qlike": bench_qlike,
        "mse_skill_vs_constant": float(1 - mse / bench_mse) if bench_mse > 0 else None,
        "qlike_skill_vs_constant": float(1 - qlike / bench_qlike) if bench_qlike > 0 else None,
        "model": "GARCH(1,1), Gaussian, parameters fixed from the first 70% of observations",
        "note": "One-step variance forecasts scored against squared daily returns (a noisy proxy).",
    }


def _histogram(log_returns: pd.Series, bins: int = 50) -> dict:
    r = log_returns.dropna()
    counts, edges = np.histogram(r.to_numpy(), bins=bins)
    centers = (edges[:-1] + edges[1:]) / 2.0
    mu, sigma = float(r.mean()), float(r.std(ddof=1))
    width = float(edges[1] - edges[0])
    expected = stats.norm.pdf(centers, loc=mu, scale=sigma) * len(r) * width
    return {
        "bin_centers": [float(c) for c in centers],
        "counts": [int(c) for c in counts],
        "normal_expected": [float(e) for e in expected],
        "mean": mu,
        "std": sigma,
    }


def _regime_table(vol63: pd.Series, log_returns: pd.Series) -> dict:
    valid = vol63.dropna()
    if len(valid) < 30:
        return {"available": False, "reason": "Need at least 30 rolling volatility observations."}
    q1, q2 = valid.quantile([1 / 3, 2 / 3]).tolist()
    labels = pd.Series(index=valid.index, dtype="object")
    labels[valid <= q1] = "low"
    labels[(valid > q1) & (valid <= q2)] = "mid"
    labels[valid > q2] = "high"
    labels = labels.dropna()
    rows = []
    # Include the first observable day's return with its regime for subset stats.
    joined = pd.DataFrame({"regime": labels, "ret": log_returns.reindex(labels.index)}).dropna()
    for label in ("low", "mid", "high"):
        subset = joined[joined["regime"] == label]["ret"]
        if subset.empty:
            continue
        rows.append(
            {
                "regime": label,
                "days": int(len(subset)),
                "share": float(len(subset) / len(joined)),
                "average_annualized_vol": float(subset.std(ddof=1) * math.sqrt(TRADING_DAYS)) if len(subset) > 1 else 0.0,
                "mean_daily_log_return": float(subset.mean()),
                "worst_day": float(subset.min()),
                "best_day": float(subset.max()),
            }
        )
    return {
        "available": True,
        "method": "In-sample terciles of the 63-day annualized rolling volatility (relative regimes).",
        "thresholds": {"low_upper": float(q1), "mid_upper": float(q2)},
        "rows": rows,
        "series": {
            "dates": [str(ts.date()) for ts in vol63.index],
            "values": [None if pd.isna(v) else float(v) for v in vol63.to_numpy()],
            "regime": [labels.get(ts) for ts in vol63.index],
        },
    }


def _extreme_stats(log_returns: pd.Series) -> dict:
    r = log_returns.dropna()
    sigma = float(r.std(ddof=1))
    n = len(r)
    rows = []
    for k in (2, 3, 4):
        observed = int((r.abs() > k * sigma).sum())
        expected = float(n * 2 * (1 - stats.norm.cdf(k)))
        rows.append(
            {
                "threshold_sigma": k,
                "observed_count": observed,
                "expected_normal_count": expected,
                "observed_per_year": float(observed / (n / TRADING_DAYS)),
                "observed_share": float(observed / n),
            }
        )
    threshold_5pct = int((r.abs() >= 0.05).sum())
    return {
        "daily_sigma": sigma,
        "rows": rows,
        "absolute_5pct_count": threshold_5pct,
        "absolute_5pct_share": float(threshold_5pct / n),
    }


def _decade_table(log_returns: pd.Series) -> list[dict]:
    df = pd.DataFrame({"ret": log_returns.dropna()})
    df["decade"] = (df.index.year // 10) * 10
    rows = []
    for decade, group in df.groupby("decade"):
        r = group["ret"]
        rows.append(
            {
                "decade": f"{int(decade)}s",
                "observations": int(len(r)),
                "annualized_volatility": float(r.std(ddof=1) * math.sqrt(TRADING_DAYS)) if len(r) > 1 else 0.0,
                "annualized_mean_return": float(r.mean() * TRADING_DAYS),
                "worst_day": float(r.min()),
                "best_day": float(r.max()),
                "skewness": _safe(stats.skew(r, bias=False)) if len(r) > 2 else None,
                "excess_kurtosis": _safe(stats.kurtosis(r, fisher=True, bias=False)) if len(r) > 3 else None,
            }
        )
    return rows


def _fit_arch(r: pd.Series, *, vol: str, o: int, label: str, horizon: int = 21) -> dict:
    from arch import arch_model

    scaled = r.to_numpy() * 100.0
    model = arch_model(scaled, mean="Constant", vol=vol, p=1, o=o, q=1, dist="normal", rescale=False)
    res = model.fit(disp="off", show_warning=False)
    params = res.params
    omega = float(params["omega"])
    alpha = float(params["alpha[1]"])
    beta = float(params["beta[1]"])
    gamma = float(params.get("gamma[1]", 0.0)) if o else 0.0
    if vol == "GARCH":
        persistence = alpha + beta
    elif vol == "GJR-GARCH":
        persistence = alpha + beta + 0.5 * gamma
    else:
        persistence = beta
    unconditional_var_pct = omega / (1 - persistence) if 0 < persistence < 1 else float("nan")
    unconditional_vol = (
        math.sqrt(unconditional_var_pct) / 100.0 * math.sqrt(TRADING_DAYS)
        if np.isfinite(unconditional_var_pct) and unconditional_var_pct > 0
        else None
    )
    last_cond_vol = float(res.conditional_volatility[-1]) / 100.0 * math.sqrt(TRADING_DAYS)
    if vol == "EGARCH":
        # arch does not provide analytic multi-step EGARCH forecasts.
        forecast = res.forecast(
            horizon=horizon, method="simulation", simulations=1000, reindex=False
        )
    else:
        forecast = res.forecast(horizon=horizon, reindex=False)
    fvar = forecast.variance.iloc[-1].to_numpy()
    forecast_vol = float(np.sqrt(np.mean(fvar))) / 100.0 * math.sqrt(TRADING_DAYS)
    half_life = math.log(0.5) / math.log(persistence) if 0 < persistence < 1 else None
    return {
        "available": True,
        "model": label,
        "input": "daily log returns x 100 (percent)",
        "omega_percent_squared": omega,
        "alpha": alpha,
        "gamma": gamma,
        "beta": beta,
        "persistence": persistence,
        "half_life_days": half_life,
        "unconditional_annualized_volatility": unconditional_vol,
        "last_conditional_annualized_volatility": last_cond_vol,
        "forecast_horizon_days": horizon,
        "forecast_average_annualized_volatility": forecast_vol,
        "aic": float(res.aic),
        "bic": float(res.bic),
        "log_likelihood": float(res.loglikelihood),
        "observations": int(len(r)),
    }


def garch_fit(log_returns: pd.Series, horizon: int = 21) -> dict:
    """Fit GARCH(1,1) with a constant mean on percentage log returns."""
    r = log_returns.dropna()
    if len(r) < 250:
        return {"available": False, "reason": "GARCH requires at least 250 daily observations."}
    if float(r.std(ddof=1)) == 0:
        return {"available": False, "reason": "Returns have zero variance; GARCH is undefined."}
    try:
        result = _fit_arch(r, vol="GARCH", o=0, label="GARCH(1,1), constant mean, Gaussian innovations", horizon=horizon)
        result["caveats"] = [
            "Gaussian GARCH understates fat tails; residuals may remain non-normal.",
            "Parameters are estimated in-sample and are not predictive guarantees.",
            "Volatility clustering is modeled; mean returns are not.",
        ]
        return result
    except Exception as exc:  # numerical failure should not break the analytics page
        return {"available": False, "reason": f"GARCH estimation failed: {type(exc).__name__}: {exc}"}


def garch_family(log_returns: pd.Series, horizon: int = 21) -> dict:
    """Compare GARCH, GJR-GARCH, and EGARCH under a common Gaussian likelihood."""
    r = log_returns.dropna()
    if len(r) < 250:
        return {"available": False, "reason": "GARCH-family estimation requires at least 250 daily observations."}
    if float(r.std(ddof=1)) == 0:
        return {"available": False, "reason": "Returns have zero variance; GARCH is undefined."}
    specs = [
        ("GARCH", 0, "GARCH(1,1)"),
        ("GARCH", 1, "GJR-GARCH(1,1,1) with leverage"),
        ("EGARCH", 1, "EGARCH(1,1,1) with leverage"),
    ]
    models = []
    for vol, order, label in specs:
        try:
            fit = _fit_arch(r, vol=vol, o=order, label=label, horizon=horizon)
            models.append(fit)
        except Exception as exc:
            models.append({"available": False, "model": label, "reason": f"{type(exc).__name__}: {exc}"})
    available = [m for m in models if m.get("available")]
    if not available:
        return {"available": False, "reason": "No GARCH-family model converged.", "models": models}
    best = min(available, key=lambda m: m["aic"])
    return {
        "available": True,
        "models": models,
        "best_by_aic": best["model"],
        "note": "AIC comparison across Gaussian quasi-likelihoods; lower is better but not a forecast guarantee.",
        "caveats": [
            "Information criteria compare in-sample fit and can favor models that overfit.",
            "Gaussian innovations understate observed fat tails.",
            "Asymmetric terms capture leverage effects but do not establish causality.",
        ],
    }


def analyze(
    ticker: str,
    start=None,
    end=None,
    windows: tuple[int, ...] = (21, 63),
    ewma_decay: float = 0.94,
) -> dict:
    if not 0.8 <= ewma_decay < 1.0:
        raise DataError("ewma_decay must be in [0.8, 1.0).")
    close = data_module.load_close(ticker, start, end, min_obs=data_module.MIN_OBSERVATIONS)
    frame = data_module.load_prices(ticker, start, end).reindex(close.index)
    log_returns = np.log(close).diff().dropna()
    if len(log_returns) < 30:
        raise DataError("At least 30 daily observations are required for volatility analysis.")
    simple_returns = close.pct_change().dropna()
    window_series: dict[str, dict] = {}
    rolling_frames = {}
    for window in windows:
        if window < 2 or window >= len(close):
            raise DataError(f"Rolling window {window} is invalid for {len(close)} observations.")
        series = _rolling_vol(log_returns, window)
        rolling_frames[window] = series
        window_series[str(window)] = {
            "window": window,
            "annualized_current": _safe(series.dropna().iloc[-1]) if series.notna().any() else None,
            "annualized_mean": _safe(series.mean()),
            "annualized_max": _safe(series.max()),
            "annualized_min": _safe(series.min()),
        }
    vol63 = rolling_frames.get(63)
    if vol63 is None:
        vol63 = _rolling_vol(log_returns, 63)
    ewma = _ewma_vol(log_returns, ewma_decay)
    overall_vol = float(log_returns.std(ddof=1) * math.sqrt(TRADING_DAYS))
    jb = stats.jarque_bera(log_returns)
    rolling_payload = {
        "dates": [str(ts.date()) for ts in log_returns.index],
        "log_returns": [float(v) for v in log_returns.to_numpy()],
        "rolling": {
            str(w): [None if pd.isna(v) else float(v) for v in s.reindex(log_returns.index).to_numpy()]
            for w, s in rolling_frames.items()
        },
        "ewma": {
            "decay": ewma_decay,
            "values": [None if pd.isna(v) else float(v) for v in ewma.reindex(log_returns.index).to_numpy()],
        },
    }
    return {
        "ticker": str(ticker).upper(),
        "dataset": {
            "ticker": str(ticker).upper(),
            "is_synthetic": data_module.is_synthetic_ticker(str(ticker).upper()),
            "start": str(close.index[0].date()),
            "end": str(close.index[-1].date()),
            "observations": int(len(close)),
        },
        "summary": {
            "annualized_volatility": overall_vol,
            "daily_volatility": float(log_returns.std(ddof=1)),
            "mean_daily_log_return": float(log_returns.mean()),
            "annualized_mean_log_return": float(log_returns.mean() * TRADING_DAYS),
            "min_daily_log_return": float(log_returns.min()),
            "max_daily_log_return": float(log_returns.max()),
            "skewness": _safe(stats.skew(log_returns, bias=False)),
            "excess_kurtosis": _safe(stats.kurtosis(log_returns, fisher=True, bias=False)),
            "jarque_bera_statistic": float(jb.statistic),
            "jarque_bera_pvalue": float(jb.pvalue),
            "simple_return_annualized_volatility": metrics.annualized_volatility(simple_returns),
            "var_95": metrics.historical_var(simple_returns, 0.95),
            "cvar_95": metrics.historical_cvar(simple_returns, 0.95),
        },
        "windows": window_series,
        "distribution": _histogram(log_returns),
        "rolling_payload": rolling_payload,
        "regimes": _regime_table(vol63, log_returns),
        "extremes": _extreme_stats(log_returns),
        "decades": _decade_table(log_returns),
        "ewma": {
            "decay": ewma_decay,
            "current_annualized": _safe(ewma.dropna().iloc[-1]) if ewma.notna().any() else None,
            "mean_annualized": _safe(ewma.mean()),
            "max_annualized": _safe(ewma.max()),
            "definition": "sigma2_t = lambda*sigma2_{t-1} + (1-lambda)*r_t^2; annualized by sqrt(252).",
        },
        "range_estimators": _range_estimators(frame, log_returns),
        "autocorrelation": _autocorrelation(log_returns),
        "forecast_evaluation": _forecast_evaluation(log_returns),
        "garch": garch_fit(log_returns),
        "garch_family": garch_family(log_returns),
        "notes": [
            "Volatility is computed from daily log returns and annualized with sqrt(252).",
            "Regime labels use full-sample terciles and are descriptive, not ex-ante forecasts.",
            "Extreme-return counts compare with a normal distribution as a reference, not a test of normality.",
            "Range estimators use OHLC data and assume continuous trading; unadjusted prices can distort them.",
        ],
        "data_notice": data_module.notice_for(str(ticker).upper()),
    }
