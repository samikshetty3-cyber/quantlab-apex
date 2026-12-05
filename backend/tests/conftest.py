from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Isolate the experiment store before the app is imported by any test.
os.environ.setdefault("QUANTLAB_VAR_DIR", str(Path(tempfile.mkdtemp(prefix="quantlab-var-")) / "var"))


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def sample_csv() -> bytes:
    import numpy as np
    import pandas as pd

    dates = pd.bdate_range("2020-01-01", periods=400)
    rng = np.random.default_rng(11)
    close = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.011, len(dates))))
    frame = pd.DataFrame({"date": dates.strftime("%Y-%m-%d"), "close": close})
    return frame.to_csv(index=False).encode()


@pytest.fixture
def uploaded_ticker(client, sample_csv):
    from app.core import data as data_module

    response = client.post(
        "/api/v1/datasets/upload",
        files={"file": ("fixture-series.csv", sample_csv, "text/csv")},
    )
    assert response.status_code == 201, response.text
    ticker = response.json()["dataset"]["ticker"]
    yield ticker
    for suffix in (".csv", ".meta.json"):
        path = data_module.UPLOAD_DIR / f"{ticker}{suffix}"
        if path.exists():
            path.unlink()
