import json
import numpy as np
import pytest
from fastapi.testclient import TestClient
from qdrant_client import QdrantClient

from services.catalog import catalog_index
from services.catalog import parser_service
from services.catalog import qdrant_store as store
from services.infra import search_metrics
from services.search import snapshot as snapshots
from services.search.query_plan import constraints
from services.search.ranking import BM25, fuse, matches, normalize, point_id
from services.search.ranking_policy import RankingPolicy
from main import app

PRODUCT = dict(id="a", name="HP Pavilion", category="Laptop", brand="HP", price=50000,
               specs={"ram": "16 GB DDR4", "storage": "512GB SSD"}, rating=4.2)


class Encoder:
    def encode(self, docs, **kwargs):
        return np.array([[1.0, *([0.] * 383)] for _ in docs])


@pytest.fixture
def db():
    client = QdrantClient(":memory:")
    try:
        yield client
    finally:
        client.close()


def test_catalog_preserves_distinct_ids():
    rows = [dict(PRODUCT, id=key) for key in ("001", "1", "2", "a")]
    assert len({point_id(p) for p in rows}) == len(rows)


def test_upload_identity_and_atomicity(catalog_db):
    parse = parser_service.parse_and_save_catalog

    def saved(revision):
        with catalog_db.connect() as db:
            return catalog_db.load(db, revision)
    first_revision = parse("data.csv", b"id,name,price,ram\n001,One,100,16GB\n,Two,125,8GB\n3,Bad,invalid,1GB")["revision"]
    a, b = saved(first_revision)
    assert a["id"] == "001" and a["rating"] is None
    second_revision = parse("data.csv", b"id,name,price,ram\n,Two,125,8GB\n001,One,120,16GB")["revision"]
    second, first = saved(second_revision)
    assert a["id"] == first["id"] and b["id"] == second["id"]
    revision = parse("data.json", json.dumps([PRODUCT]).encode())["revision"]
    assert saved(revision)[0]["specs"] == PRODUCT["specs"]
    with pytest.raises(ValueError):
        parse("data.json", json.dumps([PRODUCT, dict(PRODUCT, price=20)]).encode())
    assert catalog_db.status()["staged"] == revision


@pytest.mark.parametrize("query,expected", [
    ("HP laptop under ₹50,000", False), ("HP up to 50k", True),
    ("dell laptop", False), ("hp laptop 16gb ram 512 gb ssd", True),
    ("8 GB RAM", False), ("above 4.5 stars", False), ("laptop between 40k and 51k", True),
    ("phone under 60000", False), ("under 50001", True), ("1TB SSD", False),
])
def test_strict_filters(query, expected):
    assert matches(normalize(PRODUCT), constraints(query)) == expected


def test_soft_preferences_and_noisy_hints():
    assert constraints("HP laptop under 45k", {"max_price": 99999, "weight": "lightweight",
                                               "battery": "good", "brand": ["HP"]})["max_price"] == 45000
    assert matches(normalize(PRODUCT), constraints("lightweight", {"weight": "lightweight"}))


def test_bm25_and_fusion():
    lex = BM25({"a": "HP Pavilion", "b": "ThinkPad", "c": "HP printer"})
    assert lex.rank("Pavilion", {"a", "c"}, 2) == ["a"]
    assert lex.rank("HP", {"c"}, 2) == ["c"]
    assert fuse(["a","b"], ["c","b"])[0] == ["b", "a", "c"]


def test_snapshot_reuse_changes_deletes_and_failed_publish(db):
    rows = [PRODUCT, dict(PRODUCT, id="b"), dict(PRODUCT, id="c")]
    first = catalog_index.publish(db, rows, Encoder())
    assert first["indexed"] == first["embedded"] == 3
    assert catalog_index.publish(db, rows[::-1], Encoder())["embedded"] == 0
    updated = [dict(PRODUCT, price=22000), dict(PRODUCT, id="b", name="HP Victus")]
    second = catalog_index.publish(db, updated, Encoder())
    assert second["reused"] == second["embedded"] == 1
    assert second["collection"] != first["collection"]
    assert db.count(store.current(db)).count == 2
    class Broken:
        def encode(self, *args, **kwargs):
            raise RuntimeError("interrupted")
    with pytest.raises(RuntimeError):
        catalog_index.publish(db, [dict(PRODUCT, name="HP Z")], Broken())
    assert store.current(db) == second["collection"]
    s = snapshots.Snapshot(db, store.current(db))
    assert len(s.retrieve("hp", {"max_price": 23000}, 5, model=Encoder())) == 1
    assert s.retrieve("hp", {"max_price": 1}, 5, model=Encoder()) == []


