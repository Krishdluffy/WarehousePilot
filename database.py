from pathlib import Path
import sqlite3
from datetime import date
from alembic import command
from alembic.config import Config
from sqlalchemy import text, select
from sqlalchemy.orm import Session
from models import Shipment, record

folder = Path(__file__).resolve().parent


def migrate(engine):
    config = Config()
    config.set_main_option("script_location", str(folder / "migrations"))
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, "head")


def import_legacy(engine, source):
    with sqlite3.connect(source.as_uri()+"?mode=ro", uri=True) as old:
        rows = old.execute("SELECT id,origin,destination,eta FROM shipments ORDER BY id").fetchall()
    with Session(engine) as db, db.begin():
        if db.scalar(select(Shipment.id).limit(1)) is not None:
            raise RuntimeError("Import requires an empty target.")
        for key, origin, destination, eta in rows:
            row = Shipment(id=key, origin=origin, destination=destination, eta=date.fromisoformat(eta), status="booked")
            record(row, "imported")
            db.add(row)
        db.flush()
        actual = db.execute(select(Shipment.id, Shipment.origin, Shipment.destination, Shipment.eta).order_by(Shipment.id)).all()
        assert [(k,o,d,t.isoformat()) for k,o,d,t in actual] == rows
        if rows:
            db.execute(text("SELECT setval(pg_get_serial_sequence('shipments','id'), (SELECT max(id) FROM shipments))"))
    print("Verified", len(rows), "imported shipments")


if __name__ == "__main__":
    import sys
    from sqlalchemy import create_engine
    from cloud import application_url as start
    engine = create_engine(start())
    migrate(engine)
    if "--import-sqlite" in sys.argv:
        import_legacy(engine, folder / "freight.db")
