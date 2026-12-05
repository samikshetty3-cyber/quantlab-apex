"""SQLite-backed experiment store for the Research Studio.

The database lives under backend/var/ (gitignored). Full equity curves are
written to CSV beside the database; SQLite stores only metadata, parameters,
and summaries so list queries stay cheap.
"""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
VAR_DIR = Path(os.getenv("QUANTLAB_VAR_DIR", BASE_DIR / "var"))
if not VAR_DIR.is_absolute():
    VAR_DIR = (BASE_DIR / VAR_DIR).resolve()
DB_PATH = VAR_DIR / "quantlab.db"
RESULTS_DIR = VAR_DIR / "results"
RESEARCH_DIR = VAR_DIR / "research"
MAX_EXPERIMENTS = 2_000
MAX_PROJECTS = 500
MAX_RESEARCH_RUNS = 2_000


def _connect() -> sqlite3.Connection:
    VAR_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS research_projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                hypothesis TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                assumptions_json TEXT NOT NULL,
                limitations_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS research_runs (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                name TEXT NOT NULL,
                method TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                config_json TEXT NOT NULL,
                metrics_json TEXT NOT NULL,
                datasets_json TEXT NOT NULL,
                data_notice_json TEXT NOT NULL,
                summary_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS experiments (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                ticker TEXT NOT NULL,
                strategy TEXT NOT NULL,
                start_date TEXT,
                end_date TEXT,
                params_json TEXT NOT NULL,
                metrics_json TEXT NOT NULL,
                summary_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _new_id() -> str:
    return uuid.uuid4().hex[:12]


def save_experiment(
    *,
    name: str,
    notes: str,
    ticker: str,
    strategy: str,
    start_date: str | None,
    end_date: str | None,
    params: dict,
    payload: dict,
) -> str:
    init_db()
    experiment_id = _new_id()
    created_at = datetime.now(timezone.utc).isoformat()
    summary = {
        "strategy_label": payload.get("strategy_label"),
        "metrics": payload.get("metrics"),
        "yearly": payload.get("yearly"),
        "num_trades": payload.get("num_trades"),
        "turnover": payload.get("turnover"),
        "exposure": payload.get("exposure"),
        "cost_drag_annualized": payload.get("cost_drag_annualized"),
        "benchmark_ticker": payload.get("benchmark_ticker"),
        "dataset": payload.get("dataset"),
        "assumptions": payload.get("assumptions"),
        "data_notice": payload.get("data_notice"),
    }
    with _connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM experiments").fetchone()["n"]
        if count >= MAX_EXPERIMENTS:
            raise ValueError("Experiment store is full. Delete the SQLite database to reset.")
        conn.execute(
            "INSERT INTO experiments VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                experiment_id,
                name[:200],
                notes[:5000],
                ticker,
                strategy,
                start_date,
                end_date,
                json.dumps(params),
                json.dumps(payload.get("metrics") or {}),
                json.dumps(summary),
                created_at,
            ),
        )
        conn.commit()
    _write_results_csv(experiment_id, payload)
    return experiment_id


def _write_results_csv(experiment_id: str, payload: dict) -> Path:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    import csv

    path = RESULTS_DIR / f"{experiment_id}.csv"
    dates = payload["dates"]
    strat_eq = payload["equity"]["strategy"]
    bench_eq = payload["equity"]["benchmark"]
    positions = payload.get("position") or [0.0] * len(dates)
    dd = payload.get("drawdown", {}).get("strategy") or [0.0] * len(dates)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(
            ["date", "close", "strategy_equity", "benchmark_equity", "strategy_drawdown", "position"]
        )
        close = payload.get("close") or [None] * len(dates)
        for i, d in enumerate(dates):
            writer.writerow([d, close[i], strat_eq[i], bench_eq[i], dd[i], positions[i]])
    return path


def results_path(experiment_id: str) -> Path | None:
    path = RESULTS_DIR / f"{experiment_id}.csv"
    return path if path.exists() else None


def list_experiments() -> list[dict]:
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, name, ticker, strategy, start_date, end_date, created_at, summary_json "
            "FROM experiments ORDER BY created_at DESC"
        ).fetchall()
    out = []
    for row in rows:
        summary = json.loads(row["summary_json"])
        out.append(
            {
                "id": row["id"],
                "name": row["name"],
                "ticker": row["ticker"],
                "strategy": row["strategy"],
                "start_date": row["start_date"],
                "end_date": row["end_date"],
                "created_at": row["created_at"],
                "strategy_label": summary.get("strategy_label"),
                "metrics": summary.get("metrics"),
                "dataset": summary.get("dataset"),
            }
        )
    return out


