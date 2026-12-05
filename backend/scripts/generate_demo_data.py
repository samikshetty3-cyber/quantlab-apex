"""Generate QuantLab's deterministic synthetic demonstration market data.

The bundled dataset is NOT real market history. It is synthetic, produced by
this script with a fixed RNG seed so every clone of the repository sees the
same prices, returns, and results. Tickers are prefixed ``QLX`` and the UI
displays a persistent "Synthetic demonstration data" badge.

Model
-----
Daily log returns follow a two-state volatility regime process with a common
market factor plus idiosyncratic noise:

    r_{i,t} = mu_{i,t} + beta_i * f_t + eps_{i,t}
    f_t     ~ Normal(0, sigma_market, regime_t)
    eps_t   ~ Student-t(nu_i) scaled to sigma_idio_i

A slow Markov transition (deterministic given the seed) switches between calm
and stressed volatility regimes. Drift is regime-dependent and decade-specific
to produce visibly different market eras without pretending to replicate any
real historical episode.

Usage
-----
    .venv/bin/python backend/scripts/generate_demo_data.py

Outputs
-------
backend/data/demo/<TICKER>.csv  (date, open, high, low, close, volume)
backend/data/demo/metadata.json
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

SEED = 20240617
START = "2005-01-03"
END = "2024-12-31"
DEMO_DIR = Path(__file__).resolve().parents[1] / "data" / "demo"

ASSETS = [
    {
        "ticker": "QLX-ALPHA",
        "profitability": "robust",
        "investment": "aggressive",
        "name": "Alpha Synthetic Equity",
        "sector": "Technology",
        "size": "large",
        "style": "growth",
        "start_price": 48.0,
        "beta": 1.18,
        "idio_vol": 0.011,
        "base_drift": 0.00074,
        "nu": 5,
    },
    {
        "ticker": "QLX-BRAVO",
        "profitability": "robust",
        "investment": "conservative",
        "name": "Bravo Synthetic Equity",
        "sector": "Industrials",
        "size": "large",
        "style": "value",
        "start_price": 31.5,
        "beta": 0.92,
        "idio_vol": 0.009,
        "base_drift": 0.00060,
        "nu": 7,
    },
    {
        "ticker": "QLX-CHARLIE",
        "profitability": "weak",
        "investment": "conservative",
        "name": "Charlie Synthetic Equity",
        "sector": "Financials",
        "size": "large",
        "style": "value",
        "start_price": 62.0,
        "beta": 1.05,
        "idio_vol": 0.012,
        "base_drift": 0.00054,
        "nu": 6,
    },
    {
        "ticker": "QLX-DELTA",
        "profitability": "weak",
        "investment": "aggressive",
        "name": "Delta Synthetic Equity",
        "sector": "Healthcare",
        "size": "small",
        "style": "growth",
        "start_price": 18.0,
        "beta": 0.85,
        "idio_vol": 0.016,
        "base_drift": 0.00066,
        "nu": 5,
    },
    {
        "ticker": "QLX-ECHO",
        "profitability": "robust",
        "investment": "aggressive",
        "name": "Echo Synthetic Equity",
        "sector": "Energy",
        "size": "small",
        "style": "value",
        "start_price": 24.0,
        "beta": 1.25,
        "idio_vol": 0.018,
        "base_drift": 0.00050,
        "nu": 4,
    },
]

BENCHMARK = {
    "ticker": "QLX-BENCH",
    "name": "QuantLab Synthetic Market Index",
    "sector": "Index",
    "size": "large",
    "style": "blend",
    "start_price": 100.0,
    "beta": 1.0,
    "idio_vol": 0.0,
    "base_drift": 0.00062,
    "nu": 8,
}

CALM_VOL = 0.0090
STRESS_VOL = 0.0240
STRESS_PROB = 0.028
CALM_PROB = 0.075


def _trading_days(start: str, end: str) -> pd.DatetimeIndex:
    return pd.bdate_range(start=start, end=end)


def _market_regimes(n: int, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    """Return (regime_vol, shock_scale) arrays. Regime 1 = stressed."""
    regime = np.zeros(n, dtype=np.int8)
    state = 0
    for t in range(n):
        u = rng.random()
        if state == 0 and u < STRESS_PROB:
            state = 1
        elif state == 1 and u < CALM_PROB:
            state = 0
        regime[t] = state
    vol = np.where(regime == 1, STRESS_VOL, CALM_VOL)
    return regime, vol


def _drift_path(dates: pd.DatetimeIndex, base: float, regime: np.ndarray) -> np.ndarray:
    """Decade-aware drift so the sample contains distinct macro eras."""
    drift = np.full(len(dates), base, dtype=float)
    years = dates.year.to_numpy()
    # Gently different secular performance by decade (annualized adjustments).
    drift = np.where((years >= 2005) & (years < 2010), drift - 0.00008, drift)
    drift = np.where((years >= 2010) & (years < 2020), drift + 0.00010, drift)
    drift = np.where(years >= 2020, drift + 0.00006, drift)
    # Stressed regimes carry negative drift (drawdown clustering).
    drift = drift - regime * 0.0009
    return drift


def _simulate_ohlc(close: np.ndarray, dates, rng: np.random.Generator) -> pd.DataFrame:
    """Derive plausible OHLC/volume around the simulated close series."""
    n = len(close)
    prev_close = np.concatenate([[close[0]], close[:-1]])
    overnight = rng.normal(0.0, 0.0028, n)
    open_ = prev_close * np.exp(overnight)
    intraday = np.abs(rng.normal(0.0, 0.0075, n))
    high = np.maximum(open_, close) * (1.0 + intraday)
    low = np.minimum(open_, close) * (1.0 - intraday * 0.95)
    low = np.minimum(low, np.minimum(open_, close))
    high = np.maximum(high, np.maximum(open_, close))
    base_volume = 2_500_000
    volume = rng.lognormal(mean=np.log(base_volume), sigma=0.35, size=n)
    volume = (volume * (1.0 + 8.0 * intraday)).astype(np.int64)
    return pd.DataFrame(
        {
            "date": dates.strftime("%Y-%m-%d"),
            "open": np.round(open_, 4),
            "high": np.round(high, 4),
            "low": np.round(low, 4),
            "close": np.round(close, 4),
            "volume": volume,
        }
    )


def main() -> None:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    dates = _trading_days(START, END)
    n = len(dates)
    regime, market_vol = _market_regimes(n, rng)

    market_shock = rng.standard_t(df=8, size=n) / np.sqrt(8 / 6)
    market_ret = _drift_path(dates, BENCHMARK["base_drift"], regime) + market_vol * market_shock

    bench_close = BENCHMARK["start_price"] * np.exp(np.cumsum(market_ret))
    bench_df = _simulate_ohlc(bench_close, dates, rng)
    bench_df.to_csv(DEMO_DIR / f"{BENCHMARK['ticker']}.csv", index=False)

    assets_meta = []
    for asset in ASSETS:
        idio = rng.standard_t(df=asset["nu"], size=n) / np.sqrt(asset["nu"] / (asset["nu"] - 2))
        idio = idio * asset["idio_vol"]
        drift = _drift_path(dates, asset["base_drift"], regime)
        ret = drift + asset["beta"] * (market_ret - _drift_path(dates, BENCHMARK["base_drift"], regime)) + idio
        close = asset["start_price"] * np.exp(np.cumsum(ret))
        df = _simulate_ohlc(close, dates, rng)
        df.to_csv(DEMO_DIR / f"{asset['ticker']}.csv", index=False)
        assets_meta.append(
            {
                "ticker": asset["ticker"],
                "name": asset["name"],
                "sector": asset["sector"],
                "size": asset["size"],
                "style": asset["style"],
                "profitability": asset["profitability"],
                "investment": asset["investment"],
                "observations": int(len(df)),
                "start": str(dates[0].date()),
                "end": str(dates[-1].date()),
                "file": f"{asset['ticker']}.csv",
            }
        )

    metadata = {
        "dataset_id": "quantlab-synthetic-demo-v1",
        "label": "Synthetic demonstration data",
        "is_synthetic": True,
        "source": "Generated deterministically by backend/scripts/generate_demo_data.py",
        "source_url": None,
        "license": "Apache-2.0 (same as this repository)",
        "seed": SEED,
        "generated_at": "2026-12-03",
        "frequency": "daily",
        "price_field": "close (unadjusted synthetic total-price series, no corporate actions)",
        "start": str(dates[0].date()),
        "end": str(dates[-1].date()),
        "observations_per_series": n,
        "benchmark": BENCHMARK["ticker"],
        "assets": assets_meta
        + [
            {
                "ticker": BENCHMARK["ticker"],
                "name": BENCHMARK["name"],
                "sector": BENCHMARK["sector"],
                "size": BENCHMARK["size"],
                "style": BENCHMARK["style"],
                "observations": int(len(bench_df)),
                "start": str(dates[0].date()),
                "end": str(dates[-1].date()),
                "file": f"{BENCHMARK['ticker']}.csv",
            }
        ],
        "disclaimer": (
            "This is simulated data created for software demonstration and education. "
            "It is not real market data, is not investment advice, and must not be used "
            "for live trading or to infer the performance of any real security."
        ),
    }
    (DEMO_DIR / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(assets_meta) + 1} series x {n} rows to {DEMO_DIR}")


if __name__ == "__main__":
    main()