def test_retired_versions_are_collected_but_the_previous_one_stays(db, monkeypatch):
    monkeypatch.setattr(store, "database", lambda: db)
    monkeypatch.setattr(store, "encoder", lambda: Encoder())
    rows = [dict(PRODUCT, id=str(i), name=f"HP {i}") for i in range(10)]
    names = []
    for round_ in range(4):
        rows = [dict(r, price=r["price"] + round_ + 1) for r in rows]  # Every product changes: full snapshots.
        report = catalog_index.publish_products(rows)
        names.append(report["collection"])
        live = {c.name for c in db.get_collections().collections}
        assert live == set(names[-2:])  # Active and previous only.
    # A delta layer keeps the parent it builds on, even beyond the previous version.
    delta = catalog_index.publish_products([dict(rows[0], price=1)] + rows[1:])
    assert delta["mode"] == "delta"
    live = {c.name for c in db.get_collections().collections}
    assert {delta["collection"], names[-1]} <= live
    assert catalog_index.lineage(db, delta["collection"]) == [delta["collection"], names[-1]]
    assert len(snapshots.Snapshot(db, store.current(db)).products) == 10


def test_search_endpoint_and_cache(db, monkeypatch):
    from services.search import search_service
    cache = {}
    monkeypatch.setattr(search_metrics, "read", cache.get)
    monkeypatch.setattr(search_metrics, "save", lambda key, value: cache.update({key: json.loads(json.dumps(value))}))
    monkeypatch.setattr(search_service, "parse_query_with_llm", lambda q: {})
    monkeypatch.setattr(search_service, "generate_bulk_explanations", lambda q, p: {})
    monkeypatch.setenv("SEARCH_RERANK", "0")
    monkeypatch.setattr(store, "database", lambda: db)
    monkeypatch.setattr(store, "encoder", Encoder)
    catalog_index.publish(db, [PRODUCT], Encoder())
    with TestClient(app) as client:
        def get(query):
            response = client.post("/search", json={"query": query})
            assert response.status_code == 200
            return response.json()
        assert get("HP under 5k")["count"] == 0
        assert not get("HP Pavilion")["cache_hit"]
        assert get("HP Pavilion")["cache_hit"]
        catalog_index.publish(db, [dict(PRODUCT, price=1)], Encoder())
        assert get("HP under 5k")["count"] == 1
        assert client.post("/search", json={"query": "x", "top_k": 9999}).status_code == 422
        assert client.get("/search/stats").json()["cache_hits"] >= 1


def test_ranking_metrics_partial_and_perfect():
    from tools.evaluate import measures
    assert measures(["a", "b"], {"a", "b"}, 2) == {"precision": 1, "recall": 1, "ndcg": 1}
    m = measures(["b", "a"], {"a", "x", "y"}, 2)
    assert m["precision"] == .5 and m["recall"] == 1/3 and 0 < m["ndcg"] < .5


def test_no_dropped_budget_on_llm_failure():
    assert constraints("under ₹1.2 lakh", None)["max_price"] == 120000
    assert not matches(normalize(PRODUCT), constraints("above 4.2 rating"))
    assert not matches(normalize(PRODUCT), constraints("4.4+ stars"))
    assert constraints("HP or Lenovo laptops under 50k")["brands"] == ["HP", "Lenovo"]
    assert constraints("laptop with 128GB RAM")["ram"] == "128GB"


def test_cache_failure_does_not_block_search(monkeypatch):
    from redis import RedisError
    def unavailable():
        raise RedisError()
    monkeypatch.setattr(search_metrics, "client", unavailable)
    assert search_metrics.read("sample") is None
    search_metrics.save("sample", [])


