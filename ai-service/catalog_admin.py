"""Manage the optional local PostgreSQL catalog without changing file-mode installations."""
import argparse
import json
import logging
import time

from services.catalog.catalog_index import publish_products
from services.catalog.postgres_catalog import CatalogConflict, postgres_catalog
from services.catalog.qdrant_store import current, database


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
    parser.add_argument("command", choices=["init", "status", "worker", "retry", "rollback", "reconcile"])
    parser.add_argument("--revision")
    args = parser.parse_args()
    try:
        store = postgres_catalog()
    except CatalogConflict as exc:
        parser.error(str(exc))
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
