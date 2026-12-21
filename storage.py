from pathlib import Path
import os
import base64
import subprocess
import certifi
from sqlalchemy.engine import make_url, URL


def neon(raw):
    u = make_url(raw.strip())
    if u.database != "warehousepilot" or not (u.host or "").endswith(".neon.tech"):
        raise ValueError("Expected the WarehousePilot Neon database")
    return u.set(drivername="postgresql+psycopg", query=dict(
        sslmode="verify-full", sslrootcert=certifi.where(), connect_timeout="15"))


def protected(path):
    return neon(decrypt(path))


def decrypt(path):
    script = """Add-Type -AssemblyName System.Security
$b=[Convert]::FromBase64String([Console]::ReadLine())
[Console]::WriteLine([Convert]::ToBase64String([Security.Cryptography.ProtectedData]::Unprotect($b,$null,'CurrentUser')))"""
    out = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                         input=base64.b64encode(path.read_bytes())+b"\n", capture_output=True, check=True)
    return base64.b64decode(out.stdout).decode()


def database_url(folder):
    if folder == Path(__file__).resolve().parent:
        if os.getenv("WAREHOUSE_DATABASE_URL"):
            return neon(os.environ["WAREHOUSE_DATABASE_URL"])
        if os.getenv("WP_STACK_PASSWORD"):
            return URL.create("postgresql+psycopg", username="wp_app", password=os.environ["WP_STACK_PASSWORD"],
                              host="postgres", database="warehousepilot", query={"connect_timeout": "10"})
        path = folder.parent.parent / "work" / "warehouse.neon"
        if path.exists():
            return protected(path)
        if (folder.parent.parent / "work" / "warehouse.pending").exists():
            raise RuntimeError("Neon migration pending")
    return URL.create("sqlite", database=str(folder / "warehouse.db"))