def test_multi_category_import_retains_latest_observation(tmp_path):
    import csv
    from tools.build_catalog import combine, SOURCES
    for source in SOURCES:
        with (tmp_path / f"flipkart_{source}.csv").open("w") as out:
            writer = csv.writer(out)
            writer.writerow(["Title", "Timestamp", "Product URL", "Price"])
            for stamp, price in [("2025-01-02", "99"), ("2025-01-01", "120")]:
                writer.writerow(["Item", stamp, "https://example.org/?pid=" + source, price])
    observations, rows = combine(tmp_path)
    assert observations == 6 and len(rows) == 3
    assert all(row["Price"] == "99" for row in rows)


def test_reranking_reorders_eligible_candidates(db):
    catalog_index.publish(db, [PRODUCT, dict(PRODUCT, id="b", name="HP Laptop")], Encoder())
    s = snapshots.Snapshot(db, store.current(db))
    class Ranker:
        def predict(self, pairs, **kwargs):
            return [1 if "Pavilion" in text else 2 for _, text in pairs]
    result = s.retrieve("Pavilion", {}, 1, model=Encoder(), cross_encoder=Ranker())
    assert result[0]["id"] == "b"


def test_delta_chain_pinned_reads_deletes_reinsert_and_compaction(db):
    rows = [dict(PRODUCT, id=str(i), name=f"Model {i}") for i in range(10)]
    first = catalog_index.publish(db, rows, Encoder())
    old = snapshots.Snapshot(db, first["collection"])
    removed = rows.pop()
    rows[0]["price"] = 22000
    result = catalog_index.publish(db, rows, Encoder())
    assert result["mode"] == "delta" and result["written"] == 2 and result["embedded"] == 0
    assert db.count(store.current(db)).count == 2
    assert len(old.retrieve("Model", {}, 10, model=Encoder())) == 10
    assert not old.retrieve("Model", {"max_price": 23000}, 10, model=Encoder())
    new = snapshots.Snapshot(db, store.current(db))
    hits = new.retrieve("Model", {}, 10, model=Encoder())
    assert len(hits) == 9 and all(p["id"] != removed["id"] for p in hits)
    assert new.retrieve("Model", {"max_price": 23000}, 10, model=Encoder())[0]["price"] == 22000
    rows.append(removed)
    assert catalog_index.publish(db, rows, Encoder())["written"] == 1
    for _ in range(3):
        rows[0]["price"] += 1
        result = catalog_index.publish(db, rows, Encoder())
    assert result["mode"] == "full" and result["embedded"] == 0
    assert len(snapshots.Snapshot(db, store.current(db)).products) == 10
    assert len(new.retrieve("Model", {}, 10, model=Encoder())) == 9


def test_delete_only_delta_and_unchanged_publish(db):
    rows = [dict(PRODUCT, id=str(i)) for i in range(5)]
    catalog_index.publish(db, rows, Encoder())
    result = catalog_index.publish(db, rows[1:], Encoder())
    assert result["written"] == result["removed"] == 1
    assert catalog_index.publish(db, rows[1:], Encoder())["written"] == 0
    assert len(snapshots.Snapshot(db, store.current(db)).retrieve("hp", {}, 5, model=Encoder())) == 4


def test_analytics_window_and_percentiles(monkeypatch):
    now = 100000
    monkeypatch.setattr(search_metrics.time, "time", lambda: now)
    search_metrics.observe(0, False, 200)
    now += 86401
    search_metrics.observe(5, True, 10)
    search_metrics.observe(0, False, 30)
    search_metrics.observe(None, False, 1, "failed")
    stats = search_metrics.report()
    assert stats["searches"] == 2 and stats["failures"] == 1
    assert stats["cache_hits"] == stats["empty_results"] == 1
    assert stats["p95_ms"] == 30 and len(stats["hourly"]) == 24
    assert stats["hourly"][-1]["searches"] == 2 and stats["hourly"][-1]["failures"] == 1


def test_analytics_failure_does_not_break_search(tmp_path, monkeypatch):
    monkeypatch.setenv("SEARCH_METRICS_PATH", str(tmp_path))
    search_metrics.observe(5, False, 20)
    with TestClient(app) as client:
        assert client.get("/search/stats").status_code == 503


