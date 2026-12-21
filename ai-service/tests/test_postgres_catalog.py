import os
import uuid

import pytest

from services.catalog.postgres_catalog import CatalogConflict
from services.catalog.postgres_catalog import Catalog


@pytest.fixture
def store():
    url = os.getenv("TEST_CATALOG_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_CATALOG_DATABASE_URL to a disposable PostgreSQL database")
    catalog = Catalog(url, str(uuid.uuid4()))
    catalog.initialize()
    return catalog


def test_retry_after_lost_ack_and_rollback(store):
    first = store.stage([{"id": "1", "price": 1.0, "name": "Laptop ₹"}])
    other = store.stage([{"id": "1", "price": 2.0, "name": "Laptop ₹"}])
    def publish(rows):
        return {"collection": str(rows[0]["price"])}
    with pytest.raises(CatalogConflict):
        store.process(publish, first)
    with store.publisher(), pytest.raises(CatalogConflict):
        store.process(publish, other)
    def fail(rows):
        raise TimeoutError("worker stopped")
    with pytest.raises(TimeoutError):
        store.process(fail, other)
    assert store.status()["state"] == "pending"
    assert store.status()["active"] is None
    with store.connect() as db:
        db.execute("UPDATE catalog_jobs SET available_at=now() WHERE namespace=%s", (store.namespace,))
    assert store.process(publish, retry=True)["revision"] == other
    assert store.status()["attempts"] == 2
    assert store.process(publish, retry=True) is None
    store.stage([{"id": "1", "price": 1.0, "name": "Laptop ₹"}])
    store.process(publish, first)
    assert store.status()["active"] == first
    store.process(publish, other, rollback=True)
    assert store.status()["collection"] == "2.0"


def test_crash_between_publication_and_ack(store):
    revision = store.stage([{"id": "A", "price": 20}])
    published = set()
    def crash(rows):
        published.add(rows[0]["id"])
        raise SystemExit()
    with pytest.raises(SystemExit):
        store.process(crash, revision)
    assert store.status()["state"] == "pending"
    def resume(rows):
        assert rows[0]["id"] in published
        return {"collection": "existing"}
    store.process(resume, retry=True)
    assert store.status()["active"] == revision
    assert store.status()["state"] == "done"


def test_ordered_deltas_removal_reintroduction_and_compaction(store):
    items = [dict(id=store.namespace + str(i), price=i) for i in range(10)]
    original = store.stage(items)
    changed = [dict(items[4], price=30)] + items[5:]
    second = store.stage(changed)
    third = store.stage(changed[::-1])
    with store.connect() as db:
        def writes(revision):
            return db.execute("SELECT count(*) FROM catalog_products WHERE revision=%s", (revision,)).fetchone()[0]
        assert writes(second) == 1 and writes(third) == 0
        assert store.load(db, third) == changed[::-1]
        assert store.load(db, original) == items
        for i in range(15):
            products = [dict(items[0], price=100+i)] + changed
            revision = store.stage(products)
            assert store.load(db, revision) == products
            if i == 6:
                assert writes(revision) == len(products)
        assert store.stage(items) == original
        assert store.load(db, original) == items


def test_read_snapshot_during_overlapping_publication(store):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from services.catalog.postgres_catalog import CatalogConflict
    def stage(number):
        return store.stage([{"id": store.namespace + str(i), "price": number} for i in range(8)])
    original = stage(1)
    store.process(lambda _: {"collection": "old"}, original)
    staged = stage(2)
    entered, release = Event(), Event()
    def slow(rows):
        assert {row["price"] for row in rows} == {2}
        entered.set()
        assert release.wait(30)
        return {"collection": "new"}
    def competing(i):
        if i % 2:
            with pytest.raises(CatalogConflict):
                store.process(slow, staged)
        else:
            head = store.status()
            assert head["collection"] == "old" and head["active"] == original
    with ThreadPoolExecutor(max_workers=12) as pool:
        task = pool.submit(store.process, slow, staged)
        assert entered.wait(10)
        try:
            newer = stage(3)
            list(pool.map(competing, range(100)))
        finally:
            release.set()
        task.result()
    assert store.status()["active"] == staged and store.status()["staged"] == newer
    store.process(lambda _: {"collection": "latest"}, newer)
    assert store.status()["active"] == newer


def test_repeated_failures_and_manual_recovery(store):
    revision = store.stage([{"id": store.namespace, "price": 99}])
    def fail(_):
        raise ConnectionError()
    for _ in range(5):
        with pytest.raises(ConnectionError):
            store.process(fail, revision)
    assert store.status()["state"] == "failed"
    assert store.process(fail, retry=True) is None
    store.process(lambda _: {"collection": "restored"}, revision)
    assert store.status()["active"] == revision


def test_queued_publications_are_idempotent_and_versioned(store):
    first=store.stage([dict(id='a',name='A',price=1)])
    job=store.submit(first)
    assert store.submit(first)==job and store.jobs(job)[0]['state']=='pending'
    second=store.stage([dict(id='a',name='A',price=2)])
    next_id=store.submit(second)
    assert store.jobs(job)[0]['state']=='superseded'
    store.process(lambda rows:dict(collection='updated',indexed=len(rows)),retry=True)
    done=store.jobs(next_id)[0]
    assert done['state']=='done' and done['active'] and done['report']['indexed']==1
