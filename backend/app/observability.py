import json
import logging
import sys
import time
import uuid
from datetime import UTC, datetime

from fastapi import FastAPI, Request, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "path", "status"])
LATENCY = Histogram(
    "http_request_duration_seconds", "HTTP request latency", ["method", "path"]
)
QUIET_PATHS = {"/health/live", "/health/ready", "/metrics"}

logger = logging.getLogger("atlas")
logger.setLevel(logging.INFO)
logger.addHandler(logging.StreamHandler(sys.stdout))
logger.propagate = False


def log_request(request: Request, status: int, seconds: float, request_id: str):
    entry = {
        "time": datetime.now(UTC).isoformat(),
        "level": "error" if status >= 500 else "info",
        "service": "atlas-backend",
        "request_id": request_id,
        "method": request.method,
        "path": request.url.path,
        "status": status,
        "duration_ms": round(seconds * 1000, 2),
    }
    logger.info(json.dumps(entry))


def setup_observability(app: FastAPI):
    @app.middleware("http")
    async def observe(request: Request, call_next):
        request_id = str(uuid.uuid4())
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            seconds = time.perf_counter() - start
            route = request.scope.get("route")
            path = getattr(route, "path", "unmatched")
            REQUESTS.labels(request.method, path, str(status)).inc()
            LATENCY.labels(request.method, path).observe(seconds)
            if request.url.path not in QUIET_PATHS:
                log_request(request, status, seconds, request_id)

    @app.get("/metrics", include_in_schema=False)
    def metrics():
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)
