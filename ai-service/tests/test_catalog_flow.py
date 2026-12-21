import pytest
from fastapi.testclient import TestClient

from main import app
from services.infra import llm_service


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(llm_service, "_client", None)
    with TestClient(app) as client:
        yield client


def staged(catalog, revision):
    with catalog.connect() as db:
        return catalog.load(db, revision)


def test_stale_revision_cannot_be_published(client, catalog_db):
    def upload(name):
        return client.post("/ingest", files={"file": ("test.CSV", f"name,price\n{name},100")})
    a = upload("First").json()
    b = upload("Second").json()
    assert a["revision"] != b["revision"]
    assert client.post("/jobs", json={"revision": a["revision"]}).status_code == 409
    assert client.post("/jobs", json={"revision": "invalid"}).status_code == 422
    with catalog_db.publisher():
        assert client.post("/jobs", json={"revision": b["revision"]}).status_code == 409
    assert client.post("/jobs", json={"revision": b["revision"]}).status_code == 202
    assert staged(catalog_db, b["revision"])[0]["name"] == "Second"


def test_counts_and_failed_ingest_preserve_catalog(client, catalog_db, monkeypatch):
    from routers import ingest
    def upload(content):
        return client.post("/ingest", files={"file": ("test.JSON", content)})
    report = upload(b'[{"name":"A","price":0},{"name":"A","price":0},{"name":[],"price":8}]').json()
    assert report["count"] == report["invalid_rows"] == report["duplicates"] == 1
    for content in [b'[]', b'bad', b'[{"price":5,"name":"A","brand":["A","B"]}]']:
        assert upload(content).status_code == 400
    monkeypatch.setattr(ingest, "MAX_BYTES", 10)
    assert upload(b'x' * 11).status_code == 413
    assert catalog_db.status()["staged"] == report["revision"]
    assert len(staged(catalog_db, report["revision"])) == 1


def test_offline_comparison(client):
    a = {"name": "A", "price": 100}
    b = {"name": "B", "price": 120}
    def compare(*rows):
        return client.post("/compare", json={"products": rows})
    summary = compare(a, b).json()["summary"]
    assert summary["source"] == "catalog" and "₹20.00" in summary["verdict"]
    assert not summary["best_performance"]
    assert compare(a).status_code == 422
    assert compare(a, dict(b, price=-1)).status_code == 422


def test_catalog_categories_are_inferred(client, catalog_db):
    report = client.post("/ingest", files={"file": (
        "items.csv", "name,price,category\nWireless Headphones,900,\nDell X,1000,Laptops"
    )}).json()
    assert [p["category"] for p in staged(catalog_db, report["revision"])] == ["headphone", "laptop"]


def test_jobs_need_a_database(client):
    assert client.get("/jobs").status_code == 503