def get_experiment(experiment_id: str) -> dict | None:
    init_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM experiments WHERE id = ?", (experiment_id,)).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "name": row["name"],
        "notes": row["notes"],
        "ticker": row["ticker"],
        "strategy": row["strategy"],
        "start_date": row["start_date"],
        "end_date": row["end_date"],
        "params": json.loads(row["params_json"]),
        "metrics": json.loads(row["metrics_json"]),
        "summary": json.loads(row["summary_json"]),
        "created_at": row["created_at"],
        "has_results_csv": results_path(row["id"]) is not None,
    }


def create_project(
    *,
    name: str,
    hypothesis: str,
    description: str = "",
    assumptions: list[str],
    limitations: list[str],
) -> dict:
    init_db()
    project_id = _new_id()
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM research_projects").fetchone()["n"]
        if count >= MAX_PROJECTS:
            raise ValueError("Project limit reached. Remove the SQLite database to reset the local store.")
        conn.execute(
            "INSERT INTO research_projects VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                project_id,
                name[:200],
                hypothesis[:4000],
                description[:5000],
                json.dumps(assumptions[:30]),
                json.dumps(limitations[:30]),
                now,
                now,
            ),
        )
        conn.commit()
    return get_project(project_id)  # type: ignore[return-value]


def _project_row(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "hypothesis": row["hypothesis"],
        "description": row["description"],
        "assumptions": json.loads(row["assumptions_json"]),
        "limitations": json.loads(row["limitations_json"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_projects() -> list[dict]:
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT p.*, (SELECT COUNT(*) FROM research_runs r WHERE r.project_id = p.id) AS run_count "
            "FROM research_projects p ORDER BY p.updated_at DESC"
        ).fetchall()
    return [{**_project_row(row), "run_count": int(row["run_count"])} for row in rows]


def get_project(project_id: str) -> dict | None:
    init_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM research_projects WHERE id = ?", (project_id,)).fetchone()
        if row is None:
            return None
        runs = conn.execute(
            "SELECT id, name, method, created_at, metrics_json, summary_json FROM research_runs "
            "WHERE project_id = ? ORDER BY created_at ASC",
            (project_id,),
        ).fetchall()
    project = _project_row(row)
    project["runs"] = [
        {
            "id": run["id"],
            "name": run["name"],
            "method": run["method"],
            "created_at": run["created_at"],
            "metrics": json.loads(run["metrics_json"]),
            "summary": json.loads(run["summary_json"]),
            "results_csv_url": f"/api/v1/research/runs/{run['id']}/results.csv",
            "report_url": f"/api/v1/research/runs/{run['id']}/report.md",
            "manifest_url": f"/api/v1/research/runs/{run['id']}/manifest.json",
        }
        for run in runs
    ]
    project["run_count"] = len(project["runs"])
    return project


def _research_paths(run_id: str) -> tuple[Path, Path]:
    RESEARCH_DIR.mkdir(parents=True, exist_ok=True)
    return RESEARCH_DIR / f"{run_id}.csv", RESEARCH_DIR / f"{run_id}.json"


def save_research_run(
    *,
    project_id: str,
    name: str,
    method: str,
    notes: str,
    config: dict,
    metrics: dict,
    datasets: list[dict],
    data_notice: dict,
    summary: dict,
    csv_content: str,
    payload: dict,
) -> dict:
    init_db()
    if get_project(project_id) is None:
        raise ValueError("Project not found.")
    run_id = _new_id()
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS n FROM research_runs").fetchone()["n"]
        if count >= MAX_RESEARCH_RUNS:
            raise ValueError("Research run limit reached. Remove the SQLite database to reset the local store.")
        conn.execute(
            "INSERT INTO research_runs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                run_id,
                project_id,
                name[:200],
                method,
                notes[:5000],
                json.dumps(config, default=str),
                json.dumps(metrics, default=str),
                json.dumps(datasets, default=str),
                json.dumps(data_notice, default=str),
                json.dumps(summary, default=str),
                now,
            ),
        )
        conn.execute("UPDATE research_projects SET updated_at = ? WHERE id = ?", (now, project_id))
        conn.commit()
    csv_path, json_path = _research_paths(run_id)
    csv_path.write_text(csv_content, encoding="utf-8")
    json_path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return get_research_run(run_id)  # type: ignore[return-value]


def get_research_run(run_id: str) -> dict | None:
    init_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM research_runs WHERE id = ?", (run_id,)).fetchone()
        project = None
        if row is not None:
            project = conn.execute("SELECT * FROM research_projects WHERE id = ?", (row["project_id"],)).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "project_id": row["project_id"],
        "project": _project_row(project) if project is not None else None,
        "name": row["name"],
        "method": row["method"],
        "notes": row["notes"],
        "config": json.loads(row["config_json"]),
        "metrics": json.loads(row["metrics_json"]),
        "datasets": json.loads(row["datasets_json"]),
        "data_notice": json.loads(row["data_notice_json"]),
        "summary": json.loads(row["summary_json"]),
        "created_at": row["created_at"],
        "results_csv_url": f"/api/v1/research/runs/{run_id}/results.csv",
        "report_url": f"/api/v1/research/runs/{run_id}/report.md",
        "manifest_url": f"/api/v1/research/runs/{run_id}/manifest.json",
    }


