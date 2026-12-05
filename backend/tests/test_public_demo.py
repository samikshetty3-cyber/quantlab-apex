from fastapi.testclient import TestClient
from demo_app import app

client = TestClient(app)

def test_summary_is_synthetic():
    r = client.get("/summary")
    assert r.status_code == 200
    assert r.json()["synthetic"] is True
    assert r.json()["observations"] > 100
    assert r.json()["annualized_volatility"] > 0
    assert -1 <= r.json()["max_drawdown"] <= 0

def test_no_user_state_or_arbitrary_input():
    for path in ["/api/v1/research/projects", "/docs", "/openapi.json", "/summary?ticker=UP-123", "/api/v1/datasets"]:
        assert client.get(path).status_code == 403
    assert client.post("/summary", json={"ticker":"OTHER"}).status_code == 403

def test_health_and_headers():
    r = client.get("/health")
    assert r.json()["mode"] == "synthetic-read-only"
    assert r.headers["cache-control"] == "no-store"
