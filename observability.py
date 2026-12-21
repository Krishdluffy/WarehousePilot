"""Per-process Prometheus metrics and allowlisted, correlated JSON events."""
from contextvars import ContextVar
from datetime import datetime, timezone
from functools import wraps
import hmac
import json
import logging
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import Request, Response
from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST

logger = logging.getLogger("warehousepilot.events")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    logger.addHandler(logging.StreamHandler())

request_id = ContextVar("request_id", default=None)
requests = Counter("wp_http_requests", "Completed HTTP requests", ["method", "route", "status"])
latency = Histogram("wp_http_duration_seconds", "HTTP wall time including response body", ["method", "route"],
                    buckets=(.005, .01, .025, .05, .1, .25, .5, 1, 2.5, 5, 10, 30, 60))
inflight = Gauge("wp_http_inflight", "In-flight HTTP requests excluding scrapes")
sockets = Gauge("wp_websockets_active", "Accepted live WebSocket connections")
simulations = Counter("wp_simulations", "Simulation attempts including optimizer trials", ["outcome"])
sim_time = Histogram("wp_simulation_duration_seconds", "Simulation compute time", ["allocation"],
                     buckets=(.01, .025, .05, .1, .25, .5, 1, 2, 5, 10, 30, 60))
assistant = Counter("wp_assistant_requests", "Successful assistant answers by routing mode", ["mode"])


def event(name, level=logging.INFO, **fields):
    logger.log(level, json.dumps(dict(timestamp=datetime.now(timezone.utc).isoformat(),
               level=logging.getLevelName(level), event=name, request_id=request_id.get(), **fields),
               separators=(",", ":")))


def metrics(request: Request):
    token = os.getenv("WP_METRICS_TOKEN", "")
    if not token and "WP_METRICS_TOKEN" not in os.environ:
        path = Path(__file__).resolve().parent / "monitoring" / "metrics.key"
        if path.is_file():
            token = path.read_text().strip()
    if len(token) < 32:
        return Response(status_code=404)
    if not hmac.compare_digest(request.headers.get("authorization", "").encode(), ("Bearer "+token).encode()):
        return Response(status_code=401, headers={"WWW-Authenticate": "Bearer"})
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


class Observe:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            accepted = False

            async def connect(message):
                nonlocal accepted
                if message["type"] == "websocket.accept":
                    sockets.inc()
                    accepted = True
                await send(message)

            try:
                await self.app(scope, receive, connect)
            finally:
                if accepted:
                    sockets.dec()
            return
        if scope["type"] != "http" or scope["path"] == "/metrics":
            return await self.app(scope, receive, send)

        method = scope["method"]
        if method not in ("GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"):
            method = "OTHER"
        rid = uuid4().hex
        context = request_id.set(rid)
        started = perf_counter()
        status = 500
        inflight.inc()

        async def respond(message):
            nonlocal status
            if message["type"] == "http.response.start":
                status = message["status"]
                message.setdefault("headers", []).append((b"x-request-id", rid.encode()))
            await send(message)

        try:
            await self.app(scope, receive, respond)
        finally:
            elapsed = perf_counter() - started
            route = getattr(scope.get("route"), "path", "unmatched")
            inflight.dec()
            requests.labels(method, route, str(status)).inc()
            latency.labels(method, route).observe(elapsed)
            event("http.completed", logging.ERROR if status >= 500 else logging.INFO,
                  method=method, route=route, status=status, duration_ms=round(elapsed*1000, 2))
            request_id.reset(context)


def observe_simulation(fn):
    @wraps(fn)
    def measured(*args, **kwargs):
        started = perf_counter()
        outcome, allocation = "error", "unknown"
        try:
            result = fn(*args, **kwargs)
            allocation = result["allocation"]
            outcome = "complete" if result["end"] == "All orders packed" else "incomplete"
            return result
        finally:
            elapsed = perf_counter() - started
            simulations.labels(outcome).inc()
            sim_time.labels(allocation).observe(elapsed)
            event("simulation.finished", logging.ERROR if outcome == "error" else logging.INFO,
                  allocation=allocation, outcome=outcome, duration_ms=round(elapsed*1000, 2))
    return measured


def record_answer(opted_in, mode):
    route = "gemini" if mode == "Gemini" else "fallback" if opted_in else "local"
    assistant.labels(route).inc()
    event("assistant.answered", mode=route)
