"""Start a workspace-local PostgreSQL cluster when DATABASE_URL isn't set."""
import os
import secrets
import subprocess
from pathlib import Path
import psycopg
from sqlalchemy import URL

root = Path(__file__).resolve().parents[2] / "work"
binary = root / "pg/node_modules/@embedded-postgres/windows-x64/native/bin"
cluster = root / "pgdata"
password = root / "pg.key"


def start():
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    if not password.exists():
        with password.open("x") as f:
            f.write(secrets.token_hex(32))
    if not (cluster / "PG_VERSION").exists():
        subprocess.run([binary / "initdb.exe", "-D", cluster, "-U", "pilot",
                        "--pwfile", password, "-A", "scram-sha-256", "-E", "UTF8",
                        "--locale=C"], check=True)
        with (cluster / "postgresql.conf").open("a") as f:
            f.write("\nlisten_addresses = '127.0.0.1'\nport = 55432\n")
    ctl = [binary / "pg_ctl.exe", "-D", cluster]
    import socket
    with socket.socket() as probe:
        offline = probe.connect_ex(("127.0.0.1", 55432)) != 0
    if offline:
        subprocess.run(ctl + ["-l", root / "postgres.log", "-w", "start"], check=True)
    opts = dict(host="127.0.0.1", port=55432, user="pilot", password=password.read_text())
    with psycopg.connect(**opts, dbname="postgres", autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname='freightpilot'").fetchone():
            conn.execute("CREATE DATABASE freightpilot")
    return URL.create("postgresql+psycopg", username=opts["user"], password=opts["password"],
                      host=opts["host"], port=opts["port"], database="freightpilot")


if __name__ == "__main__":
    start()
