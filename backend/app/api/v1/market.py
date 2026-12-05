"""Market dashboard and dataset endpoints."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, File, HTTPException, Query, UploadFile

from ...core import data as data_module
from ...core import longrun, metrics
from ...core.errors import DataError


def _optional_benchmark(start, end):
    """Benchmark returns if the bundled index overlaps the requested window."""
    try:
        bench = data_module.load_returns(data_module.benchmark_ticker(), start, end, min_obs=2)
        return bench
    except DataError:
        return None

router = APIRouter(tags=["market"])


def _dataset_rows() -> list[dict]:
    return [
        {
            "ticker": d.ticker,
            "name": d.name,
            "sector": d.sector,
            "asset_class": d.asset_class,
            "source": d.source,
            "is_synthetic": d.is_synthetic,
            "frequency": d.frequency,
            "start": d.start,
            "end": d.end,
            "observations": d.observations,
            "fingerprint": d.fingerprint,
            "version": d.version,
            "adjustment": d.adjustment,
            "license": d.license,
        }
        for d in data_module.list_datasets()
    ]


@router.get("/market/long-run", summary="Multi-decade U.S. equity return and volatility statistics")
def long_run(
    start: date | None = None,
    end: date | None = None,
    window_months: int = Query(60, description="Rolling volatility window in months (12, 36, 60, 120)"),
) -> dict:
    """Real monthly public data: descriptive statistics, decade table, tests, and robustness checks.

    This endpoint is intentionally separate from the daily synthetic series. It
    annualizes with 12 periods per year and reports its public provenance.
    """
    return longrun.analyze(start, end, window_months)


@router.get("/market/assets", summary="List available market datasets")
def list_assets() -> dict:
    return {
        "assets": _dataset_rows(),
        "benchmark": data_module.benchmark_ticker(),
        "data_notice": data_module.dataset_notice(),
    }


@router.get("/datasets", summary="List datasets with provenance")
def list_datasets() -> dict:
    return {"datasets": _dataset_rows(), "data_notice": data_module.dataset_notice()}


@router.get("/datasets/{ticker}", summary="Dataset provenance")
def dataset_detail(ticker: str) -> dict:
    return data_module.describe_dataset(ticker)


@router.get("/datasets/{ticker}/quality", summary="Data integrity and descriptive-quality report")
def dataset_quality(
    ticker: str,
    start: date | None = None,
    end: date | None = None,
) -> dict:
    return data_module.quality_report(ticker, start, end)


@router.post("/datasets/upload", status_code=201, summary="Upload a single-series OHLCV CSV")
async def upload_dataset(file: UploadFile = File(...)) -> dict:
    contents = await file.read(data_module.MAX_UPLOAD_BYTES + 1)
    if len(contents) > data_module.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"Upload exceeds the {data_module.MAX_UPLOAD_BYTES // (1024 * 1024)} MB limit.",
        )
    meta = data_module.save_upload(file.filename or "upload.csv", contents)
    return {
        "dataset": {
            "ticker": meta.ticker,
            "name": meta.name,
            "source": meta.source,
            "is_synthetic": meta.is_synthetic,
            "start": meta.start,
            "end": meta.end,
            "observations": meta.observations,
            "fingerprint": meta.fingerprint,
            "version": meta.version,
        },
        "message": (
            "Dataset validated and stored. Use this ticker in any analytical module. "
            "Benchmarks use the bundled synthetic index unless you supply your own series."
        ),
    }


@router.get("/market/prices", summary="Price history and summary statistics for one series")
def prices(
    ticker: str = Query(..., min_length=3, max_length=32),
    start: date | None = None,
    end: date | None = None,
) -> dict:
    close = data_module.load_close(ticker, start, end)
    frame = data_module.load_prices(ticker, start, end).reindex(close.index)
    bench_ticker = data_module.benchmark_ticker()
    try:
        bench_close = data_module.load_close(bench_ticker, start, end, min_obs=2)
        benchmark_payload = {
            "ticker": bench_ticker,
            "dates": [str(ts.date()) for ts in bench_close.index],
            "close": [float(v) for v in bench_close.to_numpy()],
        }
    except DataError:
        bench_close = None
        benchmark_payload = {"ticker": bench_ticker, "dates": [], "close": []}
    returns = close.pct_change().dropna()
    bench_returns = bench_close.pct_change().dropna() if bench_close is not None else None
    summary = metrics.summarize_returns(returns, bench_returns, 0.0)
    start_ts = close.index[0]
    end_ts = close.index[-1]
    return {
        "ticker": str(ticker).upper(),
        "dataset": data_module.describe_dataset(ticker),
        "range": {
            "start": str(start_ts.date()),
            "end": str(end_ts.date()),
            "observations": int(len(close)),
        },
        "prices": {
            "dates": [str(ts.date()) for ts in close.index],
            "close": [float(v) for v in close.to_numpy()],
            "volume": [None if v != v else float(v) for v in frame.get("volume", [None] * len(close)).to_numpy()],
        },
        "benchmark": benchmark_payload,
        "summary": summary,
        "yearly": [
            {"year": y.year, "strategy_return": y.strategy_return, "benchmark_return": y.benchmark_return}
            for y in metrics.calendar_year_returns(returns, bench_returns)
        ],
        "limitations": (
            ["No overlapping observations with the bundled benchmark index in this window; "
             "beta, correlation, and benchmark-relative statistics are omitted."]
            if bench_returns is None
            else []
        ),
        "data_notice": data_module.notice_for(str(ticker).upper()),
    }


@router.get("/market/compare", summary="Compare annualized performance across datasets")
def compare(
    tickers: str = Query(..., description="Comma-separated tickers"),
    start: date | None = None,
    end: date | None = None,
    risk_free: float = Query(0.0, ge=-0.1, le=0.5),
) -> dict:
    requested = [t.strip().upper() for t in tickers.split(",") if t.strip()]
    if not requested:
        raise HTTPException(status_code=422, detail="Provide at least one ticker.")
    if len(requested) > 10:
        raise HTTPException(status_code=422, detail="At most 10 tickers are supported.")
    bench_ticker = data_module.benchmark_ticker()
    rows = []
    for ticker in requested:
        ret = data_module.load_returns(ticker, start, end)
        bench = _optional_benchmark(start, end)
        summary = metrics.summarize_returns(ret, bench, risk_free)
        rows.append(
            {
                "ticker": str(ticker).upper(),
                "dataset": data_module.describe_dataset(ticker),
                "total_return": summary["total_return"],
                "annualized_return": summary["annualized_return"],
                "annualized_volatility": summary["annualized_volatility"],
                "sharpe_ratio": summary["sharpe_ratio"],
                "sortino_ratio": summary["sortino_ratio"],
                "max_drawdown": summary["max_drawdown"],
                "beta": summary.get("beta"),
                "correlation": summary.get("correlation"),
            }
        )
    return {
        "rows": rows,
        "benchmark": bench_ticker,
        "risk_free": risk_free,
        "data_notice": data_module.notice_for_many(requested),
        "limitations": [
            "Comparisons are in-sample over the selected window only.",
            "The bundled benchmark and assets are synthetic demonstration series.",
        ],
    }
