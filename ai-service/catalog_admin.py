"""Manage the optional local PostgreSQL catalog without changing file-mode installations."""
import argparse
import json
import logging
import time

from config import CATALOG_PATH
from services.catalog_store import CatalogConflict, load_catalog, postgres_catalog
from services.catalog_index import publish_products
from services.qdrant_store import current, database


def worker(store):
    while True:
        try:
            store.process(publish_products, retry=True)
        except CatalogConflict:
            pass
        except Exception:
            logging.exception("Index delivery failed")
        time.sleep(3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["init", "status", "import-file", "worker", "retry", "rollback", "reconcile"])
    parser.add_argument("--revision")
    args = parser.parse_args()
    store = postgres_catalog()
    if store is None:
        parser.error("Set CATALOG_DATABASE_URL first.")
    if args.command == "init":
        store.initialize()
        return
    if args.command == "worker":
        return worker(store)
    if args.command == "rollback":
        if not args.revision:
            parser.error("Pass --revision with a previously published revision.")
        result = store.process(publish_products, args.revision, rollback=True)
    elif args.command == "retry":
        result = store.process(publish_products, retry=True)
    elif args.command == "import-file":
        result = {"staged": store.stage(load_catalog(CATALOG_PATH, None))}
    else:
        result = store.status()
        if args.command == "reconcile":
            result["actual_collection"] = current(database())
            result["consistent"] = result["actual_collection"] == result["collection"]
            if not result["consistent"] and result["state"] == "pending":
                result = store.process(publish_products, retry=True) or result
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