def test_judgments_are_blinded_complete_and_versioned(tmp_path):
    from tools.judgments import score, export_pool
    from types import SimpleNamespace
    snapshot = SimpleNamespace(name="v1", products={"a": PRODUCT, "b": PRODUCT}, docs={"a": "a", "b": "b"})
    export_pool(tmp_path / "pool", snapshot, {"q": {"first": ["a", "b"], "second": ["b", "a"]}})
    ratings, runs = (json.loads((tmp_path / "pool" / f"{key}.json").read_text())
                     for key in ("ratings", "rankings"))
    assert "first" not in json.dumps(ratings)
    with pytest.raises(ValueError):
        score(ratings, runs)
    for c in ratings["data"][0]["candidates"]:
        c["grade"] = 3 if c["id"] == "a" else 0
    scores = score(ratings, runs)["pooled_ndcg_at_5"]
    assert scores["first"] == 1 and scores["second"] < 1
    with pytest.raises(ValueError):
        score(dict(ratings, catalog="v2"), runs)


def test_groq_payloads_and_fallback_without_network(monkeypatch):
    import httpx
    import groq
    from services.infra import llm_service as llm
    from tools.verify_groq import main as verify
    answers = iter([{"max_price": 50000, "brand": "HP"}, {"0": "A", "1": "B"},
                    {"best_value": "HP Sample A", "best_performance": "HP Sample B", "verdict": "A costs less."}])

    def mock(request):
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"object": "list", "data": [{"id": llm.GROQ_MODEL}]})
        payload = json.loads(request.content)
        assert payload["response_format"] == {"type": "json_object"}
        answer = next(answers, None)
        if answer is None:
            return httpx.Response(401, json={"error": {"message": "unauthorized"}})
        return httpx.Response(200, json={"id": "fixture", "object": "chat.completion", "created": 0,
            "model": llm.GROQ_MODEL, "choices": [{"index": 0, "finish_reason": "stop",
            "message": {"role": "assistant", "content": json.dumps(answer)}}]})

    with httpx.Client(transport=httpx.MockTransport(mock)) as http:
        monkeypatch.setattr(llm, "_client", groq.Groq(api_key="local-fixture", http_client=http))
        verify()
        assert llm.parse_query_with_llm("phone")["brand"] is None


def test_debug_trace_matches_shared_retrieval(db, monkeypatch):
    from routers import search
    from services.search import search_service

    class Reverse:
        def predict(self, pairs, **kwargs):
            return list(range(len(pairs)))

    rows = [PRODUCT, dict(PRODUCT, id="b", name="HP Laptop"),
            dict(PRODUCT, id="c", price=55000), dict(PRODUCT, id="d", brand="Dell", price=65000)]
    result = catalog_index.publish(db, rows, Encoder())
    index = snapshots.Snapshot(db, result["collection"])
    monkeypatch.setattr(search, "active_snapshot", lambda: index)

    monkeypatch.setattr(search_service, "active_snapshot", lambda: index)
    monkeypatch.setattr(store, "encoder", Encoder)
    monkeypatch.setattr(search_service, "reranker", Reverse)
    def forbidden(*args):
        pytest.fail("Debug runs must stay local and uncached")
    for method in ("read", "save", "observe"):
        monkeypatch.setattr(search_metrics, method, forbidden)
    monkeypatch.setattr(search_service, "parse_query_with_llm", forbidden)
    client = TestClient(app)
    query = "HP laptop under 55000"
    for rerank in (False, True):
        response = client.post("/search/debug", json={"query": query, "rerank": rerank})
        assert response.status_code == 200
        data = response.json()
        assert data["size"] == 4 and data["eligible"] == 2
        assert data["rejections"]["max_price"]["actual"] == 55000
        assert data["rejections"]["brand"]["count"] == 1
        assert all(v >= 0 for v in data["timings"].values())
        assert ("Reranking" in data["timings"]) == rerank
        ranks = data["ranks"]
        for strategy in ("keyword", "dense", "hybrid"):
            expected = index.retrieve(query, constraints(query), 5, strategy)
            assert [r["id"] for r in ranks[strategy]] == [p["product_id"] for p in expected]
        assert len(data["products"]) == 2
        if rerank:
            assert [r["id"] for r in ranks["reranked"]] == [r["id"] for r in reversed(ranks["hybrid"])]
        else:
            assert ranks["reranked"] == []
    empty = client.post("/search/debug", json={"query": "under 100"}).json()
    assert empty["eligible"] == 0 and not any(empty["ranks"].values())
    assert "Embedding" not in empty["timings"]
    assert client.post("/search/debug", json={"query": " "}).status_code == 400
    assert client.post("/search/debug", json={"query": query, "top_k": 21}).status_code == 422


