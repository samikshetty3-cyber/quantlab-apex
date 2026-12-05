"""Command-line interface for QuantLab.

Examples:
    quantlab health
    quantlab prices QLX-ALPHA --start 2020-01-01
    quantlab backtest QLX-ALPHA --strategy ma_crossover --fast-window 20 --slow-window 100
    quantlab risk QLX-ALPHA --benchmark QLX-BENCH
    quantlab research run PROJECT_ID --method risk --params '{"ticker":"QLX-ALPHA"}'
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from .client import QuantLabClient
from .errors import QuantLabError


def _client(args: argparse.Namespace) -> QuantLabClient:
    return QuantLabClient(args.base_url, timeout=args.timeout)


def _emit(payload: Any, args: argparse.Namespace) -> int:
    rendered = json.dumps(payload, indent=2, default=str)
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(rendered + "\n", encoding="utf-8")
        print(str(path))
    else:
        print(rendered)
    return 0


def _body(args: argparse.Namespace, names: tuple[str, ...]) -> dict[str, Any]:
    return {name: getattr(args, name) for name in names if getattr(args, name, None) is not None}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="quantlab", description="QuantLab research API client. Research and education only.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="QuantLab API origin")
    parser.add_argument("--timeout", type=float, default=120.0, help="Request timeout in seconds")
    sub = parser.add_subparsers(dest="command", required=True)

    health = sub.add_parser("health", help="Check API readiness and provenance")
    health.add_argument("--out")
    health.set_defaults(func=lambda args: _emit(_client(args).health(), args))

    datasets = sub.add_parser("datasets", help="List datasets")
    datasets.add_argument("--out")
    datasets.set_defaults(func=lambda args: _emit(_client(args).datasets(), args))

    quality = sub.add_parser("quality", help="Dataset quality and coverage")
    quality.add_argument("ticker")
    quality.add_argument("--out")
    quality.set_defaults(func=lambda args: _emit(_client(args).quality(args.ticker), args))

    prices = sub.add_parser("prices", help="Price history and summary metrics")
    prices.add_argument("ticker")
    prices.add_argument("--start")
    prices.add_argument("--end")
    prices.add_argument("--out")
    prices.set_defaults(func=lambda args: _emit(_client(args).prices(args.ticker, start=args.start, end=args.end), args))

    backtest = sub.add_parser("backtest", help="Run a single-asset backtest")
    backtest.add_argument("ticker")
    backtest.add_argument("--strategy", default="ma_crossover")
    backtest.add_argument("--start")
    backtest.add_argument("--end")
    backtest.add_argument("--fast-window", type=int)
    backtest.add_argument("--slow-window", type=int)
    backtest.add_argument("--lookback", type=int)
    backtest.add_argument("--ma-window", type=int)
    backtest.add_argument("--entry-z", type=float)
    backtest.add_argument("--exit-z", type=float)
    backtest.add_argument("--cost-bps", type=float)
    backtest.add_argument("--risk-free", type=float)
    backtest.add_argument("--out")
    backtest.set_defaults(
        func=lambda args: _emit(
            _client(args).backtest(
                args.ticker,
                strategy=args.strategy,
                start=args.start,
                end=args.end,
                **_body(args, ("fast_window", "slow_window", "lookback", "ma_window", "entry_z", "exit_z", "cost_bps", "risk_free")),
            ),
            args,
        )
    )

    walk = sub.add_parser("walk-forward", help="Rolling walk-forward validation")
    walk.add_argument("ticker")
    walk.add_argument("--strategy", default="ma_crossover")
    walk.add_argument("--start")
    walk.add_argument("--end")
    walk.add_argument("--train-days", type=int, default=756)
    walk.add_argument("--test-days", type=int, default=252)
    walk.add_argument("--embargo-days", type=int, default=5)
    walk.add_argument("--cost-bps", type=float, default=10.0)
    walk.add_argument("--out")
    walk.set_defaults(
        func=lambda args: _emit(
            _client(args).walk_forward(
                args.ticker,
                strategy=args.strategy,
                start=args.start,
                end=args.end,
                train_days=args.train_days,
                test_days=args.test_days,
                embargo_days=args.embargo_days,
                cost_bps=args.cost_bps,
            ),
            args,
        )
    )

    risk = sub.add_parser("risk", help="Risk report")
    risk.add_argument("ticker")
    risk.add_argument("--benchmark", default="QLX-BENCH")
    risk.add_argument("--start")
    risk.add_argument("--end")
    risk.add_argument("--risk-free", type=float, default=0.02)
    risk.add_argument("--out")
    risk.set_defaults(
        func=lambda args: _emit(
            _client(args).risk(args.ticker, benchmark=args.benchmark, start=args.start, end=args.end, risk_free=args.risk_free), args
        )
    )

    volatility = sub.add_parser("volatility", help="Volatility report")
    volatility.add_argument("ticker")
    volatility.add_argument("--start")
    volatility.add_argument("--end")
    volatility.add_argument("--windows", default="21,63", help="Comma-separated rolling windows")
    volatility.add_argument("--out")
    volatility.set_defaults(
        func=lambda args: _emit(
            _client(args).volatility(
                args.ticker, start=args.start, end=args.end, windows=[int(value) for value in args.windows.split(",") if value]
            ),
            args,
        )
    )

    portfolio = sub.add_parser("portfolio", help="Portfolio optimization")
    portfolio.add_argument("tickers", nargs="+")
    portfolio.add_argument("--start")
    portfolio.add_argument("--end")
    portfolio.add_argument("--risk-free", type=float, default=0.02)
    portfolio.add_argument("--covariance", choices=["sample", "ledoit_wolf"], default="ledoit_wolf")
    portfolio.add_argument("--max-weight", type=float)
    portfolio.add_argument("--out")
    portfolio.set_defaults(
        func=lambda args: _emit(
            _client(args).portfolio(
                args.tickers,
                start=args.start,
                end=args.end,
                risk_free=args.risk_free,
                covariance=args.covariance,
                **({"max_weight": args.max_weight} if args.max_weight is not None else {}),
            ),
            args,
        )
    )

    factors = sub.add_parser("factors", help="Factor regression")
    factors.add_argument("ticker")
    factors.add_argument("--start")
    factors.add_argument("--end")
    factors.add_argument("--factors", default="MKT,SMB,HML,RMW,CMA")
    factors.add_argument("--out")
    factors.set_defaults(
        func=lambda args: _emit(
            _client(args).factors(
                args.ticker,
                start=args.start,
                end=args.end,
                factors=[value.strip().upper() for value in args.factors.split(",") if value.strip()],
            ),
            args,
        )
    )

    mc = sub.add_parser("monte-carlo", help="GBM simulation")
    mc.add_argument("ticker")
    mc.add_argument("--simulations", type=int, default=2000)
    mc.add_argument("--horizon-days", type=int, default=252)
    mc.add_argument("--seed", type=int, default=42)
    mc.add_argument("--out")
    mc.set_defaults(
        func=lambda args: _emit(
            _client(args).monte_carlo(args.ticker, simulations=args.simulations, horizon_days=args.horizon_days, seed=args.seed), args
        )
    )

    option = sub.add_parser("option", help="Black-Scholes option price and Greeks")
    option.add_argument("--spot", type=float, default=100)
    option.add_argument("--strike", type=float, default=100)
    option.add_argument("--time-years", type=float, default=1)
    option.add_argument("--rate", type=float, default=0.04)
    option.add_argument("--volatility", type=float, default=0.2)
    option.add_argument("--dividend-yield", type=float, default=0.0)
    option.add_argument("--option-type", choices=["call", "put"], default="call")
    option.add_argument("--implied-price", type=float)
    option.add_argument("--out")
    option.set_defaults(
        func=lambda args: _emit(
            _client(args).option(
                spot=args.spot,
                strike=args.strike,
                time_years=args.time_years,
                rate=args.rate,
                volatility=args.volatility,
                dividend_yield=args.dividend_yield,
                option_type=args.option_type,
                implied_price=args.implied_price,
            ),
            args,
        )
    )

    ml = sub.add_parser("ml", help="Chronological ML experiment")
    ml.add_argument("ticker")
    ml.add_argument("--task", choices=["direction", "return"], default="direction")
    ml.add_argument("--test-fraction", type=float, default=0.3)
    ml.add_argument("--seed", type=int, default=42)
    ml.add_argument("--out")
    ml.set_defaults(
        func=lambda args: _emit(
            _client(args).ml(args.ticker, task=args.task, test_fraction=args.test_fraction, seed=args.seed), args
        )
    )

    macro = sub.add_parser("macro", help="Macro snapshot dashboard")
    macro.add_argument("--series", help="Comma-separated series IDs")
    macro.add_argument("--start")
    macro.add_argument("--end")
    macro.add_argument("--out")
    macro.set_defaults(
        func=lambda args: _emit(
            _client(args).macro_dashboard(
                series=[value.strip() for value in args.series.split(",")] if args.series else None,
                start=args.start,
                end=args.end,
            ),
            args,
        )
    )

    research = sub.add_parser("research", help="Reproducible research projects")
    research_sub = research.add_subparsers(dest="research_command", required=True)
    create = research_sub.add_parser("create", help="Create a project")
    create.add_argument("--name", required=True)
    create.add_argument("--hypothesis", required=True)
    create.add_argument("--description", default="")
    create.add_argument("--assumption", action="append", default=[])
    create.add_argument("--limitation", action="append", default=[])
    create.add_argument("--out")
    create.set_defaults(
        func=lambda args: _emit(
            _client(args).create_project(
                args.name,
                args.hypothesis,
                description=args.description,
                assumptions=args.assumption,
                limitations=args.limitation,
            ),
            args,
        )
    )
    list_projects = research_sub.add_parser("list", help="List projects")
    list_projects.add_argument("--out")
    list_projects.set_defaults(func=lambda args: _emit(_client(args).list_projects(), args))
    show = research_sub.add_parser("show", help="Show project and runs")
    show.add_argument("project_id")
    show.add_argument("--out")
    show.set_defaults(func=lambda args: _emit(_client(args).get_project(args.project_id), args))
    run = research_sub.add_parser("run", help="Run a structured method")
    run.add_argument("project_id")
    run.add_argument("--method", required=True, choices=["backtest", "volatility", "risk", "portfolio"])
    run.add_argument("--params", default="{}", help="JSON object of method parameters")
    run.add_argument("--out")
    run.set_defaults(
        func=lambda args: _emit(
            _client(args).run_project(args.project_id, args.method, **json.loads(args.params)), args
        )
    )
    export = research_sub.add_parser("export", help="Download a run artifact")
    export.add_argument("run_id")
    export.add_argument("--kind", choices=["csv", "report", "manifest"], default="report")
    export.add_argument("--out", required=True)
    export.set_defaults(
        func=lambda args: _print_path(_client(args).download_run(args.run_id, args.kind, args.out))
    )

    return parser


def _print_path(path: Path) -> int:
    print(str(path))
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except QuantLabError as exc:
        print(f"quantlab: {exc}", file=sys.stderr)
        return 1
    except (ValueError, json.JSONDecodeError) as exc:
        print(f"quantlab: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