def research_results_path(run_id: str) -> Path | None:
    csv_path, _ = _research_paths(run_id)
    return csv_path if csv_path.exists() else None


def research_payload_path(run_id: str) -> Path | None:
    _, json_path = _research_paths(run_id)
    return json_path if json_path.exists() else None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def research_manifest(run: dict) -> dict:
    import platform
    from importlib import metadata as importlib_metadata

    csv_path, json_path = _research_paths(run["id"])
    packages = {}
    for package in ("numpy", "pandas", "scipy", "statsmodels", "scikit-learn", "arch", "fastapi"):
        try:
            packages[package] = importlib_metadata.version(package)
        except importlib_metadata.PackageNotFoundError:
            packages[package] = None
    return {
        "manifest_version": "1.0",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": {
            "id": run["project"]["id"],
            "name": run["project"]["name"],
            "hypothesis": run["project"]["hypothesis"],
            "assumptions": run["project"]["assumptions"],
            "limitations": run["project"]["limitations"],
        },
        "run": {
            "id": run["id"],
            "name": run["name"],
            "method": run["method"],
            "created_at": run["created_at"],
            "config": run["config"],
            "notes": run["notes"],
        },
        "datasets": run["datasets"],
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "packages": packages,
        },
        "randomness": "All supported methods are deterministic for a fixed dataset and configuration. No random seed is used.",
        "artifacts": {
            "results_csv": {
                "path": f"runs/{run['id']}.csv",
                "sha256": _sha256(csv_path) if csv_path.exists() else None,
            },
            "full_payload": {
                "path": f"runs/{run['id']}.json",
                "sha256": _sha256(json_path) if json_path.exists() else None,
            },
        },
        "reproduce": {
            "api": f"POST /api/v1/research/projects/{run['project_id']}/runs/{run['method']}",
            "body": {**run["config"], "name": run["name"], "notes": run["notes"]},
        },
        "disclaimer": "Research and education only. Not investment advice. Verify data provenance and method assumptions.",
    }


