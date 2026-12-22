"""Bounded, process-local rolling limits and request guards."""
from collections import OrderedDict, deque
from math import ceil
from time import monotonic
from threading import Lock

from starlette.responses import JSONResponse
from starlette.datastructures import MutableHeaders

MAX_BODY = 256 * 1024
LIMITS = {"api": 360, "auth": 15, "compute": 30, "optimizer": 8, "forecast": 60, "socket": 30,
          "jobs": 15, "samples": 15, "gemini": 15}


class Limits:
    def __init__(self):
        self.buckets = OrderedDict()
        self.lock = Lock()

    def check(self, client, category):
        with self.lock:
            now = monotonic()
            key = (client, category)
            while self.buckets and next(iter(self.buckets.values()))[-1] <= now-60:
                self.buckets.popitem(last=False)
            if key not in self.buckets and len(self.buckets) >= 8192:
                return 60
            bucket = self.buckets.setdefault(key, deque())
            while bucket and bucket[0] <= now-60:
                bucket.popleft()
            if len(bucket) >= LIMITS[category]:
                return max(1, ceil(bucket[0]+60-now))
            bucket.append(now)
            self.buckets.move_to_end(key)
            return 0


def category(path, method):
    path = path.rstrip("/")
    if path in ("/api/v1/auth/register", "/api/v1/auth/login"):
        return "auth"
    if path.endswith("/predictions"):
        return "forecast"
    if method == "POST":
        if path.endswith("/twin/optimize"):
            return "optimizer"
        if path.endswith(("/simulate", "/assistant/ask", "/twin")):
            return "compute"
    return "api"


class Guard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket"):
            return await self.app(scope, receive, send)
        host = (scope.get("client") or ("local",))[0]
        limits = scope["app"].state.limits
        if scope["type"] == "websocket":
            if limits.check(host, "socket"):
                return await send({"type":"websocket.close", "code":1008})
            return await self.app(scope, receive, send)

        async def secured(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
                headers["Content-Security-Policy"] = "frame-ancestors 'none'; object-src 'none'; base-uri 'none'"
                if scope["scheme"] == "https":
                    headers["Strict-Transport-Security"] = "max-age=31536000"
            await send(message)

        path = scope["path"]
        if path.startswith("/api/"):
            kind = category(path, scope["method"])
            wait = limits.check(host, "api")
            if not wait and kind != "api":
                wait = limits.check(host, kind)
            if wait:
                response = JSONResponse({"detail":f"Request limit reached. Retry in {wait}s."},
                                        status_code=429, headers={"Retry-After":str(wait)})
                return await response(scope, receive, secured)
        if scope["method"] in ("POST", "PUT", "PATCH", "DELETE"):
            size = 0
            chunks = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                size += len(message.get("body", b""))
                if size > MAX_BODY:
                    response = JSONResponse({"detail":"Request exceeds 256 KiB."}, status_code=413)
                    return await response(scope, receive, secured)
                chunks.extend(message.get("body", b""))
                if not message.get("more_body"):
                    break

            async def replay():
                if chunks:
                    data = bytes(chunks)
                    chunks.clear()
                    return {"type":"http.request", "body":data, "more_body":False}
                return await receive()
            return await self.app(scope, replay, secured)
        return await self.app(scope, receive, secured)
