"""Dependency-free Python client for the QuantLab research API.

The SDK performs no quantitative calculations itself. It sends validated
parameters to a running QuantLab backend and returns the parsed JSON response,
so results and provenance stay identical to the web terminal.
"""

from __future__ import annotations

import json
import mimetypes
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Mapping, Sequence

from .errors import QuantLabAPIError, QuantLabConnectionError, QuantLabValidationError

JSON = dict[str, Any]
Params = Mapping[str, Any]


class QuantLabClient:
    """Client for a QuantLab FastAPI backend.

    Args:
        base_url: API origin, e.g. ``http://127.0.0.1:8000``.
        timeout: Per-request timeout in seconds. Analytical requests can take a
            few seconds; raise this for large ML or bootstrap runs.
        headers: Optional extra HTTP headers (not needed for local use).
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        *,
        timeout: float = 120.0,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        if not base_url.startswith(("http://", "https://")):
            raise ValueError("base_url must start with http:// or https://")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.headers = {"Accept": "application/json", "User-Agent": "quantlab-sdk/0.2.0", **dict(headers or {})}

    # ------------------------------------------------------------------ core
    def _request(self, method: str, path: str, *, body: JSON | None = None, params: Params | None = None) -> JSON:
        url = f"{self.base_url}{path}"
        if params:
            query = urllib.parse.urlencode({key: value for key, value in params.items() if value is not None}, doseq=True)
            url = f"{url}?{query}"
        data = None
        headers = dict(self.headers)
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                raw = response.read()
                if not raw:
                    return {}
                return json.loads(raw.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            payload: object | None
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                payload = raw.decode("utf-8", errors="replace")
            detail = payload.get("detail") if isinstance(payload, dict) else payload
            message = detail if isinstance(detail, str) else f"HTTP {exc.code}: {detail}"
            error_cls = QuantLabValidationError if exc.code == 422 else QuantLabAPIError
            raise error_cls(str(message), status=exc.code, payload=payload) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise QuantLabConnectionError(
                f"Could not reach QuantLab at {self.base_url}. Start the backend and check the URL. ({exc})"
            ) from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise QuantLabConnectionError("QuantLab returned a non-JSON response.") from exc

    def _upload(self, path: Path) -> JSON:
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(path)
        boundary = f"----quantlab{uuid.uuid4().hex}"
        content_type = mimetypes.guess_type(path.name)[0] or "text/csv"
        body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode("utf-8") + path.read_bytes() + f"\r\n--{boundary}--\r\n".encode("utf-8")
        headers = {**self.headers, "Content-Type": f"multipart/form-data; boundary={boundary}"}
        request = urllib.request.Request(f"{self.base_url}/api/v1/datasets/upload", data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read()
            try:
                payload = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                payload = raw.decode("utf-8", errors="replace")
            raise QuantLabValidationError(str(payload), status=exc.code, payload=payload) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise QuantLabConnectionError(f"Upload failed: {exc}") from exc

    def download(self, path: str, destination: str | Path) -> Path:
        """Download a server artifact (CSV, report, manifest, or bundle)."""
        url = path if path.startswith("http") else f"{self.base_url}{path}"
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=self.headers), timeout=self.timeout) as response:
                destination.write_bytes(response.read())
        except urllib.error.HTTPError as exc:
            raise QuantLabAPIError(f"Download failed with HTTP {exc.code}.", status=exc.code) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise QuantLabConnectionError(f"Download failed: {exc}") from exc
        return destination

    # ------------------------------------------------------------- system/data
    def health(self) -> JSON:
        """Service readiness and dataset provenance."""
        return self._request("GET", "/api/v1/health")

    def metadata(self) -> JSON:
        """Modules, version, conventions, and limitations."""
        return self._request("GET", "/api/v1/meta")

    def datasets(self) -> JSON:
        """List bundled and uploaded datasets."""
        return self._request("GET", "/api/v1/market/assets")

    def dataset(self, ticker: str) -> JSON:
        """Metadata for one dataset."""
        return self._request("GET", f"/api/v1/datasets/{ticker.upper()}")

    def quality(self, ticker: str) -> JSON:
        """Coverage, missing values, fingerprints, and quality warnings."""
        return self._request("GET", f"/api/v1/datasets/{ticker.upper()}/quality")

    def prices(self, ticker: str, *, start: str | None = None, end: str | None = None) -> JSON:
        """Historical closes, benchmark, summary metrics, and yearly returns."""
        return self._request("GET", "/api/v1/market/prices", params={"ticker": ticker.upper(), "start": start, "end": end})

    def compare(self, tickers: Sequence[str], *, start: str | None = None, end: str | None = None) -> JSON:
        """Cross-sectional performance comparison."""
        return self._request(
            "GET", "/api/v1/market/compare", params={"tickers": ",".join(t.upper() for t in tickers), "start": start, "end": end}
        )

    def upload_dataset(self, path: str | Path) -> JSON:
        """Validate and store a single-series CSV (date, close[, OHLCV])."""
        return self._upload(Path(path))

    def macro_status(self) -> JSON:
        """Macro snapshot provenance and availability."""
        return self._request("GET", "/api/v1/macro/status")

    def macro_dashboard(self, *, series: Sequence[str] | None = None, start: str | None = None, end: str | None = None) -> JSON:
        """Macro series, correlation, yield curve, and NBER recessions."""
        return self._request(
            "GET",
            "/api/v1/macro/dashboard",
            params={"series": ",".join(series) if series else None, "start": start, "end": end},
        )

    def macro_series(self, series_id: str, *, start: str | None = None, end: str | None = None, transform: str = "level") -> JSON:
        """One macro series transformed to level, change, or year-over-year."""
        return self._request(
            "GET", f"/api/v1/macro/series/{series_id.upper()}", params={"start": start, "end": end, "transform": transform}
        )

    # ------------------------------------------------------------- analytics
    def backtest(self, ticker: str, *, strategy: str = "ma_crossover", start: str | None = None, end: str | None = None, **params: Any) -> JSON:
        """Run a long-only single-asset backtest. Signals are lagged one bar."""
        body = {"ticker": ticker.upper(), "strategy": strategy, "start": start, "end": end, **params}
        return self._request("POST", "/api/v1/backtest/run", body=body)

    def strategies(self) -> JSON:
        """Backtest strategy catalogue."""
        return self._request("GET", "/api/v1/backtest/strategies")

    def walk_forward(self, ticker: str, *, strategy: str = "ma_crossover", start: str | None = None, end: str | None = None, **params: Any) -> JSON:
        """Rolling walk-forward selection with purging and embargo."""
        return self._request(
            "POST", "/api/v1/backtest/walk-forward", body={"ticker": ticker.upper(), "strategy": strategy, "start": start, "end": end, **params}
        )

    def diagnostics(self, ticker: str, *, strategy: str = "ma_crossover", start: str | None = None, end: str | None = None, **params: Any) -> JSON:
        """Sensitivity grid, block bootstrap, and deflated Sharpe."""
        return self._request(
            "POST", "/api/v1/backtest/diagnostics", body={"ticker": ticker.upper(), "strategy": strategy, "start": start, "end": end, **params}
        )

    def multi_asset(self, tickers: Sequence[str], *, mode: str = "equal", start: str | None = None, end: str | None = None, **params: Any) -> JSON:
        """Multi-asset simulation with rebalancing, cash, costs, and slippage."""
        return self._request(
            "POST", "/api/v1/backtest/multi-asset", body={"tickers": [t.upper() for t in tickers], "mode": mode, "start": start, "end": end, **params}
        )

    def volatility(self, ticker: str, *, start: str | None = None, end: str | None = None, windows: Sequence[int] = (21, 63), **params: Any) -> JSON:
        """Volatility estimators, regimes, autocorrelation, GARCH family, and forecast scoring."""
        return self._request(
            "POST",
            "/api/v1/volatility/analyze",
            body={"ticker": ticker.upper(), "start": start, "end": end, "windows": list(windows), **params},
        )

    def risk(self, ticker: str, *, benchmark: str | None = None, start: str | None = None, end: str | None = None, **params: Any) -> JSON:
        """Tail risk, stress episodes, scenarios, beta/alpha, and correlations."""
        return self._request(
            "POST",
            "/api/v1/risk/analyze",
            body={"ticker": ticker.upper(), "benchmark": benchmark.upper() if benchmark else None, "start": start, "end": end, **params},
        )

    def portfolio(self, tickers: Sequence[str], *, start: str | None = None, end: str | None = None, **params: Any) -> JSON:
        """Mean-variance, risk parity, max diversification, shrinkage, and OOS evaluation."""
        return self._request(
            "POST", "/api/v1/portfolio/optimize", body={"tickers": [t.upper() for t in tickers], "start": start, "end": end, **params}
        )

    def factors(self, ticker: str, *, start: str | None = None, end: str | None = None, **params: Any) -> JSON:
        """Factor regression with HAC errors, diagnostics, and model comparison."""
        return self._request(
            "POST", "/api/v1/factors/regress", body={"ticker": ticker.upper(), "start": start, "end": end, **params}
        )

    def monte_carlo(self, ticker: str, *, simulations: int = 2000, horizon_days: int = 252, seed: int = 42, **params: Any) -> JSON:
        """Seeded geometric Brownian motion simulation."""
        return self._request(
            "POST",
            "/api/v1/montecarlo/simulate",
            body={"ticker": ticker.upper(), "simulations": simulations, "horizon_days": horizon_days, "seed": seed, **params},
        )

    def advanced_monte_carlo(self, tickers: Sequence[str], *, method: str = "historical", simulations: int = 2000, seed: int = 42, **params: Any) -> JSON:
        """Historical/block bootstrap or correlated GBM with convergence diagnostics."""
        return self._request(
            "POST",
            "/api/v1/montecarlo/advanced",
            body={"tickers": [t.upper() for t in tickers], "method": method, "simulations": simulations, "seed": seed, **params},
        )

    def option(self, *, spot: float = 100, strike: float = 100, time_years: float = 1, rate: float = 0.04, volatility: float = 0.2, **params: Any) -> JSON:
        """Black-Scholes price, Greeks, parity check, and optional implied volatility."""
        return self._request(
            "POST",
            "/api/v1/options/black-scholes",
            body={"spot": spot, "strike": strike, "time_years": time_years, "rate": rate, "volatility": volatility, **params},
        )

    def ml(self, ticker: str, *, task: str = "direction", test_fraction: float = 0.3, seed: int = 42, **params: Any) -> JSON:
        """Leakage-safe chronological machine-learning experiment."""
        return self._request(
            "POST",
            "/api/v1/ml/run",
            body={"ticker": ticker.upper(), "task": task, "test_fraction": test_fraction, "seed": seed, **params},
        )

    # ------------------------------------------------------------- research
    def create_project(self, name: str, hypothesis: str, *, description: str = "", assumptions: Sequence[str] = (), limitations: Sequence[str] = ()) -> JSON:
        """Create a research project with a stored hypothesis."""
        return self._request(
            "POST",
            "/api/v1/research/projects",
            body={
                "name": name,
                "hypothesis": hypothesis,
                "description": description,
                "assumptions": list(assumptions),
                "limitations": list(limitations),
            },
        )

    def list_projects(self) -> JSON:
        """List research projects."""
        return self._request("GET", "/api/v1/research/projects")

    def get_project(self, project_id: str) -> JSON:
        """Project detail with its runs."""
        return self._request("GET", f"/api/v1/research/projects/{project_id}")

    def research_methods(self) -> JSON:
        """Supported structured project methods."""
        return self._request("GET", "/api/v1/research/methods")

    def run_project(self, project_id: str, method: str, **params: Any) -> JSON:
        """Run and persist a structured method inside a project.

        ``method`` must be one of backtest, volatility, risk, or portfolio.
        """
        if method not in {"backtest", "volatility", "risk", "portfolio"}:
            raise ValueError("method must be backtest, volatility, risk, or portfolio")
        return self._request("POST", f"/api/v1/research/projects/{project_id}/runs/{method}", body=params)

    def research_run(self, run_id: str) -> JSON:
        """Full run record including configuration and dataset fingerprints."""
        return self._request("GET", f"/api/v1/research/runs/{run_id}")

    def compare_runs(self, run_ids: Sequence[str]) -> JSON:
        """Compare saved runs. Different samples and methods are not like-for-like."""
        return self._request("GET", "/api/v1/research/compare", params={"run_ids": ",".join(run_ids)})

    def download_run(self, run_id: str, kind: str, destination: str | Path) -> Path:
        """Download ``csv``, ``report``, or ``manifest`` for a research run."""
        paths = {
            "csv": f"/api/v1/research/runs/{run_id}/results.csv",
            "report": f"/api/v1/research/runs/{run_id}/report.md",
            "manifest": f"/api/v1/research/runs/{run_id}/manifest.json",
        }
        if kind not in paths:
            raise ValueError("kind must be csv, report, or manifest")
        return self.download(paths[kind], destination)

    def download_project_bundle(self, project_id: str, destination: str | Path) -> Path:
        """Download a ZIP containing the project record, runs, reports, manifests, and CSVs."""
        return self.download(f"/api/v1/research/projects/{project_id}/bundle.zip", destination)

    # Legacy experiments -----------------------------------------------------
    def create_experiment(self, name: str, *, ticker: str = "QLX-ALPHA", strategy: str = "ma_crossover", **params: Any) -> JSON:
        """Legacy single-backtest experiment endpoint."""
        return self._request(
            "POST", "/api/v1/research/experiments", body={"name": name, "ticker": ticker.upper(), "strategy": strategy, **params}
        )

    def list_experiments(self) -> JSON:
        """List legacy experiments."""
        return self._request("GET", "/api/v1/research/experiments")

    def get_experiment(self, experiment_id: str) -> JSON:
        """Legacy experiment detail."""
        return self._request("GET", f"/api/v1/research/experiments/{experiment_id}")


def connect(base_url: str = "http://127.0.0.1:8000", **kwargs: Any) -> QuantLabClient:
    """Convenience constructor."""
    return QuantLabClient(base_url, **kwargs)