def research_report(run: dict) -> str:
    project = run["project"]
    method_titles = {
        "backtest": "Strategy backtest",
        "volatility": "Volatility analysis",
        "risk": "Risk analysis",
        "portfolio": "Portfolio optimization",
    }
    lines = [
        f"# Research report — {run['name']}",
        "",
        f"- Project: **{project['name']}** (`{project['id']}`)",
        f"- Run: `{run['id']}` ({method_titles.get(run['method'], run['method'])})",
        f"- Created (UTC): {run['created_at']}",
        "",
        "## Hypothesis",
        "",
        project["hypothesis"],
        "",
    ]
    if project.get("description"):
        lines += [project["description"], ""]
    lines += [
        "## Configuration",
        "",
        "| Parameter | Value |",
        "| --- | --- |",
    ]
    for key, value in run["config"].items():
        lines.append(f"| `{key}` | {value} |")
    lines += ["", "## Data provenance", ""]
    for dataset in run["datasets"]:
        lines.append(
            f"- `{dataset.get('ticker')}` — {dataset.get('name')}; source: {dataset.get('source')}; "
            f"synthetic: {'yes' if dataset.get('is_synthetic') else 'no'}; "
            f"coverage: {dataset.get('start')} to {dataset.get('end')}; "
            f"observations: {dataset.get('observations')}; fingerprint: `{dataset.get('fingerprint', 'n/a')}`"
        )
    notice = run.get("data_notice") or {}
    if notice:
        lines += ["", f"> {notice.get('disclaimer', '')}"]
    lines += ["", "## Results", "", "| Metric | Value |", "| --- | --- |"]
    for key, value in run["metrics"].items():
        if isinstance(value, (dict, list)):
            continue
        if isinstance(value, float):
            rendered = f"{value:.6f}"
        else:
            rendered = str(value)
        lines.append(f"| `{key}` | {rendered} |")
    lines += ["", "## Method", "", run["summary"].get("method", "See method documentation."), ""]
    for note in run["summary"].get("method_notes", []):
        lines.append(f"- {note}")
    lines += ["", "## Assumptions", ""]
    for item in project.get("assumptions") or []:
        lines.append(f"- {item}")
    lines += ["", "## Limitations", ""]
    for item in [*(project.get("limitations") or []), *run["summary"].get("limitations", [])]:
        lines.append(f"- {item}")
    lines += [
        "",
        "## Reproducibility",
        "",
        f"- Results CSV SHA-256 and package versions: `{run['manifest_url']}`",
        "- The run is deterministic given the stored dataset fingerprint and configuration.",
        "- Dataset revisions or uploads with different fingerprints will change results.",
        "",
        "## Reproduction",
        "",
        "```bash",
        f"curl -s -X POST http://127.0.0.1:8000{run['config'].get('_reproduce_path', '/api/v1/research')} \\",
        "  -H 'Content-Type: application/json' \\",
        f"  -d '{json.dumps({k: v for k, v in run['config'].items() if not k.startswith('_')})}'",
        "```",
        "",
        "---",
        "",
        "QuantLab is an open-source research and education platform. This report is not investment advice.",
    ]
    return "\n".join(lines) + "\n"


