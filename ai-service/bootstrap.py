"""Prepare an empty Compose installation without replacing a user's upload."""
import os
import shutil
import tempfile
from pathlib import Path

import uvicorn

from services.catalog.catalog_index import publish_products
from services.catalog.parser_service import parse_and_save_catalog
from services.catalog.postgres_catalog import postgres_catalog
from services.catalog.qdrant_store import encoder


def prepare():
    store = postgres_catalog()
    store.initialize()
    head = store.status()
    if not head["active"]:
        revision = head["staged"] or parse_and_save_catalog("demo.csv", Path("demo.csv").read_bytes())["revision"]
        store.process(publish_products, revision)
    encoder()


if __name__ == "__main__":
    prepare()
    os.environ["FACET_WARMUP"] = "1"
    # Each worker pins its own catalog snapshot, so memory grows with workers. Default to one.
    workers = max(1, int(os.getenv("SEARCH_WORKERS", "1")))
    if workers > 1:
        # Workers share one metrics view through files in this directory, cleared on every start.
        shared = Path(tempfile.gettempdir()) / "facet-metrics"
        shutil.rmtree(shared, ignore_errors=True)
        shared.mkdir()
        os.environ["PROMETHEUS_MULTIPROC_DIR"] = str(shared)
    uvicorn.run("main:app", host="0.0.0.0", port=8000, access_log=False, workers=workers)
