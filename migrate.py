from pathlib import Path
from alembic.config import Config
from alembic import command
from sqlalchemy import select, text, create_engine
from operations import Base


def upgrade(conn):
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.attributes["connection"] = conn
    command.upgrade(cfg, "head")


def transfer(conn, source):
    for table in Base.metadata.sorted_tables:
        query = select(table).order_by(table.c.id)
        rows = [dict(row) for row in source.execute(query).mappings()]
        existing = conn.execute(query).mappings().all()
        if not existing and rows:
            conn.execute(table.insert(), rows)
            conn.execute(text("SELECT setval(pg_get_serial_sequence(:name,'id'), :value)"),
                         dict(name=table.name, value=rows[-1]["id"]))
        if rows != conn.execute(query).mappings().all():
            raise RuntimeError("Data mismatch in " + table.name)
        print(table.name, len(rows), "verified")


if __name__ == "__main__":
    import os
    from storage import neon
    with create_engine(neon(os.environ["WAREHOUSE_MIGRATION_URL"]), hide_parameters=True).begin() as conn:
        upgrade(conn)
