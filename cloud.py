"""User-scoped Windows credential storage for local development."""
from pathlib import Path
import subprocess
import certifi
from sqlalchemy.engine import make_url

folder = Path(__file__).resolve().parent.parent.parent / "work"
active = folder / "freight.neon"
pending = folder / "freight.pending"


def crypt(data, action):
    command = """Add-Type -AssemblyName System.Security
$bytes = [Convert]::FromBase64String([Console]::ReadLine())
$result = [Security.Cryptography.ProtectedData]::ACTION($bytes,$null,'CurrentUser')
[Console]::WriteLine([Convert]::ToBase64String($result))"""
    import base64
    output = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                             command.replace("ACTION", action)], input=base64.b64encode(data)+b"\n",
                            capture_output=True, check=True).stdout
    result = base64.b64decode(output)
    if not result:
        raise ValueError("Windows credential protection failed")
    return result


def parse(raw):
    url = make_url(raw.strip())
    if not (url.host or "").endswith(".neon.tech") or url.database != "neondb" or not url.password:
        raise ValueError("Expected Neon neondb connection")
    host = url.host.replace("-pooler.", ".")
    return url.set(host=host, drivername="postgresql+psycopg",query={"sslmode":"verify-full","sslrootcert":certifi.where(),"connect_timeout":"12"})


def application_url():
    import os
    if os.getenv("DATABASE_URL"):
        return parse(os.environ["DATABASE_URL"])
    if not active.exists():
        from local_pg import start
        return start()
    return read(active)


def read(path):
    return parse(crypt(path.read_bytes(), "Unprotect").decode())
