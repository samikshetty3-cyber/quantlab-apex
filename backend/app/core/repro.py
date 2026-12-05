"""Reproducibility bundles and their verification.

A bundle is a zip archive with a declared schema, checksummed artifacts, a
methodology note, and a runbook. Verification is intentionally strict and
mechanical: it proves that the files in the archive are the files the manifest
describes, not that the research is correct.

The scorecard below measures *completeness of documentation*, never scientific
credibility. A bundle can score 10/10 and still describe a flawed study.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import datetime, timezone

from .. import store

BUNDLE_SCHEMA = "1.0"
MANIFEST_NAME = "manifest.json"
CHECKSUM_NAME = "CHECKSUMS.sha256"

SCORECARD_CRITERIA = [
    ("research_question", "Project records a testable hypothesis"),
    ("assumptions", "Project states its assumptions"),
    ("limitations", "Project states its limitations"),
    ("dataset_provenance", "Every dataset records source and fingerprint"),
    ("configuration", "Run configuration is stored"),
    ("method", "Mathematical method is recorded"),
    ("randomness", "Randomness or determinism is documented"),
    ("environment", "Python and package versions are captured"),
    ("checksums", "Artifacts are checksummed"),
    ("rerun_instructions", "A rerun procedure is included"),
]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _zip_write(archive: zipfile.ZipFile, path: str, data: bytes) -> None:
    info = zipfile.ZipInfo(path, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    archive.writestr(info, data)


def _scorecard(project: dict, runs: list[dict], manifest: dict) -> dict:
    datasets_complete = True
    for run in runs:
        for dataset in run.get("datasets") or []:
            if not dataset.get("source") or not dataset.get("fingerprint"):
                datasets_complete = False
    checks = {
        "research_question": bool(project.get("hypothesis", "").strip()),
        "assumptions": bool(project.get("assumptions")),
        "limitations": bool(project.get("limitations")),
        "dataset_provenance": datasets_complete and bool(runs),
        "configuration": all(bool(run.get("config")) for run in runs) if runs else False,
        "method": all(bool(run.get("method")) for run in runs) if runs else False,
        "randomness": any(bool(run.get("config")) for run in runs),
        "environment": bool(manifest.get("environment", {}).get("python")),
        "checksums": True,
        "rerun_instructions": True,
    }
    rows = [
        {"criterion": key, "label": label, "passed": bool(checks.get(key))}
        for key, label in SCORECARD_CRITERIA
    ]
    passed = sum(1 for row in rows if row["passed"])
    return {
        "rows": rows,
        "passed": passed,
        "total": len(rows),
        "statement": (
            "This scorecard measures documentation completeness only. It is not a measure of "
            "scientific validity, correctness, or credibility."
        ),
    }


def build_bundle(project: dict, runs: list[dict]) -> bytes:
    """Return a zip archive for one project and its stored runs."""
    environment = {
        "python": __import__("platform").python_version(),
        "platform": __import__("platform").platform(),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
    run_entries = []
    files: dict[str, bytes] = {}
    for run in runs:
        prefix = f"runs/{run['id']}"
        report = store.research_report(run).encode("utf-8")
        payload_path = store.research_payload_path(run["id"])
        results_path = store.research_results_path(run["id"])
        artifacts = [{"path": f"{prefix}-report.md", "sha256": _sha256(report), "bytes": len(report)}]
        files[f"{prefix}-report.md"] = report
        if results_path is not None:
            csv_bytes = results_path.read_bytes()
            files[f"{prefix}.csv"] = csv_bytes
            artifacts.append({"path": f"{prefix}.csv", "sha256": _sha256(csv_bytes), "bytes": len(csv_bytes)})
        if payload_path is not None:
            payload_bytes = payload_path.read_bytes()
            files[f"{prefix}-results.json"] = payload_bytes
            artifacts.append(
                {"path": f"{prefix}-results.json", "sha256": _sha256(payload_bytes), "bytes": len(payload_bytes)}
            )
        run_manifest_bytes = json.dumps(store.research_manifest(run), indent=2, default=str).encode("utf-8")
        files[f"{prefix}-manifest.json"] = run_manifest_bytes
        artifacts.append(
            {
                "path": f"{prefix}-manifest.json",
                "sha256": _sha256(run_manifest_bytes),
                "bytes": len(run_manifest_bytes),
            }
        )
        run_entries.append(
            {
                "id": run["id"],
                "name": run["name"],
                "method": run["method"],
                "created_at": run["created_at"],
                "config": run.get("config"),
                "metrics": run.get("metrics"),
                "summary": run.get("summary"),
                "datasets": run.get("datasets"),
                "data_notice": run.get("data_notice"),
                "artifacts": artifacts,
            }
        )

    manifest = {
        "schema_version": BUNDLE_SCHEMA,
        "created_at": environment["generated_at"],
        "software": {"name": "QuantLab", "version": "0.2.0", "license": "Apache-2.0"},
        "project": {
            "id": project["id"],
            "name": project["name"],
            "hypothesis": project["hypothesis"],
            "description": project.get("description", ""),
            "assumptions": project.get("assumptions", []),
            "limitations": project.get("limitations", []),
        },
        "runs": run_entries,
        "environment": environment,
        "randomness": (
            "Structured research methods in this bundle are deterministic given the stored dataset "
            "fingerprint and configuration. No random seed is used by backtest, volatility, risk, or "
            "portfolio runs."
        ),
        "data_policy": (
            "The bundle contains derived results and fingerprints, not redistributed third-party data. "
            "Re-run against your own licensed copy of any source dataset."
        ),
        "disclaimer": "Research and education only. Not investment advice.",
    }
    manifest["scorecard"] = _scorecard(project, runs, manifest)

    files[MANIFEST_NAME] = json.dumps(manifest, indent=2, default=str).encode("utf-8")
    files["project.json"] = json.dumps(project, indent=2, default=str).encode("utf-8")
    files["README.md"] = (
        f"# {project['name']}\n\n{project['hypothesis']}\n\n"
        "This archive was generated by QuantLab and contains a machine-readable manifest, "
        "SHA-256 checksums, a methodology note, a runbook, and per-run results.\n\n"
        "Verify it with `python scripts/verify_bundle.py <this file>`.\n\n"
        "Research and education only. Not investment advice.\n"
    ).encode("utf-8")
    files["METHODOLOGY.md"] = _methodology(project, runs).encode("utf-8")
    files["RUNBOOK.md"] = _runbook(project).encode("utf-8")
    checksums = "".join(f"{_sha256(payload)}  {name}\n" for name, payload in sorted(files.items()))
    files[CHECKSUM_NAME] = checksums.encode("utf-8")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, payload in files.items():
            _zip_write(archive, name, payload)
    return buffer.getvalue()


def _methodology(project: dict, runs: list[dict]) -> str:
    lines = [
        f"# {project['name']}",
        "",
        "## Hypothesis",
        "",
        project["hypothesis"],
        "",
    ]
    if project.get("description"):
        lines += [project["description"], ""]
    lines += ["## Runs", ""]
    for run in runs:
        headline = (run.get("summary") or {}).get("headline") or {}
        lines += [f"### {run['name']} (`{run['method']}`)", ""]
        lines.append(f"- Run id: `{run['id']}`")
        lines.append(f"- Created (UTC): {run['created_at']}")
        if headline:
            rendered = ", ".join(f"{key}={value}" for key, value in headline.items() if not isinstance(value, (dict, list)))
            lines.append(f"- Headline metrics: {rendered}")
        lines.append(f"- Configuration: `{json.dumps(run.get('config'), default=str)}`")
        datasets = run.get("datasets") or []
        if datasets:
            lines += ["", "| Dataset | Source | Synthetic | Coverage | Observations | Fingerprint |", "| --- | --- | --- | --- | --- | --- |"]
            for dataset in datasets:
                lines.append(
                    f"| `{dataset.get('ticker')}` | {dataset.get('source')} | "
                    f"{'yes' if dataset.get('is_synthetic') else 'no'} | {dataset.get('start')} → {dataset.get('end')} | "
                    f"{dataset.get('observations')} | `{str(dataset.get('fingerprint'))[:16]}…` |"
                )
        lines += ["", f"Method notes: {'; '.join((run.get('summary') or {}).get('method_notes') or []) or 'see report'}", ""]
    lines += ["## Assumptions", ""] + [f"- {item}" for item in project.get("assumptions", [])]
    lines += ["", "## Limitations", ""] + [f"- {item}" for item in project.get("limitations", [])]
    lines += [
        "",
        "## Interpretation limits",
        "",
        "- Results are conditional on the stored configuration and dataset fingerprint.",
        "- Determinism does not imply validity: the same numbers can be reproduced from a flawed design.",
        "- Bundled `QLX-*` datasets are synthetic and cannot support claims about real securities.",
        "",
    ]
    return "\n".join(lines)


def _runbook(project: dict) -> str:
    return "\n".join(
        [
            f"# Reproducing `{project['name']}`",
            "",
            "1. Start the API: `cd backend && ../.venv/bin/python -m uvicorn app.main:app --port 8000`.",
            "2. Verify the archive before trusting it:",
            "",
            "```bash",
            f"python scripts/verify_bundle.py quantlab-project-{project['id']}.zip",
            "```",
            "",
            "3. Re-run each stored run using the configuration in `manifest.json`:",
            "",
            "```bash",
            "curl -s -X POST http://127.0.0.1:8000/api/v1/research/projects/"
            f"{project['id']}/runs/{project['runs'][0]['method'] if project.get('runs') else 'backtest'} \\",
            "  -H 'Content-Type: application/json' \\",
            "  -d @configuration.json",
            "```",
            "",
            "4. Compare the regenerated `runs/<id>.csv` against `CHECKSUMS.sha256`.",
            "",
            "If a checksum differs, either the stored artifact was modified or the dataset changed.",
            "Dataset revisions are the common cause: the fingerprint in the manifest will not match.",
            "",
        ]
    )


def verify_bytes(payload: bytes) -> dict:
    """Check a bundle's structure and every declared checksum."""
    errors: list[str] = []
    warnings: list[str] = []
    checked = 0
    manifest: dict | None = None
    try:
        archive = zipfile.ZipFile(io.BytesIO(payload))
    except zipfile.BadZipFile:
        return {
            "valid": False,
            "errors": ["Archive is not a readable zip file."],
            "warnings": [],
            "files_checked": 0,
            "manifest": None,
        }
    names = set(archive.namelist())
    for required in (MANIFEST_NAME, CHECKSUM_NAME):
        if required not in names:
            errors.append(f"Missing required file: {required}.")
    if MANIFEST_NAME in names:
        try:
            manifest = json.loads(archive.read(MANIFEST_NAME).decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            errors.append("manifest.json is not valid UTF-8 JSON.")
        else:
            if manifest.get("schema_version") != BUNDLE_SCHEMA:
                errors.append(f"Unsupported manifest schema: {manifest.get('schema_version')!r}.")
            for key in ("project", "runs", "environment"):
                if key not in manifest:
                    errors.append(f"Manifest is missing '{key}'.")
    if CHECKSUM_NAME in names:
        lines = archive.read(CHECKSUM_NAME).decode("utf-8").splitlines()
        if not lines:
            errors.append("CHECKSUMS.sha256 is empty.")
        for line in lines:
            parts = line.split("  ", 1)
            if len(parts) != 2:
                errors.append(f"Malformed checksum line: {line!r}.")
                continue
            digest, path = parts
            if path not in names:
                errors.append(f"Checksum references a missing file: {path}.")
                continue
            actual = _sha256(archive.read(path))
            checked += 1
            if actual != digest:
                errors.append(f"Checksum mismatch for {path}.")
    if manifest:
        for run in manifest.get("runs") or []:
            for artifact in run.get("artifacts") or []:
                path = artifact.get("path")
                if path not in names:
                    errors.append(f"Manifest artifact missing from archive: {path}.")
                elif _sha256(archive.read(path)) != artifact.get("sha256"):
                    errors.append(f"Manifest artifact checksum mismatch: {path}.")
        if not manifest.get("runs"):
            warnings.append("Bundle contains no runs; only project metadata was archived.")
        scorecard = manifest.get("scorecard") or {}
        if scorecard.get("passed", 0) < scorecard.get("total", 0):
            warnings.append(
                f"Documentation scorecard is {scorecard.get('passed')}/{scorecard.get('total')}; see manifest.json."
            )
    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "files_checked": checked,
        "manifest": manifest,
        "scorecard": (manifest or {}).get("scorecard"),
    }


def verify_path(path: str) -> dict:
    with open(path, "rb") as handle:
        return verify_bytes(handle.read())

