"""Reproducible local performance benchmarks for QuantLab core computations.

Run from the repository root:
    .venv/bin/python backend/scripts/benchmark.py

Writes docs/BENCHMARKS.md and docs/benchmarks.json with measured wall-clock
times from this machine. Numbers are environment-specific and must not be
presented as universal performance claims.
"""

from __future__ import annotations

import json
import platform
import statistics
import sys
import time
import tracemalloc
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core import backtest, data, factors, macro, metrics, ml, montecarlo, options, portfolio, risk, validation, volatility  # noqa: E402

REPEATS = 3


def _timed(fn, *args, **kwargs) -> tuple[dict, float]:
    times = []
    result = None
    for _ in range(REPEATS):
        start = time.perf_counter()
        result = fn(*args, **kwargs)
        times.append((time.perf_counter() - start) * 1000)
    return result or {}, statistics.median(times)


def _measure(name: str, fn, *args, **kwargs) -> dict:
    fn(*args, **kwargs)  # warm-up: imports/caches are not part of the reported cost
    _, median = _timed(fn, *args, **kwargs)
    tracemalloc.start()
    start = time.perf_counter()
    output = fn(*args, **kwargs)
    elapsed = (time.perf_counter() - start) * 1000
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    payload_size = len(json.dumps(output, default=str)) if isinstance(output, dict) else 0
    return {
        "case": name,
        "median_ms": round(median, 2),
        "single_ms": round(elapsed, 2),
        "peak_tracemalloc_mb": round(peak / (1024 * 1024), 2),
        "json_payload_kb": round(payload_size / 1024, 1),
    }


def main() -> int:
    cases = [
        ("load 5,217 closes", lambda: {"rows": len(data.load_close("QLX-ALPHA"))}),
        ("summarize 5,216 daily returns", lambda: metrics.summarize_returns(data.load_returns("QLX-ALPHA"))),
        ("data quality report", lambda: data.quality_report("QLX-ALPHA")),
        ("single-asset MA backtest", lambda: backtest.run_backtest("QLX-ALPHA").payload),
        ("walk-forward (4 folds)", lambda: validation.walk_forward("QLX-ALPHA", strategy="ma_crossover", train_days=756, test_days=252, embargo_days=5)),
        ("diagnostics (200 bootstrap paths)", lambda: validation.diagnostics("QLX-ALPHA", strategy="ma_crossover", simulations=200, block_size=20)),
        ("volatility suite incl. GARCH family", lambda: volatility.analyze("QLX-ALPHA")),
        ("risk suite incl. stress and rolling correlation", lambda: risk.analyze("QLX-ALPHA")),
        ("portfolio optimization (5 assets)", lambda: portfolio.optimize(["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE", "QLX-DELTA", "QLX-ECHO"])),
        ("five-factor regression", lambda: factors.regress("QLX-ALPHA", factors_requested=["MKT", "SMB", "HML", "RMW", "CMA"])),
        ("advanced Monte Carlo (1,000 paths)", lambda: montecarlo.simulate_advanced(["QLX-ALPHA", "QLX-BRAVO"], method="correlated_gbm", simulations=1000, seed=42)),
        ("Black-Scholes + Greeks", lambda: options.price(spot=100, strike=100, time_years=1, rate=0.04, volatility=0.2)),
        ("ML direction (no ensemble)", lambda: ml.run("QLX-ALPHA", task="direction", include_ensemble=False, seed=42)),
        ("macro dashboard (6 series)", lambda: macro.dashboard()),
    ]
    rows = []
    for name, fn in cases:
        try:
            rows.append(_measure(name, fn))
            print(f"ok  {name}: {rows[-1]['median_ms']} ms")
        except Exception as exc:  # report an actual failure rather than hiding it
            rows.append({"case": name, "error": str(exc)})
            print(f"ERR {name}: {exc}")

    environment = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "processor": platform.processor() or "unknown",
        "repeats": REPEATS,
        "measured_at": datetime.now(timezone.utc).isoformat(),
        "note": "Wall-clock medians from one local run. Not a cross-machine benchmark.",
    }
    payload = {"environment": environment, "results": rows}
    docs = ROOT / "docs"
    docs.mkdir(exist_ok=True)
    (docs / "benchmarks.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    lines = [
        "# QuantLab benchmarks",
        "",
        f"Measured locally on {environment['measured_at']} with Python {environment['python']}.",
        "",
        f"Platform: `{environment['platform']}`. Median of {REPEATS} timed runs after one warm-up. These are",
        "single-process, single-user measurements; they are not claims about production throughput.",
        "",
        "| Case | Median ms | Peak traced MB | JSON payload KB |",
        "| --- | ---: | ---: | ---: |",
    ]
    for row in rows:
        if "error" in row:
            lines.append(f"| {row['case']} | FAILED | — | — |")
        else:
            lines.append(f"| {row['case']} | {row['median_ms']} | {row['peak_tracemalloc_mb']} | {row['json_payload_kb']} |")
    lines += [
        "",
        "## Interpretation",
        "",
        "- Walk-forward and diagnostics dominate CPU because they repeatedly refit parameter grids.",
        "- ML time grows with model count; the benchmark excludes the ensemble to keep the run bounded.",
        "- `tracemalloc` measures Python allocations only; native NumPy buffers are partially represented.",
        "- Reproduce with `.venv/bin/python backend/scripts/benchmark.py`. Results vary by machine and load.",
        "",
    ]
    (docs / "BENCHMARKS.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {docs / 'BENCHMARKS.md'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
