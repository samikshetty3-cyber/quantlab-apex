"""Separate, stateless public demo. Never import app.main or its shared store."""
import math
import os
import csv
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.responses import JSONResponse

app = FastAPI(title="QuantLab Apex synthetic demonstration", docs_url=None, redoc_url=None, openapi_url=None)
origin = os.getenv("DEMO_ORIGIN", "")
if origin.startswith("https://") and "*" not in origin:
    app.add_middleware(CORSMiddleware, allow_origins=[origin], allow_methods=["GET"], allow_headers=[])

@app.middleware("http")
async def restrict(request, call_next):
    if request.method != "GET" or request.url.query or request.url.path not in {"/health", "/summary"}:
        return JSONResponse({"detail": "Not available in public demonstration"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response

def load_summary():
    path = Path(__file__).resolve().parent / "data" / "demo" / "QLX-ALPHA.csv"
    with path.open() as f:
        rows = list(csv.DictReader(f))
    prices = [float(row["close"]) for row in rows]
    returns = [b/a-1 for a,b in zip(prices, prices[1:])]
    mean = sum(returns)/len(returns)
    volatility = math.sqrt(sum((x-mean)**2 for x in returns)/(len(returns)-1))*math.sqrt(252)
    peak = prices[0]
    drawdown = 0.0
    for price in prices:
        peak = max(peak, price)
        drawdown = min(drawdown, price/peak-1)
    return {"ticker":"QLX-ALPHA","synthetic":True,"observations":len(prices),"annualized_volatility":volatility,"max_drawdown":drawdown,"series":[{"date":row["date"],"value":price/prices[0]} for row,price in zip(rows[::21],prices[::21])]}

SUMMARY = load_summary()

@app.get("/health")
def health():
    return {"status":"ok","mode":"synthetic-read-only"}

@app.get("/summary")
def summary():
    return SUMMARY
