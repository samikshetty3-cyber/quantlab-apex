from fastapi.testclient import TestClient
from hosted_app import app

client=TestClient(app)

def test_hosted_market_and_calculation():
    assert client.get("/health").status_code==200
    assets=client.get("/api/v1/market/assets")
    assert assets.status_code==200
    assert all(a["is_synthetic"] for a in assets.json()["assets"])
    r=client.post("/api/v1/options/black-scholes",json={"spot":100,"strike":100,"time_years":1,"rate":0.04,"volatility":0.2})
    assert r.status_code==200, r.text

def test_hosted_no_shared_state():
    for path in ("/api/v1/research/projects","/api/v1/research/experiments","/api/v1/research/runs/abc","/docs","/openapi.json"):
        assert client.get(path).status_code==404
    assert client.post("/api/v1/datasets/upload",files={"file":("x.csv",b"a,b")}).status_code==415
    assert client.post("/api/v1/research/projects",json={"name":"private"}).status_code==404

def test_hosted_limits():
    assert client.post("/api/v1/montecarlo/simulate",json={"ticker":"QLX-ALPHA","simulations":10000}).status_code==422
    assert client.post("/api/v1/risk/analyze",json={"ticker":"UP-1234567890"}).status_code==422
    assert client.get("/api/v1/datasets/UP-1234567890").status_code==403
    assert client.post("/api/v1/workflows/run",content=b'{"x":"'+b'a'*33000+b'"}',headers={"Content-Type":"application/json"}).status_code==413
