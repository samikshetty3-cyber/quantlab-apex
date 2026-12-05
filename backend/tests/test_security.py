"""Security-oriented request tests for headers, body limits, and rate limiting."""

from __future__ import annotations

from app.security import reset_rate_limits


def test_api_security_headers_are_present(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"


def test_docs_are_not_blocked_by_csp(client):
    response = client.get("/docs")
    assert response.status_code == 200
    assert "content-security-policy" not in response.headers


def test_oversized_declared_body_is_rejected(client):
    response = client.post(
        "/api/v1/backtest/run",
        content=b"{}",
        headers={"Content-Length": str(11 * 1024 * 1024), "Content-Type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["type"] == "payload_too_large"


def test_rate_limit_returns_429_after_bounded_posts(client, monkeypatch):
    monkeypatch.setenv("QUANTLAB_RATE_LIMIT_PER_MINUTE", "2")
    reset_rate_limits()
    try:
        body = {"name": "rate test", "hypothesis": "A sufficiently long hypothesis for validation."}
        first = client.post("/api/v1/research/projects", json=body)
        second = client.post("/api/v1/research/projects", json=body)
        third = client.post("/api/v1/research/projects", json=body)
        assert first.status_code == 201
        assert second.status_code == 201
        assert third.status_code == 429
        assert third.json()["type"] == "rate_limited"
        assert int(third.headers["retry-after"]) >= 1
        assert client.get("/api/v1/health").status_code == 200
    finally:
        reset_rate_limits()


def test_token_gate_is_disabled_without_configuration(client, monkeypatch):
    monkeypatch.delenv("QUANTLAB_API_TOKEN", raising=False)
    assert client.get("/api/v1/market/assets").status_code == 200


def test_token_gate_rejects_missing_and_wrong_tokens(client, monkeypatch):
    monkeypatch.setenv("QUANTLAB_API_TOKEN", "correct-horse-battery-staple")
    missing = client.get("/api/v1/market/assets")
    wrong = client.get("/api/v1/market/assets", headers={"Authorization": "Bearer not-the-token"})
    basic = client.get("/api/v1/market/assets", headers={"Authorization": "Basic correct-horse-battery-staple"})
    for response in (missing, wrong, basic):
        assert response.status_code == 401
        assert response.json()["type"] == "unauthorized"
        assert response.headers["www-authenticate"] == "Bearer"
        assert response.headers["x-content-type-options"] == "nosniff"


def test_token_gate_accepts_bearer_and_custom_header(client, monkeypatch):
    monkeypatch.setenv("QUANTLAB_API_TOKEN", "correct-horse-battery-staple")
    bearer = client.get("/api/v1/market/assets", headers={"Authorization": "Bearer correct-horse-battery-staple"})
    custom = client.get("/api/v1/market/assets", headers={"X-QuantLab-Token": "correct-horse-battery-staple"})
    assert bearer.status_code == 200
    assert custom.status_code == 200
    # Health and the schema remain reachable so orchestrators can probe the service.
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/openapi.json").status_code == 200
