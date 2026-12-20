"""Coordinate uploads and publication for workers sharing a catalog directory."""
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock, Timeout

from services.ranking import digest


class CatalogConflict(Exception):
    pass


@contextmanager
def catalog_writer(path):
    lock = FileLock(str(path) + ".lock", timeout=0)
    try:
        lock.acquire()
    except Timeout as exc:
        raise CatalogConflict("Catalog update in progress. Retry when it finishes.") from exc
    try:
        yield
    finally:
        lock.release()


def stage_catalog(path, products, *, expected_revision=None):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    revision = digest(products)
    with catalog_writer(path):
        if expected_revision is not None:
            load_catalog(path, expected_revision)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as f:
                temporary = Path(f.name)
                json.dump(products, f, indent=2, ensure_ascii=False, allow_nan=False)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, path)
        finally:
            if temporary:
                temporary.unlink(missing_ok=True)
    return revision


def load_catalog(path, revision):
    try:
        with open(path, encoding="utf-8") as f:
            products = json.load(f)
    except FileNotFoundError as exc:
        raise CatalogConflict("Upload a catalog before indexing.") from exc
    if revision is not None and digest(products) != revision:
        raise CatalogConflict("Another upload replaced this catalog. Upload your file again.")
    return products


def postgres_catalog():
    import config
    if config.CATALOG_MODE == "postgres" and not config.CATALOG_DATABASE_URL:
        raise CatalogConflict("Run python setup_catalog.py before using the PostgreSQL catalog.")
    if config.CATALOG_DATABASE_URL:
        from services.postgres_catalog import Catalog
        return Catalog(config.CATALOG_DATABASE_URL, config.COLLECTION_NAME + "_active")
