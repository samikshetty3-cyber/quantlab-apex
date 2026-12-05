"""Research Studio: persisted, reproducible experiments and exports."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from ... import store
from ...core import backtest as engine
from ...core import repro
from ...core import research_engine
from ...schemas import (
    ExperimentRequest,
    ProjectBacktestRequest,
    ProjectCreateRequest,
    ProjectPortfolioRequest,
    ProjectRiskRequest,
    ProjectVolatilityRequest,
)

router = APIRouter(tags=["research"], prefix="/research")


def _require_project(project_id: str) -> dict:
    project = store.get_project(project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Research project not found.")
    return project


def _persist(project_id: str, name: str, notes: str, result: dict) -> dict:
    _require_project(project_id)
    result = research_engine.attach_reproduce_path(result, project_id)
    record = store.save_research_run(
        project_id=project_id,
        name=name,
        method=result["method"],
        notes=notes,
        config=result["config"],
        metrics=result["metrics"],
        datasets=result["datasets"],
        data_notice=result["data_notice"],
        summary=result["summary"],
        csv_content=result["csv_content"],
        payload=result["payload"],
    )
    return record


@router.post("/projects", status_code=201, summary="Create a research project with an explicit hypothesis")
def create_project(request: ProjectCreateRequest) -> dict:
    return store.create_project(
        name=request.name,
        hypothesis=request.hypothesis,
        description=request.description,
        assumptions=request.assumptions,
        limitations=request.limitations,
    )


@router.get("/projects", summary="List research projects")
def list_projects() -> dict:
    return {"projects": store.list_projects()}


@router.get("/projects/{project_id}", summary="Project detail with runs")
def get_project(project_id: str) -> dict:
    return _require_project(project_id)


@router.post("/projects/{project_id}/runs/backtest", status_code=201, summary="Run a backtest inside a project")
def project_backtest(project_id: str, request: ProjectBacktestRequest) -> dict:
    result = research_engine.run_backtest(request)
    return _persist(project_id, request.name, request.notes, result)


@router.post("/projects/{project_id}/runs/volatility", status_code=201, summary="Run volatility analysis inside a project")
def project_volatility(project_id: str, request: ProjectVolatilityRequest) -> dict:
    result = research_engine.run_volatility(request)
    return _persist(project_id, request.name, request.notes, result)


@router.post("/projects/{project_id}/runs/risk", status_code=201, summary="Run risk analysis inside a project")
def project_risk(project_id: str, request: ProjectRiskRequest) -> dict:
    result = research_engine.run_risk(request)
    return _persist(project_id, request.name, request.notes, result)


@router.post("/projects/{project_id}/runs/portfolio", status_code=201, summary="Run portfolio optimization inside a project")
def project_portfolio(project_id: str, request: ProjectPortfolioRequest) -> dict:
    result = research_engine.run_portfolio(request)
    return _persist(project_id, request.name, request.notes, result)


@router.get("/runs/{run_id}", summary="Research run detail")
def get_run(run_id: str) -> dict:
    record = store.get_research_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    return record


@router.get("/runs/{run_id}/results.csv", summary="Download run results CSV")
def run_csv(run_id: str) -> FileResponse:
    if store.get_research_run(run_id) is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    path = store.research_results_path(run_id)
    if path is None:
        raise HTTPException(status_code=404, detail="Results artifact is unavailable.")
    return FileResponse(path, media_type="text/csv", filename=f"quantlab-{run_id}.csv")


@router.get("/runs/{run_id}/report.md", summary="Download generated research report")
def run_report(run_id: str) -> PlainTextResponse:
    record = store.get_research_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    return PlainTextResponse(
        store.research_report(record),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="quantlab-{run_id}-report.md"'},
    )


@router.get("/runs/{run_id}/manifest.json", summary="Reproducibility manifest")
def run_manifest(run_id: str) -> JSONResponse:
    record = store.get_research_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Research run not found.")
    return JSONResponse(
        store.research_manifest(record),
        headers={"Content-Disposition": f'attachment; filename="quantlab-{run_id}-manifest.json"'},
    )


@router.get("/projects/{project_id}/bundle.zip", summary="Reproducibility bundle with manifest, checksums, and runbook")
def project_bundle(project_id: str) -> Response:
    project = _require_project(project_id)
    records = [record for run in project["runs"] if (record := store.get_research_run(run["id"])) is not None]
    bundle = repro.build_bundle(project, records)
    return Response(
        content=bundle,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="quantlab-project-{project_id}.zip"'},
    )


@router.get("/projects/{project_id}/bundle-manifest.json", summary="Inspect the bundle manifest without downloading the archive")
def project_bundle_manifest(project_id: str) -> JSONResponse:
    project = _require_project(project_id)
    records = [record for run in project["runs"] if (record := store.get_research_run(run["id"])) is not None]
    bundle = repro.build_bundle(project, records)
    result = repro.verify_bytes(bundle)
    return JSONResponse({"manifest": result["manifest"], "verification": {k: result[k] for k in ("valid", "errors", "warnings", "files_checked")}})


@router.get("/compare", summary="Compare saved research runs")
def compare_runs(run_ids: str = Query(..., description="Comma-separated run IDs, max 20")) -> dict:
    ids = [value.strip() for value in run_ids.split(",") if value.strip()]
    if not ids or len(ids) > 20:
        raise HTTPException(status_code=422, detail="Provide 1 to 20 run IDs.")
    rows = []
    for run_id in ids:
        record = store.get_research_run(run_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Research run {run_id} not found.")
        rows.append(
            {
                "id": record["id"],
                "name": record["name"],
                "method": record["method"],
                "project": record["project"]["name"] if record["project"] else None,
                "created_at": record["created_at"],
                "metrics": record["metrics"],
                "headline": record["summary"].get("headline"),
            }
        )
    return {
        "runs": rows,
        "warning": "Runs may use different samples and methods; compare only like-for-like metrics.",
    }


@router.get("/methods", summary="Supported structured research methods")
def research_methods() -> dict:
    return {
        "methods": [
            {"id": "backtest", "label": "Strategy backtest", "supports": "single asset, four strategies, costs"},
            {"id": "volatility", "label": "Volatility analysis", "supports": "rolling windows, EWMA, GARCH family"},
            {"id": "risk", "label": "Risk analysis", "supports": "tail risk, stress episodes, rolling correlation"},
            {"id": "portfolio", "label": "Portfolio optimization", "supports": "five allocations, shrinkage, weight caps"},
        ],
        "note": "Only structured parameters are accepted; no user code is executed.",
    }


@router.post("/experiments", status_code=201, summary="Run and persist a reproducible backtest experiment")
def create_experiment(request: ExperimentRequest) -> dict:
    cfg = engine.BacktestConfig(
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
    result = engine.run_backtest(
        request.ticker,
        start=request.start,
        end=request.end,
        cfg=cfg,
        benchmark=request.benchmark,
    )
    experiment_id = store.save_experiment(
        name=request.name,
        notes=request.notes,
        ticker=request.ticker,
        strategy=request.strategy,
        start_date=str(request.start) if request.start else result.payload["dataset"]["start"],
        end_date=str(request.end) if request.end else result.payload["dataset"]["end"],
        params={"strategy": request.strategy, **cfg.params()},
        payload=result.payload,
    )
    return {
        "id": experiment_id,
        "name": request.name,
        "metrics": result.payload["metrics"],
        "created_at": store.get_experiment(experiment_id)["created_at"],
        "results_csv_url": f"/api/v1/research/experiments/{experiment_id}/results.csv",
        "report_url": f"/api/v1/research/experiments/{experiment_id}/report.md",
    }


@router.get("/experiments", summary="List saved experiments")
def list_experiments() -> dict:
    return {"experiments": store.list_experiments()}


@router.get("/experiments/{experiment_id}", summary="Experiment detail")
def get_experiment(experiment_id: str) -> dict:
    record = store.get_experiment(experiment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Experiment not found.")
    record["results_csv_url"] = f"/api/v1/research/experiments/{experiment_id}/results.csv"
    record["report_url"] = f"/api/v1/research/experiments/{experiment_id}/report.md"
    return record


@router.get("/experiments/{experiment_id}/results.csv", summary="Download experiment equity results")
def download_results(experiment_id: str) -> FileResponse:
    record = store.get_experiment(experiment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Experiment not found.")
    path = store.results_path(experiment_id)
    if path is None:
        raise HTTPException(status_code=404, detail="Results file is unavailable.")
    return FileResponse(
        path,
        media_type="text/csv",
        filename=f"quantlab-{experiment_id}.csv",
    )


@router.get("/experiments/{experiment_id}/report.md", summary="Download methodology report")
def download_report(experiment_id: str) -> PlainTextResponse:
    record = store.get_experiment(experiment_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Experiment not found.")
    return PlainTextResponse(
        store.methodology_report(record),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="quantlab-{experiment_id}-report.md"'},
    )
