"""Copy both PostgreSQL tables. Run with the API stopped during cutover."""
import os
from uuid import uuid4
from sqlalchemy import create_engine, select, text, inspect
from sqlalchemy.engine import make_url
from database import migrate
from models import Shipment, Event
from local_pg import start

tables = (Shipment.__table__, Event.__table__)


def snapshot(conn, table):
    return [dict(row) for row in conn.execute(select(table).order_by(table.c.id)).mappings()]


def transfer(source, target):
    if inspect(target).get_table_names(schema="public"):
        raise RuntimeError("Use a fresh empty database. Nothing copied.")
    with source.begin() as src:
        src.execute(text("LOCK TABLE shipments, shipment_events IN SHARE MODE NOWAIT"))
        if src.scalar(text("SELECT version_num FROM alembic_version")) != "001":
            raise RuntimeError("Unexpected source version")
        migrate(target)
        with target.begin() as dst:
            dst.execute(text("LOCK TABLE shipments, shipment_events IN EXCLUSIVE MODE"))
            for table in tables:
                if dst.scalar(select(table.c.id).limit(1)) is not None:
                    raise RuntimeError("Target already contains data")
                rows = snapshot(src, table)
                if rows:
                    dst.execute(table.insert(), rows)
                if snapshot(dst, table) != rows:
                    raise RuntimeError("Data mismatch in " + table.name)
                # Preserve sequence high-water marks, including gaps from rolled-back inserts.
                seq = table.name + "_id_seq"
                last, called = src.execute(text(f"SELECT last_value, is_called FROM {seq}")).one()
                next_id = max(last + int(called), max((r["id"] for r in rows), default=0) + 1)
                dst.execute(text(f"ALTER SEQUENCE {seq} RESTART WITH {int(next_id)}"))
                print(table.name, len(rows), "rows verified")
    print("Transfer committed")


def rehearse(source):
    name = "rehearsal_" + uuid4().hex
    admin = source.execution_options(isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.exec_driver_sql("CREATE DATABASE " + name)
    target = create_engine(source.url.set(database=name))
    try:
        transfer(source, target)
        try:
            transfer(source, target)
        except RuntimeError as err:
            if "fresh empty" not in str(err):
                raise
            print("Nonempty target refused")
        else:
            raise RuntimeError("Missing overwrite protection")
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        from main import app, url
        with patch("main.start", return_value=target.url), TestClient(app) as client:
            with source.connect() as src:
                for row in snapshot(src, Shipment.__table__):
                    path = url + "/" + str(row["id"])
                    if client.get(path + "/history").status_code != 200:
                        raise RuntimeError("Missing history")
            res = client.post(url, json={"origin":"Test A","destination":"Test B","eta":"2027-02-01"})
            res.raise_for_status()
            print("API history and new booking passed on isolated copy")
    finally:
        target.dispose()
        with admin.connect() as conn:
            conn.exec_driver_sql("DROP DATABASE " + name)


if __name__ == "__main__":
    import sys
    if os.getenv("DATABASE_URL"):
        raise SystemExit("Unset DATABASE_URL first to select local source")
    source = create_engine(start())
    if sys.argv[1:] == ["--rehearse"]:
        rehearse(source)
    elif sys.argv[1:] == ["--neon"]:
        from cloud import pending, active, read
        if active.exists():
            raise SystemExit("Cloud already configured")
        target = create_engine(read(pending), hide_parameters=True)
        transfer(source, target)
        with source.connect() as src, target.connect() as dst:
            for table in tables:
                if snapshot(src, table) != snapshot(dst, table):
                    raise RuntimeError("Post-commit verification failed")
        pending.rename(active)
        print("Verified and activated Neon")
    else:
        raise SystemExit("Choose --rehearse or --neon")
