"""Initialize local Compose credentials once. Does not read the live application's secrets."""
from pathlib import Path
import secrets


def initialize(target):
    names = ("WP_ADMIN_PASSWORD", "WP_STACK_PASSWORD", "WP_RABBIT_PASSWORD",
             "WP_REDIS_PASSWORD", "WP_GRAPH_PASSWORD", "WP_SIGNING_KEY", "WP_SCRAPE_KEY")
    try:
        with target.open("x", encoding="ascii") as handle:
            target.chmod(0o600)
            for name in names:
                handle.write(f"{name}={secrets.token_hex(32)}\n")
    except FileExistsError:
        print("Using existing Compose credentials.")
    else:
        print("Created local Compose credentials.")


if __name__ == "__main__":
    initialize(Path(__file__).resolve().with_name(".env.compose"))