def test_degraded_keyword_search_never_cached(db, monkeypatch):
    from routers import search
    from services.search import search_service
    catalog_index.publish(db, [PRODUCT, dict(PRODUCT, id="b", price=60000)], Encoder())
    index = snapshots.Snapshot(db, store.current(db))
    monkeypatch.setattr(search, "active_snapshot", lambda: index)

    monkeypatch.setattr(search_service, "active_snapshot", lambda: index)
    monkeypatch.setattr(search_service, "parse_query_with_llm", lambda q: {})
    monkeypatch.setattr(search_service, "generate_bulk_explanations", lambda q, p: {})
    monkeypatch.setattr(search_metrics, "read", lambda key: None)
    monkeypatch.setattr(search_metrics, "save", lambda *args: pytest.fail("Cached degraded results"))
    monkeypatch.setattr(store, "encoder", Encoder)
    def unavailable(*args):
        raise TimeoutError
    monkeypatch.setattr(index, "neighbors", unavailable)
    client = TestClient(app)
    result = client.post("/search", json={"query": "HP Pavilion under 55k"}).json()
    assert result["ranking"] == "keyword" and result["count"] == 1
    assert result["results"][0]["price"] == 50000
    monkeypatch.setattr(search, "active_snapshot", unavailable)

    monkeypatch.setattr(search_service, "active_snapshot", unavailable)
    assert client.post("/search", json={"query": "HP"}).status_code == 503


def test_recommendations_reject_stale_and_respect_constraints(db, monkeypatch):
    from routers import recommendations
    seed = dict(PRODUCT, specs={"mpn": "HP-1"})
    rows = [seed, dict(seed, id="seller2", price=49999),
            dict(PRODUCT, id="b", price=48000), dict(PRODUCT, id="c", price=52000),
            dict(PRODUCT, id="d", price=40000, category="phone"),
            dict(PRODUCT, id="e", price=41000, brand="Dell")]
    catalog_index.publish(db, rows, Encoder())
    latest = catalog_index.publish(db, [dict(seed, price=51000)] + rows[1:], Encoder())
    index = snapshots.Snapshot(db, latest["collection"])
    monkeypatch.setattr(recommendations, "active_snapshot", lambda: index)
    client = TestClient(app)
    body = {"version": index.name, "product_id": point_id(seed), "query": "Laptop except Dell"}
    def post(**changes):
        return client.post("/recommendations", json={**body, **changes})
    assert post(version="old").status_code == 409
    assert post(product_id="missing").status_code == 404
    assert {item["id"] for item in post().json()["results"]} == {"b", "c"}
    cheaper = post(cheaper=True).json()["results"]
    assert len(cheaper) == 1 and cheaper[0]["saving"] == 3000


def test_catalog_overview(db, monkeypatch):
    from routers import catalog
    catalog_index.publish(db, [PRODUCT, dict(PRODUCT, id="b")], Encoder())
    index = snapshots.Snapshot(db, store.current(db))
    monkeypatch.setattr(catalog, "active_snapshot", lambda: index)
    report = TestClient(app).get("/catalog/overview").json()
    assert report["count"] == 2 and report["categories"] == [{"name": "Laptop", "count": 2}]


def test_fast_filter_path_matches_trace_across_layers(db):
    from services.search.search_trace import SearchTrace
    rows = [dict(PRODUCT, id=str(i), brand="Dell" if i < 3 else "HP") for i in range(12)]
    catalog_index.publish(db, rows, Encoder())
    catalog_index.publish(db, [dict(rows[0], brand="HP")] + rows[2:], Encoder())
    index = snapshots.Snapshot(db, store.current(db))
    for text in ["laptop", "Dell laptop", "HP laptop", "HP under 51000", "laptop except Dell", "tablet"]:
        results = index.retrieve(text, constraints(text), 20, model=Encoder())
        assert results == index.retrieve(text, constraints(text), 20, model=Encoder(), trace=SearchTrace())
        assert len({p["product_id"] for p in results}) == len(results)
        assert all(p["id"] != "1" for p in results)


