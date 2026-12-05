from __future__ import annotations

import io
import json
import urllib.error
from unittest.mock import patch

import pytest

from quantlab_sdk import QuantLabAPIError, QuantLabClient, QuantLabValidationError


class FakeResponse:
    def __init__(self, payload: dict | bytes) -> None:
        self.raw = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        self.headers = {"Content-Type": "application/json"}

    def read(self) -> bytes:
        return self.raw

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_health_request_targets_local_api() -> None:
    client = QuantLabClient("http://127.0.0.1:8000/")
    with patch("urllib.request.urlopen", return_value=FakeResponse({"status": "ok"})) as mocked:
        result = client.health()
    assert result == {"status": "ok"}
    request = mocked.call_args.args[0]
    assert request.full_url == "http://127.0.0.1:8000/api/v1/health"
    assert request.get_method() == "GET"


def test_prices_encodes_query_and_uppercases_ticker() -> None:
    client = QuantLabClient()
    with patch("urllib.request.urlopen", return_value=FakeResponse({"ok": True})) as mocked:
        client.prices("qlx-alpha", start="2020-01-01", end="2020-12-31")
    url = mocked.call_args.args[0].full_url
    assert "ticker=QLX-ALPHA" in url
    assert "start=2020-01-01" in url
    assert "end=2020-12-31" in url


def test_post_body_is_json() -> None:
    client = QuantLabClient()
    with patch("urllib.request.urlopen", return_value=FakeResponse({"ok": True})) as mocked:
        client.backtest("QLX-ALPHA", fast_window=10, slow_window=50)
    request = mocked.call_args.args[0]
    assert request.get_method() == "POST"
    body = json.loads(request.data.decode())
    assert body["ticker"] == "QLX-ALPHA"
    assert body["fast_window"] == 10
    assert body["slow_window"] == 50
    assert request.get_header("Content-type") == "application/json"


def test_http_422_becomes_validation_error() -> None:
    client = QuantLabClient()
    error = urllib.error.HTTPError(
        "http://127.0.0.1:8000/api/v1/backtest/run",
        422,
        "Unprocessable Entity",
        {},
        io.BytesIO(json.dumps({"detail": "slow_window must exceed fast_window"}).encode()),
    )
    with patch("urllib.request.urlopen", side_effect=error):
        with pytest.raises(QuantLabValidationError) as exc:
            client.backtest("QLX-ALPHA")
    assert exc.value.status == 422
    assert "slow_window" in str(exc.value)


def test_http_404_becomes_api_error() -> None:
    client = QuantLabClient()
    error = urllib.error.HTTPError("http://127.0.0.1:8000/api/v1/x", 404, "Not Found", {}, io.BytesIO(b'{"detail":"missing"}'))
    with patch("urllib.request.urlopen", side_effect=error):
        with pytest.raises(QuantLabAPIError) as exc:
            client.research_run("nope")
    assert exc.value.status == 404


def test_run_project_rejects_unknown_method_before_network() -> None:
    client = QuantLabClient()
    with pytest.raises(ValueError):
        client.run_project("project", "arbitrary_code", name="bad")


def test_base_url_requires_scheme() -> None:
    with pytest.raises(ValueError):
        QuantLabClient("127.0.0.1:8000")


def test_download_writes_bytes(tmp_path) -> None:
    client = QuantLabClient()
    with patch("urllib.request.urlopen", return_value=FakeResponse(b"date,close\n2020-01-01,1\n")):
        path = client.download("/api/v1/research/runs/x/results.csv", tmp_path / "results.csv")
    assert path.read_text().startswith("date,close")
