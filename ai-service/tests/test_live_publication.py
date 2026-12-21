"""Opt-in integration test. All collections use a fresh local namespace."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from threading import Event
import uuid

from fastapi.testclient import TestClient
import pytest
from qdrant_client import QdrantClient, models

import config
from main import app
from services.catalog.postgres_catalog import postgres_catalog
from services.catalog import catalog_index
from services.infra import llm_service
from services.catalog import qdrant_store as store
from services.infra import search_metrics
from services.search import snapshot as snapshots


def test_parallel_reads_with_unavailable_cache(monkeypatch):
    url = os.getenv("TEST_CATALOG_DATABASE_URL")
    port = os.getenv("TEST_QDRANT_PORT")
    if not port or not url:
        pytest.skip("Requires disposable local Qdrant and PostgreSQL")
    db = QdrantClient(host="127.0.0.1", port=int(port))
    name = "publication_test_" + uuid.uuid4().hex
    monkeypatch.setattr(config, "COLLECTION_NAME", name)
    monkeypatch.setattr(config, "CATALOG_DATABASE_URL", url)
    monkeypatch.setattr(store, "ALIAS", name + "_active")
    monkeypatch.setattr(store, "database", lambda: db)
    monkeypatch.setattr(llm_service, "_client", None)
    monkeypatch.setenv("SEARCH_RERANK", "0")
    monkeypatch.setenv("SEARCH_REDIS_URL", "redis://127.0.0.1:1/0")
    search_metrics.client.cache_clear()
    catalog = postgres_catalog()
    catalog.initialize()
    published = Event()
    entered = Event()
    release = Event()
    original = catalog_index.publish_products

    def delayed(rows):
        entered.set()
        assert release.wait(30)
        result = original(rows)
        published.set()
        return result

    try:
        with TestClient(app) as api, ThreadPoolExecutor(max_workers=9) as pool:
            def upload(price):
                rows = [dict(id=str(i), name=f"Dell Laptop {i}", price=price) for i in range(40)]
                res = api.post("/ingest", files={"file": ("data.json", json.dumps(rows))})
                assert res.status_code == 200
                return res.json()["revision"]

            def search(_):
                res = api.post("/search", json={"query": "Dell laptop under 60000"})
                assert res.status_code == 200
                body = res.json()
                assert body["count"] == 5 and not body["cache_hit"]
                assert body["ranking"] == "hybrid"
                assert len({r["product_id"] for r in body["results"]}) == 5
                prices = {r["price"] for r in body["results"]}
                assert len(prices) == 1
                return body["version"], prices.pop()

            first = catalog.process(original, upload(41000))
            second = upload(42000)
            task = pool.submit(catalog.process, delayed, second)
            assert entered.wait(10)
            before = list(pool.map(search, range(8)))
            release.set()
            mixed = list(pool.map(search, range(84)))
            updated = task.result()
            assert published.is_set()
            after = list(pool.map(search, range(8)))
            old = (first["collection"], 41000)
            new = (updated["collection"], 42000)
            assert before == [old] * 8 and after == [new] * 8
            assert set(mixed) <= {old, new}
            assert updated["embedded"] == 0
            assert api.get("/search/stats").json()["process_cache_errors"] >= 100
    finally:
        release.set()
        snapshots.clear_snapshots()
        search_metrics.client.cache_clear()
        if store.current(db):
            db.update_collection_aliases(change_aliases_operations=[
                models.DeleteAliasOperation(delete_alias=models.DeleteAlias(alias_name=store.ALIAS))])
        for c in db.get_collections().collections:
            if c.name.startswith(name + "_v_"):
                db.delete_collection(c.name)
        db.close()
