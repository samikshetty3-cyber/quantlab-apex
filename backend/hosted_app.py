"""Public synthetic-only ASGI entry point; never run app.main on a public host.

The original analytics routers are reused, but only explicit stateless routes
are registered. No database initialization, upload parser, or research store.
"""
import asyncio
import json
import math
import os
import re
import time
from fastapi import FastAPI, Request
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from app.api.v1 import analytics, backtest, laboratory, market, system, research
from app.core import data
from app.core.errors import QuantLabError
from app.core.network import NetworkError
from app.core.workflow import WorkflowError

# Fail closed even if this entrypoint is launched with local data mounted.
if any(p.exists() and any(p.glob("*")) for p in [data.DATA_DIR/"real",data.DATA_DIR/"macro"]):
    raise RuntimeError("Historical data must not be mounted in hosted mode")
if data.UPLOAD_DIR.exists() and any(data.UPLOAD_DIR.glob("*.meta.json")):
    raise RuntimeError("Uploaded datasets must not be mounted in hosted mode")

app = FastAPI(title="QuantLab Apex public synthetic research API", version="0.2.0", docs_url=None, redoc_url=None, openapi_url=None)
GET = {"/health","/meta","/market/assets","/market/prices","/market/compare","/datasets","/datasets/{ticker}","/datasets/{ticker}/quality","/backtest/strategies","/ml/features","/network/presets","/workflows/catalogue","/workflows/examples","/research/methods"}
POST = {"/backtest/run","/backtest/walk-forward","/backtest/diagnostics","/backtest/multi-asset","/volatility/analyze","/risk/analyze","/montecarlo/simulate","/montecarlo/advanced","/options/black-scholes","/portfolio/optimize","/factors/regress","/ml/run","/network/simulate","/network/compare","/diagnostics/audit","/workflows/validate","/workflows/run"}
for router in (system.router, market.router, backtest.router, analytics.router, laboratory.router, research.router):
    for route in router.routes:
        if isinstance(route, APIRoute) and ((route.path in GET and route.methods == {"GET"}) or (route.path in POST and route.methods == {"POST"})):
            app.add_api_route("/api/v1"+route.path, route.endpoint, methods=sorted(route.methods))

# Explicitly unavailable functions, with a useful response for the original UI.
@app.get("/api/v1/market/long-run")
@app.get("/api/v1/macro/status")
@app.get("/api/v1/macro/dashboard")
@app.get("/api/v1/macro/series/{series_id}")
def unavailable(series_id: str = ""):
    return JSONResponse({"detail":"Historical datasets are not redistributed in the hosted synthetic demo."},503)

@app.get("/health")
def health():
    return {"status":"ok","mode":"synthetic-only"}

@app.exception_handler(QuantLabError)
@app.exception_handler(NetworkError)
@app.exception_handler(WorkflowError)
async def invalid(request, exc):
    return JSONResponse({"detail":"Analysis could not be completed for the supplied parameters."},422)

# A single process, one active expensive computation, finite global request budget.
# No client-controlled identity or unbounded per-IP dictionary.
gate = asyncio.Semaphore(1)
window = 0.0
requests = 0
MAX_BYTES = 32768

def reject(message, status=422):
    return JSONResponse({"detail":message},status_code=status)

def valid(value, depth=0):
    if depth > 12: return False
    if isinstance(value, dict):
        if len(value)>64: return False
        for k,v in value.items():
            if len(k)>80 or not valid(v,depth+1): return False
            if k in {"ticker","benchmark"} and v is not None and (not isinstance(v,str) or not re.fullmatch(r"QLX-(ALPHA|BRAVO|CHARLIE|DELTA|ECHO|BENCH)",v)): return False
            if k in {"tickers","corr_tickers"} and v is not None and (not isinstance(v,list) or any(not isinstance(x,str) or not re.fullmatch(r"QLX-(ALPHA|BRAVO|CHARLIE|DELTA|ECHO|BENCH)",x) for x in v)): return False
        return True
    if isinstance(value,list): return len(value)<=500 and all(valid(x,depth+1) for x in value)
    if isinstance(value,str): return len(value)<=2048 and not re.search(r"(?i)UP-[A-F0-9]{10}",value)
    if isinstance(value,(int,float)) and not isinstance(value,bool): return math.isfinite(value) and abs(value)<=1e12
    return value is None or isinstance(value,bool)

@app.middleware("http")
async def guard(request: Request, call_next):
    global window, requests
    if request.method not in {"GET","POST"}: return reject("Method not available",405)
    if len(request.scope.get("query_string",b""))>2048: return reject("Query too large",413)
    if re.search(r"(?i)UP-[A-F0-9]{10}",request.url.path+" "+str(request.query_params)): return reject("Only bundled synthetic tickers are available",403)
    if request.url.path == "/health": return await call_next(request)
    now=time.monotonic()
    if now-window>=60: window=now; requests=0
    requests+=1
    if requests>120: return reject("Demo capacity reached; retry in a minute",429)
    if request.method=="POST":
        if request.headers.get("content-type","").split(";")[0].strip().lower()!="application/json": return reject("JSON only; uploads disabled",415)
        try:
            declared=int(request.headers.get("content-length","0"))
            if declared<0 or declared>MAX_BYTES: return reject("Request too large",413)
        except ValueError: return reject("Invalid content length",400)
        chunks=[]
        size=0
        async for chunk in request.stream():
            size+=len(chunk)
            if size>MAX_BYTES: return reject("Request too large",413)
            chunks.append(chunk)
        raw=b"".join(chunks)
        try:
            body=json.loads(raw)
            if not isinstance(body,dict) or not valid(body): return reject("Invalid or oversized parameters")
        except (ValueError,TypeError,RecursionError,OverflowError): return reject("Invalid JSON",400)
        if any(k in body and (not isinstance(body[k], (int,float)) or isinstance(body[k],bool) or body[k]>cap) for k,cap in {"simulations":2000,"horizon_days":504,"frontier_points":40}.items()):
            return reject("Hosted limits: 2,000 simulations, 504 days, 40 frontier points")
        if any(isinstance(body.get(k),list) and len(body[k])>4 for k in ("fast_grid","slow_grid","lookback_grid","ma_grid")):
            return reject("Hosted grid limit: four values per axis")
        # Replay the validated body for FastAPI's ordinary Pydantic parsing.
        sent=False
        async def receive():
            nonlocal sent
            if sent: return {"type":"http.request","body":b"","more_body":False}
            sent=True
            return {"type":"http.request","body":raw,"more_body":False}
        request._receive=receive
        request._body=raw
    try:
        await asyncio.wait_for(gate.acquire(),timeout=0.25)
    except TimeoutError:
        return reject("Demo busy; retry shortly",503)
    try:
        response=await call_next(request)
        response.headers["Cache-Control"]="no-store"
        response.headers["X-Content-Type-Options"]="nosniff"
        return response
    finally:
        gate.release()

origins=[x.strip() for x in os.getenv("QUANTLAB_CORS_ORIGINS","").split(",") if x.strip().startswith("https://")]
app.add_middleware(CORSMiddleware,allow_origins=origins,allow_methods=["GET","POST"],allow_headers=["Content-Type","Accept"],allow_credentials=False)
