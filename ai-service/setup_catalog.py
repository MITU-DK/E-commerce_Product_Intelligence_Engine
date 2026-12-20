"""Provision a local catalog without replacing a previous installation or its data."""
from pathlib import Path
import os
import secrets
import subprocess

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent


def main():
    settings = ROOT / ".local" / "catalog.env"
    settings.parent.mkdir(mode=0o700, exist_ok=True)
    if not settings.exists():
        with os.fdopen(os.open(settings, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write("POSTGRES_PASSWORD=" + secrets.token_hex(24) + "\n")
    password = dotenv_values(settings).get("POSTGRES_PASSWORD")
    if not password:
        raise ValueError("Missing local catalog password")
    subprocess.run(["docker", "compose", "-f", "compose.native.yaml", "up", "-d", "--wait", "catalog-db"], cwd=ROOT.parent, check=True)
    import config
    from services.catalog_store import load_catalog
    from services.postgres_catalog import Catalog
    store = Catalog(config.local_catalog_url(), config.COLLECTION_NAME + "_active")
    store.initialize()
    if not store.status()["staged"] and Path(config.CATALOG_PATH).is_file():
        rows = load_catalog(config.CATALOG_PATH, None)
        revision = store.stage(rows)
        with store.connect() as db:
            if store.load(db, revision) != rows:
                raise RuntimeError("Imported products differ from the original file")
        print(f"Verified {len(rows)} products in the staged revision. Search publication is separate.")
    print("Local PostgreSQL catalog initialized. Existing staged revisions are preserved.")


if __name__ == "__main__":
    main()
