"""Bounded ASGI benchmark. No network target, production credentials or saved data."""
import json
import logging
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

from fastapi.testclient import TestClient
import main
import observability


def benchmark():
    with TemporaryDirectory() as tmp, patch.object(main, "folder", Path(tmp)), \
            patch.object(observability.logger, "disabled", True), TestClient(main.app) as client:
        client.post("/api/v1/auth/register", json={"email":"load@example.com",
                    "password":"benchmark-test-only"}).raise_for_status()
        root = "/api/v1/warehouses"
        site = root + "/" + str(client.post(root+"/generate", json={}).raise_for_status().json()["id"])
        paths = ["/inventory", "/orders", "/robots", "/predictions"]
        def read(i):
            path = paths[i % len(paths)]
            start = perf_counter()
            response = client.get(site + path)
            return path, response.status_code, (perf_counter()-start)*1000

        for i in range(len(paths)):
            assert read(i)[1] == 200
        with ThreadPoolExecutor(max_workers=6) as pool:
            start = perf_counter()
            rows = list(pool.map(read, range(120)))
            duration = perf_counter()-start
        def p95(values):
            return round(sorted(values)[int(.95*len(values))-1], 2)
        result = dict(requests=len(rows), concurrency=6, errors=sum(status!=200 for _,status,_ in rows),
                      requests_per_second=round(len(rows)/duration, 1),
                      p95_ms=p95([ms for _,_,ms in rows]),
                      by_route_ms={p:p95([ms for path,_,ms in rows if path==p]) for p in paths})
        print(json.dumps(result))
        if result["errors"]:
            raise SystemExit("Unexpected load test response")
        return result


if __name__ == "__main__":
    benchmark()
