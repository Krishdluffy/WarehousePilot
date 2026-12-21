"""Run inside the API container of a disposable Compose project."""
import json
import os
import secrets
import time

import httpx
from websockets.sync.client import connect
from sqlalchemy import create_engine, text
from pathlib import Path
from storage import database_url

assert os.getuid() != 0
assert not Path(".env.compose").exists()
assert not Path("warehouse.db").exists()
assert not Path("test_twin.py").exists()
base = "http://127.0.0.1:8020"
origin = "http://127.0.0.1:8021"
with create_engine(database_url(Path.cwd())).connect() as db:
    assert db.scalar(text("select current_user")) == "wp_app"
    assert not db.scalar(text("select has_table_privilege('orders', 'TRUNCATE')"))
    assert not db.scalar(text("select has_table_privilege('alembic_version', 'UPDATE')"))
    assert db.scalar(text("select version_num from alembic_version")) == "wp006"

with httpx.Client(base_url=base, headers={"Origin": origin}, timeout=60) as c:
    assert c.get("/health").raise_for_status().json()["database"] == "postgresql"
    assert "WarehousePilot" in c.get("/").raise_for_status().text
    assert c.get("/metrics").status_code == 401
    print("Dashboard, restricted PostgreSQL role and migrations OK")
    c.post("/api/v1/auth/register", json={"email": secrets.token_hex(10)+"@example.com",
           "password": secrets.token_urlsafe(24)}).raise_for_status()
    root = "/api/v1/warehouses"
    site = root + "/" + str(c.post(root+"/generate", json={}).raise_for_status().json()["id"])
    shift = c.post(site+"/simulate", json={}).raise_for_status().json()
    assert shift["frames"][-1][0] == 30
    expected = "Neo4j" if os.getenv("NEO4J_URI") else "In memory"
    assert shift["navigation"]["source"] == expected
    print("Simulation OK:", expected)
    version = c.post(site+"/live", json={"action":"load","version":""}).raise_for_status().json()["version"]
    cookie = "warehouse_stack=" + c.cookies["warehouse_stack"]
    with connect("ws://127.0.0.1:8020"+site+"/live", origin=origin,
                 additional_headers={"Cookie":cookie}, open_timeout=10) as ws:
        state = json.loads(ws.recv(timeout=10))
        assert state["backend"] == "Redis" and state["version"] == version
    print("Redis and authenticated WebSocket OK")
    job = c.post(site+"/jobs", json={"kind":"simulation"}).raise_for_status().json()
    for _ in range(60):
        job = c.get(site+"/jobs/"+job["id"]).raise_for_status().json()
        if job["status"] in ("completed","failed"):
            break
        time.sleep(2)
    assert job["status"] == "completed", job["status"]
    assert job["result"]["cooperative"]["packed"] == 30
    print("Outbox, RabbitMQ and Celery OK")
    metrics = c.get("/metrics", headers={"Authorization":"Bearer "+os.environ["WP_METRICS_TOKEN"]})
    assert "wp_simulations_total" in metrics.raise_for_status().text
    print("Authenticated Prometheus scrape OK")
