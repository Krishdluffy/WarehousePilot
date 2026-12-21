"""Create separate local credentials once, never replacing an existing key."""
from pathlib import Path
import secrets

if __name__ == "__main__":
    for name in ("metrics", "cloud", "grafana"):
        path = Path(__file__).resolve().parent / (name + ".key")
        try:
            with path.open("x", encoding="ascii") as handle:
                handle.write(secrets.token_hex(32))
            path.chmod(0o600)
            print("Created", path.name)
        except FileExistsError:
            print("Keeping", path.name)
