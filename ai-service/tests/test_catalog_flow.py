import pytest
from fastapi.testclient import TestClient

from main import app
from services import parser_service, vector_service, llm_service, catalog_store


@pytest.fixture
def client(tmp_path, monkeypatch):
    path = tmp_path / "current_catalog.json"
    monkeypatch.setattr(parser_service, "CATALOG_PATH", path)
    monkeypatch.setattr(vector_service.config, "CATALOG_PATH", path)
    monkeypatch.setattr(llm_service, "_client", None)
    with TestClient(app) as client:
        yield client


def test_stale_upload_never_reaches_encoder(client, monkeypatch):
    def upload(name):
        return client.post("/ingest", files={"file": ("test.CSV", f"name,price\n{name},100")})
    a = upload("First").json()
    b = upload("Second").json()
    assert a["revision"] != b["revision"]
    monkeypatch.setattr(vector_service, "database", lambda: pytest.fail("Accessed the database"))
    assert client.post("/embed", json={"revision": a["revision"]}).status_code == 409
    assert client.post("/embed", json={"revision": "invalid"}).status_code == 422
    with catalog_store.catalog_writer(parser_service.CATALOG_PATH):
        assert upload("Third").status_code == 409
        assert client.post("/embed", json={"revision": b["revision"]}).status_code == 409
    assert catalog_store.load_catalog(parser_service.CATALOG_PATH, b["revision"])[0]["name"] == "Second"


def test_counts_and_failed_ingest_preserve_file(client, monkeypatch):
    from routers import ingest
    def upload(content):
        return client.post("/ingest", files={"file": ("test.JSON", content)})
    report = upload(b'[{"name":"A","price":0},{"name":"A","price":0},{"name":[],"price":8}]').json()
    assert report["count"] == report["invalid_rows"] == report["duplicates"] == 1
    for content in [b'[]', b'bad', b'[{"price":5,"name":"A","brand":["A","B"]}]']:
        assert upload(content).status_code == 400
    monkeypatch.setattr(ingest, "MAX_BYTES", 10)
    assert upload(b'x'*11).status_code == 413
    assert len(catalog_store.load_catalog(parser_service.CATALOG_PATH, report["revision"])) == 1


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


def test_catalog_categories_and_migration_conflict(client):
    report = client.post("/ingest", files={"file": (
        "items.csv", "name,price,category\nWireless Headphones,900,\nDell X,1000,Laptops"
    )}).json()
    path = parser_service.CATALOG_PATH
    rows = catalog_store.load_catalog(path, report["revision"])
    assert [p["category"] for p in rows] == ["headphone", "laptop"]
    new_revision = catalog_store.stage_catalog(path, rows[:1])
    with pytest.raises(catalog_store.CatalogConflict):
        catalog_store.stage_catalog(path, rows, expected_revision=report["revision"])
    assert catalog_store.load_catalog(path, new_revision) == rows[:1]
