"""Local-first HTTP hardening middleware.

These controls reduce accidental exposure and resource exhaustion for a
single-process local deployment. They are **not** a substitute for
authentication, TLS, or a production reverse proxy. Rate-limit state is held in
process memory and resets on restart.
"""

from __future__ import annotations

import hmac
import os
import threading
import time
from collections import defaultdict

from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response

_RATE_LOCK = threading.Lock()
_RATE_BUCKETS: dict[str, tuple[float, int]] = defaultdict(lambda: (0.0, 0))


def _rate_limit() -> int:
    try:
        return max(0, min(int(os.getenv("QUANTLAB_RATE_LIMIT_PER_MINUTE", "240")), 10_000))
    except ValueError:
        return 240


def _api_token() -> str | None:
    """Return the configured shared secret, or None when the gate is disabled."""
    token = os.getenv("QUANTLAB_API_TOKEN", "").strip()
    return token or None


def _max_request_bytes() -> int:
    try:
        megabytes = max(1, min(int(os.getenv("QUANTLAB_MAX_REQUEST_MB", "10")), 100))
    except ValueError:
        megabytes = 10
    return megabytes * 1024 * 1024


def reset_rate_limits() -> None:
    """Clear the in-process rate limiter (used by tests and local operators)."""
    with _RATE_LOCK:
        _RATE_BUCKETS.clear()


class TokenAuthMiddleware(BaseHTTPMiddleware):
    """Optional shared-secret gate for API deployments.

    Disabled unless ``QUANTLAB_API_TOKEN`` is set. The bundled browser UI does
    not send a token, so enabling this is intended for API-only deployments or
    for a reverse proxy that injects the header server-side (see
    ``docs/SECURITY.md``). Health checks, the OpenAPI schema, and the docs pages
    stay public so orchestrators and integrators can still reach them.
    """

    PUBLIC_PATHS = frozenset({"/api/v1/health", "/openapi.json", "/docs", "/redoc"})

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        token = _api_token()
        path = request.url.path
        if token is None or path in self.PUBLIC_PATHS or not path.startswith("/api/"):
            return await call_next(request)
        authorization = request.headers.get("authorization", "")
        supplied = authorization[7:].strip() if authorization.lower().startswith("bearer ") else ""
        if not supplied:
            supplied = request.headers.get("x-quantlab-token", "").strip()
        if supplied and hmac.compare_digest(supplied, token):
            return await call_next(request)
        return JSONResponse(
            status_code=401,
            content={"detail": "Missing or invalid API token.", "type": "unauthorized"},
            headers={"WWW-Authenticate": "Bearer"},
        )


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach conservative headers without breaking Swagger/ReDoc pages."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.headers.setdefault("X-QuantLab-Request", "local")
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        return response


class BodySizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject requests whose declared body exceeds the configured cap."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        raw = request.headers.get("content-length")
        if raw:
            try:
                length = int(raw)
            except ValueError:
                return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length header.", "type": "invalid_request"})
            if length > _max_request_bytes():
                return JSONResponse(
                    status_code=413,
                    content={
                        "detail": f"Request body exceeds the {_max_request_bytes() // (1024 * 1024)} MB limit.",
                        "type": "payload_too_large",
                    },
                )
        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed-window per-client limit for state-changing requests.

    Only POST is limited; analytical GETs are read-only. This is a coarse
    resource-exhaustion guard, not a security boundary. Configure with
    ``QUANTLAB_RATE_LIMIT_PER_MINUTE`` (0 disables).
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        limit = _rate_limit()
        if limit and request.method == "POST":
            client = request.client.host if request.client else "unknown"
            now = time.monotonic()
            with _RATE_LOCK:
                window_start, count = _RATE_BUCKETS[client]
                if now - window_start >= 60:
                    window_start, count = now, 0
                count += 1
                _RATE_BUCKETS[client] = (window_start, count)
                if len(_RATE_BUCKETS) > 2_000:
                    cutoff = now - 60
                    for key in [key for key, (started, _) in _RATE_BUCKETS.items() if started < cutoff]:
                        _RATE_BUCKETS.pop(key, None)
            if count > limit:
                retry_after = max(1, int(60 - (now - window_start)))
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Too many state-changing requests. Retry after the window resets.", "type": "rate_limited"},
                    headers={"Retry-After": str(retry_after)},
                )
        return await call_next(request)
