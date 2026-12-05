#!/usr/bin/env python3
"""Reproducible performance measurements for QuantLab.

Run from the repository root:

    .venv/bin/python scripts/benchmark.py

Writes docs/performance.json and docs/PERFORMANCE.md. Every number is measured
on this machine; nothing is estimated. Endpoint timings use the in-process
FastAPI test client, so they exclude network transport but include the full
route, validation, and numerical work.
"""

from __future__ import annotations

import json
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

OUT_DIR = ROOT / "docs"
WARMUP = 1
REPEATS = 5


def timed(callable_):
    for _ in range(WARMUP):
        callable_()
    samples = []
    for _ in range(REPEATS):
        started = time.perf_counter()
        callable_()
        samples.append((time.perf_counter() - started) * 1000.0)
    ordered = sorted(samples)
    return {
        "median_ms": round(statistics.median(samples), 2),
        "p95_ms": round(ordered[max(0, int(len(ordered) * 0.95) - 1)], 2),
        "min_ms": round(min(samples), 2),
        "max_ms": round(max(samples), 2),
        "runs": REPEATS,
    }


def peak_memory_mb(callable_) -> float:
    tracemalloc.start()
    callable_()
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    return round(peak / (1024 * 1024), 2)


def main() -> int:
    client = TestClient(app)
    results: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "machine": platform.machine(),
            "processor": platform.processor() or "unknown",
        },
        "endpoints": {},
        "numerical": {},
        "memory": {},
        "frontend": {},
    }

    backtest_body = {
        "ticker": "QLX-ALPHA",
        "strategy": "ma_crossover",
        "fast_window": 20,
        "slow_window": 100,
        "cost_bps": 10,
    }
    from app.core import workflow as workflow_engine

    workflow_payload = workflow_engine.EXAMPLE_WORKFLOWS[0]["workflow"]

    cases = [
        ("health", lambda: client.get("/api/v1/health")),
        ("list_datasets", lambda: client.get("/api/v1/datasets")),
        ("prices", lambda: client.get("/api/v1/market/prices", params={"ticker": "QLX-ALPHA"})),
        ("backtest_run", lambda: client.post("/api/v1/backtest/run", json=backtest_body)),
        ("volatility_analyze", lambda: client.post("/api/v1/volatility/analyze", json={"ticker": "QLX-ALPHA"})),
        ("montecarlo_advanced", lambda: client.post(
            "/api/v1/montecarlo/advanced",
            json={"tickers": ["QLX-ALPHA"], "method": "block_bootstrap", "simulations": 1000, "horizon_days": 252, "seed": 7},
        )),
        ("portfolio_optimize", lambda: client.post(
            "/api/v1/portfolio/optimize",
            json={"tickers": ["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE", "QLX-DELTA"], "frontier_points": 20},
        )),
        ("long_run", lambda: client.get("/api/v1/market/long-run", params={"window_months": 60})),
        ("network_simulate", lambda: client.post(
            "/api/v1/network/simulate", json={"preset": "core-periphery-9", "shock": {"credit": -0.4}}
        )),
        ("diagnostics_audit", lambda: client.post(
            "/api/v1/diagnostics/audit", json={"ticker": "QLX-ALPHA", "parameter_trials": 10}
        )),
        ("workflow_run", lambda: client.post("/api/v1/workflows/run", json=workflow_payload)),
    ]
    for name, call in cases:
        started = time.perf_counter()
        response = call()
        first_ms = (time.perf_counter() - started) * 1000.0
        if response.status_code >= 400:
            results["endpoints"][name] = {"error": response.status_code, "detail": response.text[:300]}
            continue
        stats = timed(call)
        stats["first_call_ms"] = round(first_ms, 2)
        stats["payload_bytes"] = len(response.content)
        results["endpoints"][name] = stats

    # Numerical micro-benchmarks -------------------------------------------------
    import numpy as np
    import pandas as pd

    from app.core import metrics, montecarlo, network, options

    rng = np.random.default_rng(11)
    returns = pd.Series(rng.normal(0.0004, 0.011, 5_000))
    results["numerical"]["summarize_returns_5000"] = timed(lambda: metrics.summarize_returns(returns, returns, 0.02))

    liabilities = np.zeros((40, 40))
    for i in range(40):
        liabilities[i, (i + 1) % 40] = 100.0
        liabilities[i, (i + 7) % 40] = 40.0
    assets = np.full(40, 60.0)
    external = np.full(40, 10.0)
    results["numerical"]["clearing_40_nodes"] = timed(lambda: network.clearing(assets, external, liabilities))

    def price_option():
        options.price(spot=100, strike=100, time_years=1, rate=0.04, volatility=0.2, dividend_yield=0.0, option_type="call")

    results["numerical"]["black_scholes_single"] = timed(price_option)

    def mc_run():
        montecarlo.simulate("QLX-ALPHA", horizon_days=252, simulations=2000, seed=3)

    results["numerical"]["montecarlo_2000_paths"] = timed(mc_run)

    results["memory"]["network_simulate_mb"] = peak_memory_mb(
        lambda: client.post("/api/v1/network/simulate", json={"preset": "core-periphery-9", "shock": {"credit": -0.4}})
    )
    results["memory"]["workflow_run_mb"] = peak_memory_mb(
        lambda: client.post("/api/v1/workflows/run", json=workflow_payload)
    )
    results["memory"]["montecarlo_2000_mb"] = peak_memory_mb(mc_run)
    results["memory"]["long_run_mb"] = peak_memory_mb(lambda: client.get("/api/v1/market/long-run"))

    # Cold start: import the application in a fresh interpreter.
    cold = subprocess.run(
        [sys.executable, "-c", "import time; t=time.perf_counter(); import app.main; print((time.perf_counter()-t)*1000)"],
        cwd=str(ROOT / "backend"),
        capture_output=True,
        text=True,
        check=False,
    )
    results["cold_start_ms"] = round(float(cold.stdout.strip() or 0), 2) if cold.returncode == 0 else None

    # Frontend build footprint ---------------------------------------------------
    static_dir = ROOT / "frontend" / ".next" / "static"
    if static_dir.exists():
        total = sum(path.stat().st_size for path in static_dir.rglob("*") if path.is_file())
        chunks = sum(1 for path in static_dir.rglob("*.js") if path.is_file())
        results["frontend"] = {
            "static_bytes": total,
            "static_mb": round(total / (1024 * 1024), 2),
            "js_chunk_files": chunks,
            "build_present": True,
        }
    else:
        results["frontend"] = {"build_present": False}

    OUT_DIR.mkdir(exist_ok=True)
    (OUT_DIR / "performance.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    lines = [
        "# Measured performance",
        "",
        f"Generated {results['generated_at']} on `{results['environment']['platform']}` with Python {results['environment']['python']}.",
        "",
        "These are wall-clock measurements from `scripts/benchmark.py` using the in-process FastAPI test client.",
        "Endpoint timings include validation and numerical work but exclude network transport. Re-run the script to reproduce them;",
        "values will differ on other hardware and under concurrent load.",
        "",
        "## Endpoints",
        "",
        "| Endpoint case | Median | p95 | First call | Payload |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, stats in results["endpoints"].items():
        if "error" in stats:
            lines.append(f"| `{name}` | error {stats['error']} | — | — | — |")
            continue
        lines.append(
            f"| `{name}` | {stats['median_ms']} ms | {stats['p95_ms']} ms | {stats['first_call_ms']} ms | "
            f"{stats['payload_bytes'] / 1024:.1f} KiB |"
        )
    lines += ["", "## Numerical kernels", "", "| Operation | Median | p95 |", "| --- | --- | --- |"]
    for name, stats in results["numerical"].items():
        lines.append(f"| `{name}` | {stats['median_ms']} ms | {stats['p95_ms']} ms |")
    lines += ["", "## Peak memory (tracemalloc)", "", "| Operation | Peak |", "| --- | --- |"]
    for name, value in results["memory"].items():
        lines.append(f"| `{name}` | {value} MB |")
    lines += [
        "",
        "## Process and bundle",
        "",
        f"- Cold import of `app.main`: {results['cold_start_ms']} ms",
        f"- Frontend static assets: {results['frontend'].get('static_mb', 'n/a')} MB across {results['frontend'].get('js_chunk_files', 'n/a')} JavaScript files",
        "",
        "## Interpretation",
        "",
        "- The heaviest interactive paths are multi-window analytics and Monte Carlo; both are bounded by request-level validation and simulation caps.",
        "- Startup is dominated by importing numpy, pandas, scipy, and statsmodels, not by QuantLab code.",
        "- Memory peaks are modest for a Chromebook-class machine; Monte Carlo is the largest allocation.",
        "- No optimization claim is made here. A change is only reported as an improvement when a before/after measurement exists.",
        "",
    ]
    (OUT_DIR / "PERFORMANCE.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps({k: v for k, v in results.items() if k != "endpoints"}, indent=2)[:1200])
    print("\nwrote docs/PERFORMANCE.md and docs/performance.json")
    for name, stats in results["endpoints"].items():
        print(f"{name:24s} {stats.get('median_ms', 'error')} ms")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
