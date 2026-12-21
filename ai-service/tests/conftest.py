import os
import uuid

import pytest


@pytest.fixture(autouse=True)
def isolated_metrics(tmp_path, monkeypatch):
    monkeypatch.setattr("config.CATALOG_DATABASE_URL", "")
    monkeypatch.setenv("SEARCH_METRICS_PATH", str(tmp_path / "metrics.sqlite3"))


@pytest.fixture(autouse=True)
def no_loaded_catalog():
    from services.search import snapshot
    snapshot.clear_snapshots()


@pytest.fixture
def catalog_db(monkeypatch):
    """A catalog in a disposable PostgreSQL database with its own namespace. Skips without one."""
    url = os.getenv("TEST_CATALOG_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_CATALOG_DATABASE_URL to a disposable PostgreSQL database")
    monkeypatch.setattr("config.CATALOG_DATABASE_URL", url)
    monkeypatch.setattr("config.COLLECTION_NAME", "test_" + uuid.uuid4().hex)
    from services.catalog.postgres_catalog import postgres_catalog
    catalog = postgres_catalog()
    catalog.initialize()
    return catalog
