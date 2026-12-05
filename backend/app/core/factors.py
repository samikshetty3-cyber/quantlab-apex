"""Factor research: Fama-French-style OLS with HAC standard errors.

Factors are constructed from the bundled five-asset synthetic cross-section:

- MKT: benchmark return minus the daily risk-free rate.
- SMB: equal-weighted small-cap portfolio minus equal-weighted large-cap portfolio.
- HML: equal-weighted value portfolio minus equal-weighted growth portfolio.
- RMW: robust-profitability minus weak-profitability portfolio.
- CMA: conservative-investment minus aggressive-investment portfolio.
- MOM: prior 126-day winners (top half) minus losers (bottom half), rebalanced
  daily. The sorting signal is lagged one day so factor returns never use
  same-day information.

Size, style, profitability, and investment classifications are static synthetic
metadata, so all long-short factors are illustrative and subject to
classification bias. Standard errors use Newey-West HAC with an automatic lag
length. Model comparisons and rolling exposures are diagnostic, not evidence of
a true factor structure.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats
from statsmodels.stats.diagnostic import het_breuschpagan
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.stattools import durbin_watson, jarque_bera

from . import data as data_module
from . import metrics
from .errors import DataError, InsufficientDataError

TRADING_DAYS = metrics.TRADING_DAYS
MIN_FACTOR_OBS = 250


def _asset_metadata() -> dict[str, dict]:
    return {a["ticker"]: a for a in data_module.demo_metadata()["assets"]}


def _long_short_weights(groups_long: list[str], groups_short: list[str], columns: list[str]) -> np.ndarray:
    w = np.zeros(len(columns))
    index = {c: i for i, c in enumerate(columns)}
    if groups_long:
        for t in groups_long:
            w[index[t]] += 1.0 / len(groups_long)
    if groups_short:
        for t in groups_short:
            w[index[t]] -= 1.0 / len(groups_short)
    return w


def build_factors(
    start=None, end=None, momentum_lookback: int = 126, risk_free: float = 0.0
) -> tuple[pd.DataFrame, dict]:
    meta = _asset_metadata()
    tickers = [t for t in meta if meta[t]["sector"] != "Index"]
    closes = data_module.align_closes(tickers, start, end)
    returns = closes.pct_change().dropna()
    columns = [str(c).upper() for c in closes.columns]
    bench = data_module.load_returns(data_module.benchmark_ticker(), start, end, min_obs=60)
    bench.name = "MKT"

    small = [t for t in columns if meta[t]["size"] == "small"]
    large = [t for t in columns if meta[t]["size"] == "large"]
    value = [t for t in columns if meta[t]["style"] == "value"]
    growth = [t for t in columns if meta[t]["style"] == "growth"]
    robust = [t for t in columns if meta[t].get("profitability") == "robust"]
    weak = [t for t in columns if meta[t].get("profitability") == "weak"]
    conservative = [t for t in columns if meta[t].get("investment") == "conservative"]
    aggressive = [t for t in columns if meta[t].get("investment") == "aggressive"]
    if not all((small, large, value, growth, robust, weak, conservative, aggressive)):
        raise DataError("Factor construction requires size, style, profitability, and investment groups.")

    w_smb = _long_short_weights(small, large, columns)
    w_hml = _long_short_weights(value, growth, columns)
    w_rmw = _long_short_weights(robust, weak, columns)
    w_cma = _long_short_weights(conservative, aggressive, columns)
    smb = pd.Series(returns.to_numpy() @ w_smb, index=returns.index, name="SMB")
    hml = pd.Series(returns.to_numpy() @ w_hml, index=returns.index, name="HML")
    rmw = pd.Series(returns.to_numpy() @ w_rmw, index=returns.index, name="RMW")
    cma = pd.Series(returns.to_numpy() @ w_cma, index=returns.index, name="CMA")

    scores = closes.pct_change(momentum_lookback).shift(1)
    mom_values = []
    mom_index = []
    for ts, row in scores.iterrows():
        valid = row.dropna()
        if len(valid) < 4:
            continue
        n_long = max(1, len(valid) // 2)
        ranked = valid.sort_values(ascending=False)
        winners = [str(t).upper() for t in ranked.index[:n_long]]
        losers = [str(t).upper() for t in ranked.index[-n_long:]]
        w = _long_short_weights(winners, losers, columns)
        mom_values.append(float(returns.loc[ts].to_numpy() @ w))
        mom_index.append(ts)
    mom = pd.Series(mom_values, index=pd.DatetimeIndex(mom_index), name="MOM")

    rf_daily = risk_free / TRADING_DAYS
    factors = pd.concat(
        [
            (bench - rf_daily).rename("MKT"),
            smb.rename("SMB"),
            hml.rename("HML"),
            rmw.rename("RMW"),
            cma.rename("CMA"),
            mom.rename("MOM"),
        ],
        axis=1,
        join="inner",
    ).dropna()
    if len(factors) < MIN_FACTOR_OBS:
        raise InsufficientDataError(
            f"Only {len(factors)} aligned factor observations; at least {MIN_FACTOR_OBS} are required.",
            required=MIN_FACTOR_OBS,
            available=len(factors),
        )
    definitions = {
        "MKT": {
            "description": "Benchmark excess return over the daily risk-free rate.",
            "construction": "QLX-BENCH daily simple return minus risk_free / 252.",
        },
        "SMB": {
            "description": "Small-minus-big.",
            "construction": f"Equal-weight {'/'.join(small)} minus equal-weight {'/'.join(large)}; static classification.",
        },
        "HML": {
            "description": "Value-minus-growth.",
            "construction": f"Equal-weight {'/'.join(value)} minus equal-weight {'/'.join(growth)}; static classification.",
        },
        "RMW": {
            "description": "Robust-minus-weak profitability.",
            "construction": f"Equal-weight {'/'.join(robust)} minus equal-weight {'/'.join(weak)}; static synthetic classification.",
        },
        "CMA": {
            "description": "Conservative-minus-aggressive investment.",
            "construction": f"Equal-weight {'/'.join(conservative)} minus equal-weight {'/'.join(aggressive)}; static synthetic classification.",
        },
        "MOM": {
            "description": f"{momentum_lookback}-day momentum long-short.",
            "construction": f"Top-half minus bottom-half trailing {momentum_lookback}-day returns, signal lagged one day.",
        },
    }
    return factors, {"definitions": definitions, "asset_returns": returns, "columns": columns, "meta": meta}


def _model_comparison(y: pd.Series, factors: pd.DataFrame) -> dict:
    """Nested factor specifications with one chronological out-of-sample split."""
    specs = [
        ("CAPM", ["MKT"]),
        ("Fama-French 3", ["MKT", "SMB", "HML"]),
        ("Carhart 4", ["MKT", "SMB", "HML", "MOM"]),
        ("Fama-French 5", ["MKT", "SMB", "HML", "RMW", "CMA"]),
        ("FF5 + momentum", ["MKT", "SMB", "HML", "RMW", "CMA", "MOM"]),
    ]
    data = pd.concat([y.rename("y"), factors], axis=1, join="inner").dropna()
    split = int(len(data) * 0.7)
    rows = []
    for label, names in specs:
        frame = data[["y", *names]]
        train = frame.iloc[:split]
        test = frame.iloc[split:]
        if len(test) < 30:
            continue
        xt = sm.add_constant(train[names].to_numpy(), has_constant="add")
        fit = sm.OLS(train["y"].to_numpy(), xt).fit(
            cov_type="HAC", cov_kwds={"maxlags": max(1, int(len(train) ** (2 / 9)))}
        )
        xv = sm.add_constant(test[names].to_numpy(), has_constant="add")
        pred = xv @ fit.params
        resid = test["y"].to_numpy() - pred
        sse = float(np.sum(resid**2))
        sst = float(np.sum((test["y"].to_numpy() - test["y"].mean()) ** 2))
        rows.append(
            {
                "model": label,
                "factors": names,
                "train_observations": int(len(train)),
                "test_observations": int(len(test)),
                "r_squared": float(fit.rsquared),
                "adjusted_r_squared": float(fit.rsquared_adj),
                "aic": float(fit.aic),
                "bic": float(fit.bic),
                "alpha_annualized": float(fit.params[0] * TRADING_DAYS),
                "alpha_p_value": float(fit.pvalues[0]),
                "oos_r_squared": float(1 - sse / sst) if sst > 0 else None,
                "oos_rmse": float(np.sqrt(np.mean(resid**2))),
                "oos_mae": float(np.mean(np.abs(resid))),
            }
        )
    best_oos = max((row for row in rows if row["oos_r_squared"] is not None), key=lambda row: row["oos_r_squared"], default=None)
    return {
        "split_date": str(data.index[split - 1].date()) if split > 0 else None,
        "rows": rows,
        "best_oos": best_oos["model"] if best_oos else None,
        "method": "Each nested specification is fit on the first 70% and evaluated on the final 30%; factor construction uses the full sample.",
        "caveat": "Factor portfolios themselves use full-sample static classifications; OOS metrics are not a clean live simulation.",
    }


def _rolling_exposures(y: pd.Series, factors: pd.DataFrame, names: list[str], window: int = 252) -> dict:
    data = pd.concat([y.rename("y"), factors[names]], axis=1, join="inner").dropna()
    series = {}
    summary = []
    for name in names:
        beta = data["y"].rolling(window, min_periods=window).cov(data[name]) / data[name].rolling(
            window, min_periods=window
        ).var()
        series[name] = [None if not np.isfinite(v) else float(v) for v in beta.to_numpy()]
        valid = beta.dropna()
        summary.append(
            {
                "factor": name,
                "current": float(valid.iloc[-1]) if not valid.empty else None,
                "mean": float(valid.mean()) if not valid.empty else None,
                "min": float(valid.min()) if not valid.empty else None,
                "max": float(valid.max()) if not valid.empty else None,
            }
        )
    return {
        "window": window,
        "dates": [str(ts.date()) for ts in data.index],
        "series": series,
        "summary": summary,
        "note": "Univariate rolling betas; they do not control for the other factors.",
    }


def regress(
    ticker: str,
    start=None,
    end=None,
    risk_free: float = 0.02,
    momentum_lookback: int = 126,
    factors_requested: list[str] | None = None,
) -> dict:
    if not -0.1 <= risk_free <= 0.5:
        raise DataError("risk_free must be between -10% and 50%.")
    factors, context = build_factors(start, end, momentum_lookback, risk_free)
    names = factors_requested or ["MKT", "SMB", "HML", "RMW", "CMA"]
    names = list(dict.fromkeys([n.upper() for n in names]))
    unknown = [n for n in names if n not in factors.columns]
    if unknown:
        raise DataError(f"Unknown factor(s): {', '.join(unknown)}.")
    if len(names) < 1:
        raise DataError("Select at least one factor.")
    if "MKT" not in names:
        names = ["MKT", *names]

    asset_returns = data_module.load_returns(ticker, start, end, min_obs=MIN_FACTOR_OBS)
    y = (asset_returns - risk_free / TRADING_DAYS).rename("excess_return")
    X = factors[names]
    joined = pd.concat([y, X], axis=1, join="inner").dropna()
    if len(joined) < MIN_FACTOR_OBS:
        raise InsufficientDataError(
            f"Only {len(joined)} aligned observations for the regression; at least {MIN_FACTOR_OBS} are required.",
            required=MIN_FACTOR_OBS,
            available=len(joined),
        )
    yv = joined["excess_return"].to_numpy()
    Xv = sm.add_constant(joined[names].to_numpy(), has_constant="add")
    model = sm.OLS(yv, Xv)
    lags = int(math.floor(4 * (len(joined) / 100.0) ** (2.0 / 9.0)))
    fit = model.fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    labels = ["const", *names]
    ci = fit.conf_int(alpha=0.05)
    residuals = fit.resid
    vif = {}
    for i, name in enumerate(names, start=1):
        try:
            vif[name] = float(variance_inflation_factor(Xv, i))
        except Exception:
            vif[name] = None
    jb_result = jarque_bera(residuals)
    jb_stat, jb_p = jb_result[0], jb_result[1]
    bp = het_breuschpagan(residuals, Xv)
    annual_alpha = float(fit.params[0] * TRADING_DAYS)
    loadings = []
    for i, label in enumerate(labels):
        loadings.append(
            {
                "factor": label,
                "coefficient": float(fit.params[i]),
                "std_error": float(fit.bse[i]),
                "t_stat": float(fit.tvalues[i]),
                "p_value": float(fit.pvalues[i]),
                "ci_low": float(ci[i][0]),
                "ci_high": float(ci[i][1]),
                "significant_5pct": bool(fit.pvalues[i] < 0.05),
            }
        )
    factor_stats = []
    for name in names:
        series = joined[name]
        factor_stats.append(
            {
                "factor": name,
                "mean_annualized": float(series.mean() * TRADING_DAYS),
                "annualized_volatility": float(series.std(ddof=1) * math.sqrt(TRADING_DAYS)),
                "sharpe": float(series.mean() / series.std(ddof=1) * math.sqrt(TRADING_DAYS))
                if series.std(ddof=1) > 0
                else 0.0,
            }
        )
    counts, edges = np.histogram(residuals, bins=30)
    comparison = _model_comparison(y, factors)
    rolling = _rolling_exposures(y, factors, names)
    return {
        "ticker": str(ticker).upper(),
        "factors": names,
        "risk_free": risk_free,
        "window": {
            "start": str(joined.index[0].date()),
            "end": str(joined.index[-1].date()),
            "observations": int(len(joined)),
        },
        "model": {
            "specification": f"excess_return_t = alpha + {' + '.join(f'beta_{n} * {n}_t' for n in names)} + epsilon_t",
            "estimator": "Ordinary least squares with Newey-West HAC covariance",
            "hac_maxlags": lags,
            "confidence_level": 0.95,
            "alpha_annualized": annual_alpha,
        },
        "loadings": loadings,
        "fit": {
            "r_squared": float(fit.rsquared),
            "adjusted_r_squared": float(fit.rsquared_adj),
            "f_statistic": float(fit.fvalue),
            "f_pvalue": float(fit.f_pvalue),
            "aic": float(fit.aic),
            "bic": float(fit.bic),
            "residual_std_error": float(np.std(residuals, ddof=len(labels))),
        },
        "diagnostics": {
            "jarque_bera_statistic": float(jb_stat),
            "jarque_bera_pvalue": float(jb_p),
            "jarque_bera_normal_residuals_5pct": bool(jb_p > 0.05),
            "durbin_watson": float(durbin_watson(residuals)),
            "breusch_pagan_statistic": float(bp[0]),
            "breusch_pagan_pvalue": float(bp[1]),
            "variance_inflation_factors": vif,
            "condition_number": float(np.linalg.cond(Xv)),
        },
        "factor_statistics": factor_stats,
        "factor_correlation": {
            "factors": names,
            "matrix": [[float(v) for v in row] for row in joined[names].corr().to_numpy()],
        },
        "residual_histogram": {
            "bin_centers": [float((edges[i] + edges[i + 1]) / 2) for i in range(len(counts))],
            "counts": [int(c) for c in counts],
        },
        "factor_definitions": {k: context["definitions"][k] for k in names},
        "model_comparison": comparison,
        "rolling_exposures": rolling,
        "notes": [
            "Coefficients are per unit of factor exposure; alpha is the daily intercept annualized by 252.",
            "HAC (Newey-West) errors are robust to heteroskedasticity and autocorrelation; p-values are two-sided.",
            "High VIF or condition number signals collinearity and unstable individual coefficients.",
            "SMB/HML/RMW/CMA use static synthetic classifications and are illustrative, not production factor models.",
            "Model comparison uses one chronological 70/30 split; OOS R-squared can be strongly negative for noisy daily returns.",
            "Rolling betas use 252-day windows and are descriptive, not structural estimates.",
            "Regression association is not causation and does not constitute a trading recommendation.",
        ],
        "data_notice": data_module.notice_for_many([str(ticker).upper()]),
        "generated_at": pd.Timestamp.utcnow().isoformat(),
    }