def test_malformed_cache_and_model_failure(db, monkeypatch):
    from routers import search
    from services.search import search_service
    catalog_index.publish(db, [PRODUCT], Encoder())
    index = snapshots.Snapshot(db, store.current(db))
    monkeypatch.setattr(search, "active_snapshot", lambda: index)

    monkeypatch.setattr(search_service, "active_snapshot", lambda: index)
    monkeypatch.setattr(search_service, "parse_query_with_llm", lambda q: {})
    monkeypatch.setattr(search_service, "generate_bulk_explanations", lambda q, rows: {})
    monkeypatch.setattr(search_metrics, "read", lambda key: {"results": ["invalid"]})
    def offline():
        raise OSError("model unavailable")
    monkeypatch.setattr(store, "encoder", offline)
    result = TestClient(app).post("/search", json={"query": "laptop under 60k"}).json()
    assert result["ranking"] == "keyword" and not result["cache_hit"]
    assert result["count"] == 1

def test_browse_pages_and_category_totals(db, monkeypatch):
    from routers import catalog
    rows = [dict(PRODUCT, id=f"demo-{i:02}") for i in range(14)]
    rows[-1]["category"] = "Phone"
    catalog_index.publish(db, rows, Encoder())
    index = snapshots.Snapshot(db, store.current(db))
    monkeypatch.setattr(catalog, "active_snapshot", lambda: index)
    client = TestClient(app)
    first = client.get("/catalog/overview").json()
    assert first["demo"] and first["total"] == 14 and len(first["preview"]) == 12
    last = client.get("/catalog/overview?category=Laptop&offset=12").json()
    assert last["total"] == 13 and [p["id"] for p in last["preview"]] == ["demo-12"]
    assert client.get("/catalog/overview?category=missing").json()["total"] == 0
    assert client.get("/catalog/overview?offset=-1").status_code == 422


def test_decision_snapshot_guard_and_exact_panel(db, monkeypatch):
    from routers import decisions
    catalog_index.publish(db, [dict(PRODUCT, description="14-inch OLED laptop")], Encoder())
    index = snapshots.Snapshot(db, store.current(db))
    monkeypatch.setattr(decisions, "active_snapshot", lambda: index)
    client = TestClient(app)
    request = dict(category="laptop", goals={"display": dict(op="eq", target="OLED", locked=True)})
    assert client.post("/decisions", json=dict(request, version="old")).status_code == 409
    answer = client.post("/decisions", json=dict(request, version=index.name)).json()
    assert answer["exact"] == 1 and answer["version"] == index.name
    assert answer["options"][0]["product"]["specs"]["display"] == "OLED"


def test_signals_cover_candidates_from_every_layer(db):
    class Axis:
        def encode(self, texts, **kwargs):
            return np.array([[1.0, float("Two" in text), *([0.] * 382)] for text in texts])

    rows = [dict(PRODUCT, id=str(i), name=f"HP {word}") for i, word in enumerate(["One", "Two", "Three"])]
    catalog_index.publish(db, rows, Axis())
    report = catalog_index.publish(db, [dict(rows[0], price=1), *rows[1:]], Axis())
    assert report["mode"] == "delta"
    index = snapshots.Snapshot(db, report["collection"])
    order = [normalize(row)["product_id"] for row in rows]
    vector = Axis().encode(["HP"])[0].tolist()
    # A score the vector search already returned is reused. The rest are read from both layers.
    signals = index.signals("two", vector, order, {order[2]: 0.5})
    assert [round(signals[pid][1], 3) for pid in order] == [1.0, 0.707, 0.5]
    assert signals[order[1]][0] > 0 == signals[order[0]][0]
    policy = RankingPolicy("learned", 0, 0, None)
    hits = index.retrieve("two", {}, 3, model=Axis(), policy=policy)
    assert policy.reason == "lambdamart" and len(hits) == 3
