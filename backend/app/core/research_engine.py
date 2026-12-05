"""Structured research-method adapters for the Research Studio.

Only pre-defined quantitative methods can run. Configurations are validated by
Pydantic request models at the HTTP layer; no user-supplied code, expressions, or
shell commands are evaluated. Each adapter returns a standardized result with
metrics, datasets, provenance, CSV content, and the full analytical payload.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from . import backtest as backtest_engine
from . import data as data_module
from . import portfolio as portfolio_engine
from . import risk as risk_engine
from . import volatility as volatility_engine


def _flatten(value: dict, prefix: str = "") -> dict:
    out: dict = {}
    for key, item in value.items():
        name = f"{prefix}{key}" if not prefix else f"{prefix}.{key}"
        if isinstance(item, dict):
            out.update(_flatten(item, name))
        elif isinstance(item, (int, float, str, bool)) or item is None:
            out[name] = item
    return out


def _datasets(tickers: list[str]) -> list[dict]:
    return [data_module.describe_dataset(ticker) for ticker in dict.fromkeys(tickers)]


def _csv(columns: list[str], rows: list[list]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(columns)
    writer.writerows(rows)
    return buffer.getvalue()


def run_backtest(request) -> dict:
    cfg = backtest_engine.BacktestConfig(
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
    result = backtest_engine.run_backtest(
        request.ticker, start=request.start, end=request.end, cfg=cfg, benchmark=request.benchmark
    )
    payload = result.payload
    metrics = _flatten(payload["metrics"])
    metrics["strategy_label"] = payload["strategy_label"]
    metrics["num_trades"] = payload["num_trades"]
    metrics["exposure"] = payload["exposure"]
    csv_content = _csv(
        ["date", "close", "strategy_equity", "benchmark_equity", "strategy_drawdown", "position"],
        [
            [date, close, eq, bench, dd, position]
            for date, close, eq, bench, dd, position in zip(
                payload["dates"],
                payload["close"],
                payload["equity"]["strategy"],
                payload["equity"]["benchmark"],
                payload["drawdown"]["strategy"],
                payload["position"],
            )
        ],
    )
    config = {
        "ticker": request.ticker,
        "strategy": request.strategy,
        "start": str(request.start) if request.start else payload["dataset"]["start"],
        "end": str(request.end) if request.end else payload["dataset"]["end"],
        "cost_bps": request.cost_bps,
        "risk_free": request.risk_free,
        "benchmark": payload["benchmark_ticker"],
        **{k: v for k, v in cfg.params().items() if k not in {"cost_bps", "risk_free"}},
        "_reproduce_path": f"/api/v1/research/projects/{{project_id}}/runs/backtest",
    }
    return {
        "method": "backtest",
        "metrics": metrics,
        "datasets": _datasets([request.ticker, payload["benchmark_ticker"]]),
        "data_notice": payload["data_notice"],
        "summary": {
            "method": "Single-asset, long-only backtest with one-bar signal lag and turnover costs.",
            "method_notes": payload["assumptions"],
            "limitations": [
                "In-sample path; no walk-forward validation in this run.",
                "No taxes, dividends, borrow costs, or market impact.",
                "Synthetic data cannot establish real-market performance.",
            ],
            "headline": {
                "sharpe_ratio": payload["metrics"].get("sharpe_ratio"),
                "total_return": payload["metrics"].get("total_return"),
                "max_drawdown": payload["metrics"].get("max_drawdown"),
            },
        },
        "config": config,
        "csv_content": csv_content,
        "payload": payload,
    }


def run_volatility(request) -> dict:
    out = volatility_engine.analyze(
        request.ticker,
        start=request.start,
        end=request.end,
        windows=tuple(request.windows),
        ewma_decay=request.ewma_decay,
    )
    metrics = _flatten(out["summary"])
    if out.get("garch", {}).get("available"):
        metrics["garch_persistence"] = out["garch"]["persistence"]
        metrics["garch_forecast_volatility"] = out["garch"]["forecast_average_annualized_volatility"]
    if out.get("garch_family", {}).get("available"):
        metrics["garch_best_by_aic"] = out["garch_family"]["best_by_aic"]
    rolling = out["rolling_payload"]
    columns = ["date", "log_return"] + [f"rolling_vol_{window}" for window in out["windows"]] + ["ewma_vol"]
    rows = []
    rolling_keys = [str(window) for window in sorted(out["windows"], key=int)]
    for index, date in enumerate(rolling["dates"]):
        rows.append(
            [
                date,
                rolling["log_returns"][index],
                *[rolling["rolling"][key][index] for key in rolling_keys],
                rolling["ewma"]["values"][index] if "ewma" in rolling else None,
            ]
        )
    config = {
        "ticker": request.ticker,
        "start": str(request.start) if request.start else out["dataset"]["start"],
        "end": str(request.end) if request.end else out["dataset"]["end"],
        "windows": list(request.windows),
        "ewma_decay": request.ewma_decay,
        "_reproduce_path": f"/api/v1/research/projects/{{project_id}}/runs/volatility",
    }
    return {
        "method": "volatility",
        "metrics": metrics,
        "datasets": _datasets([request.ticker]),
        "data_notice": out["data_notice"],
        "summary": {
            "method": "Daily log-return volatility, EWMA, range estimators, GARCH family, regimes, and tails.",
            "method_notes": out["notes"],
            "limitations": [
                "Regime labels and thresholds are in-sample descriptive statistics.",
                "GARCH estimates are in-sample; forecast evaluation is a noisy proxy.",
                "Range estimators depend on unadjusted OHLC quality.",
            ],
            "headline": {
                "annualized_volatility": out["summary"]["annualized_volatility"],
                "var_95": out["summary"]["var_95"],
                "garch_best": out.get("garch_family", {}).get("best_by_aic"),
            },
        },
        "config": config,
        "csv_content": _csv(columns, rows),
        "payload": out,
    }


def run_risk(request) -> dict:
    out = risk_engine.analyze(
        request.ticker,
        benchmark=request.benchmark,
        start=request.start,
        end=request.end,
        risk_free=request.risk_free,
        confidences=tuple(request.confidences),
        corr_tickers=request.corr_tickers,
    )
    metrics = _flatten(out["summary"])
    metrics.update({f"statistics.{key}": value for key, value in out["statistics"].items()})
    config = {
        "ticker": request.ticker,
        "benchmark": request.benchmark or out["benchmark_ticker"],
        "start": str(request.start) if request.start else out["dataset"]["start"],
        "end": str(request.end) if request.end else out["dataset"]["end"],
        "risk_free": request.risk_free,
        "confidences": list(request.confidences),
        "corr_tickers": list(request.corr_tickers or []),
        "_reproduce_path": f"/api/v1/research/projects/{{project_id}}/runs/risk",
    }
    series = out["series"]
    columns = ["date", "equity", "benchmark_equity", "drawdown", "benchmark_drawdown"]
    rows = [
        [date, series["equity"][i], series["benchmark_equity"][i], series["drawdown"][i], series["benchmark_drawdown"][i]]
        for i, date in enumerate(series["dates"])
    ]
    return {
        "method": "risk",
        "metrics": metrics,
        "datasets": _datasets([request.ticker, out["benchmark_ticker"]]),
        "data_notice": out["data_notice"],
        "summary": {
            "method": "Historical and parametric tail risk, drawdowns, stress episodes, and rolling correlation.",
            "method_notes": out["notes"],
            "limitations": [
                "Stress episodes are identified in-sample and therefore selected with hindsight.",
                "Historical VaR reflects only observed outcomes; parametric VaR assumes normal iid returns.",
                "Risk measures are not guarantees and omit liquidity and funding risk.",
            ],
            "headline": {
                "sharpe_ratio": out["summary"].get("sharpe_ratio"),
                "max_drawdown": out["summary"].get("max_drawdown"),
                "var_95": out["summary"].get("var_95"),
            },
        },
        "config": config,
        "csv_content": _csv(columns, rows),
        "payload": out,
    }


def run_portfolio(request) -> dict:
    out = portfolio_engine.optimize(
        request.tickers,
        start=request.start,
        end=request.end,
        risk_free=request.risk_free,
        frontier_points=request.frontier_points,
        max_weight=request.max_weight,
        covariance=request.covariance,
    )
    metrics = {}
    for portfolio_name, stats in out["portfolio_stats"].items():
        metrics[f"{portfolio_name}.expected_annual_return"] = stats["expected_annual_return"]
        metrics[f"{portfolio_name}.annual_volatility"] = stats["annual_volatility"]
        metrics[f"{portfolio_name}.sharpe_ratio"] = stats["sharpe_ratio"]
    metrics["diversification_ratio"] = out["diversification_ratio"]
    metrics["shrinkage_intensity"] = out["covariance_estimate"].get("shrinkage_intensity")
    components = out["risk_contributions"]["variance_pct"]
    rows = []
    for portfolio_name, weights in out["weights"].items():
        for asset, weight in zip(out["assets"], weights):
            rows.append(
                [
                    portfolio_name,
                    asset,
                    weight,
                    out["inputs"]["expected_annual_returns"][out["assets"].index(asset)],
                    out["inputs"]["annual_volatilities"][out["assets"].index(asset)],
                    components.get(asset) if portfolio_name == "max_sharpe" else None,
                ]
            )
    config = {
        "tickers": list(request.tickers),
        "start": str(request.start) if request.start else out["window"]["start"],
        "end": str(request.end) if request.end else out["window"]["end"],
        "risk_free": request.risk_free,
        "frontier_points": request.frontier_points,
        "max_weight": request.max_weight,
        "covariance": request.covariance,
        "_reproduce_path": f"/api/v1/research/projects/{{project_id}}/runs/portfolio",
    }
    return {
        "method": "portfolio",
        "metrics": metrics,
        "datasets": _datasets(list(request.tickers)),
        "data_notice": out["data_notice"],
        "summary": {
            "method": "Long-only portfolio optimization with configurable covariance and weight caps.",
            "method_notes": out["assumptions"],
            "limitations": [
                "Mean-variance optimization is highly sensitive to noisy expected returns.",
                "Weights are hypothetical, not personalized recommendations.",
                "The OOS evaluation is a single chronological split, not a live track record.",
            ],
            "headline": {
                "max_sharpe_sharpe_ratio": out["portfolio_stats"]["max_sharpe"]["sharpe_ratio"],
                "max_sharpe_volatility": out["portfolio_stats"]["max_sharpe"]["annual_volatility"],
                "diversification_ratio": out["diversification_ratio"],
            },
        },
        "config": config,
        "csv_content": _csv(
            ["portfolio", "asset", "weight", "expected_annual_return", "annual_volatility", "risk_contribution_pct"],
            rows,
        ),
        "payload": out,
    }


def attach_reproduce_path(result: dict, project_id: str) -> dict:
    result["config"]["_reproduce_path"] = result["config"]["_reproduce_path"].replace("{project_id}", project_id)
    result["generated_at"] = datetime.now(timezone.utc).isoformat()
    result["payload"]["research"] = {
        "method": result["method"],
        "config": result["config"],
        "metrics": result["metrics"],
        "generated_at": result["generated_at"],
    }
    return result