def methodology_report(experiment: dict) -> str:
    """Render a Markdown methodology report from a stored experiment record."""
    metrics = experiment.get("metrics") or {}
    summary = experiment.get("summary") or {}
    params = experiment.get("params") or {}
    dataset = summary.get("dataset") or {}
    data_notice = summary.get("data_notice") or {}
    lines = [
        f"# QuantLab methodology report — {experiment['name']}",
        "",
        f"- Experiment ID: `{experiment['id']}`",
        f"- Created (UTC): {experiment['created_at']}",
        f"- Instrument: `{experiment['ticker']}`",
        f"- Strategy: {summary.get('strategy_label') or experiment['strategy']} (`{experiment['strategy']}`)",
        f"- Sample: {experiment.get('start_date') or dataset.get('start')} to {experiment.get('end_date') or dataset.get('end')}"
        f" ({dataset.get('observations', 'n/a')} observations)",
        "",
        "## Data provenance",
        "",
        f"- Dataset: {data_notice.get('label', dataset.get('ticker', 'n/a'))}",
        f"- Source: {data_notice.get('source', 'n/a')}",
        f"- Synthetic: {'yes' if data_notice.get('is_synthetic') else 'no'}",
        f"- Disclaimer: {data_notice.get('disclaimer', 'n/a')}",
        "",
        "## Parameters",
        "",
        "| Parameter | Value |",
        "| --- | --- |",
    ]
    for key, value in params.items():
        lines.append(f"| `{key}` | {value} |")
    lines += [
        "",
        "## Method",
        "",
        "1. Daily simple returns are computed from close prices.",
        "2. The strategy signal is evaluated at each close and lagged one bar before it earns returns, preventing look-ahead bias.",
        "3. Positions are long-only in {0, 1}; turnover of |Δposition| pays `cost_bps` per unit notional.",
        "4. Net returns compound into the equity curve; performance statistics use 252 trading days per year.",
        "5. Buy-and-hold is the costless benchmark of the same instrument unless otherwise specified.",
        "",
        "## Results",
        "",
        "| Metric | Value |",
        "| --- | --- |",
    ]
    percent_metrics = {
        "total_return",
        "annualized_return",
        "annualized_volatility",
        "max_drawdown",
        "daily_win_rate",
        "best_day",
        "worst_day",
        "var_95",
        "var_99",
        "cvar_95",
        "cvar_99",
    }
    for key, value in metrics.items():
        if isinstance(value, dict):
            continue
        if value is None:
            rendered = "n/a"
        elif key in percent_metrics:
            rendered = f"{float(value) * 100:.4f}%"
        elif isinstance(value, float):
            rendered = f"{value:.4f}"
        else:
            rendered = str(value)
        lines.append(f"| `{key}` | {rendered} |")
    benchmark = metrics.get("benchmark")
    if isinstance(benchmark, dict):
        lines += [
            "",
            "## Benchmark comparison",
            "",
            "| Metric | Strategy | Benchmark |",
            "| --- | --- | --- |",
            f"| Total return | {(metrics.get('total_return') or 0) * 100:.4f}% | "
            f"{(benchmark.get('total_return') or 0) * 100:.4f}% |",
            f"| Annualized return | {(metrics.get('annualized_return') or 0) * 100:.4f}% | "
            f"{(benchmark.get('annualized_return') or 0) * 100:.4f}% |",
            f"| Annualized volatility | {(metrics.get('annualized_volatility') or 0) * 100:.4f}% | "
            f"{(benchmark.get('annualized_volatility') or 0) * 100:.4f}% |",
            f"| Sharpe ratio | {metrics.get('sharpe_ratio', 0):.4f} | {benchmark.get('sharpe_ratio', 0):.4f} |",
            f"| Maximum drawdown | {(metrics.get('max_drawdown') or 0) * 100:.4f}% | "
            f"{(benchmark.get('max_drawdown') or 0) * 100:.4f}% |",
        ]
    lines += [
        "",
        "## Limitations",
        "",
    ]
    for item in summary.get("assumptions") or []:
        lines.append(f"- {item}")
    lines += [
        "- Results are in-sample and were not validated out-of-sample.",
        "- No taxes, dividends, borrow costs, market impact, or slippage beyond the flat cost assumption.",
        "- Synthetic demonstration data cannot support conclusions about real securities.",
        "",
        "## Reproduce",
        "",
        "```bash",
        f"curl -s -X POST http://127.0.0.1:8000/api/v1/backtest/run \\",
        f"  -H 'Content-Type: application/json' \\",
        f"  -d '{json.dumps({'ticker': experiment['ticker'], 'strategy': experiment['strategy'], **{k: v for k, v in params.items() if k != 'strategy'}})}'",
        "```",
        "",
        f"Results CSV: `backend/var/results/{experiment['id']}.csv`",
        "",
        "---",
        "",
        "QuantLab is a research and education tool. Nothing here is investment advice.",
    ]
    return "\n".join(lines) + "\n"
