"""The vectorized paths must agree with the reference implementations on every product."""
import math
import random
import threading
import time
from collections import Counter, defaultdict
from heapq import nsmallest

import pytest

from services.search.eligibility import Columns
from services.search.ranking import BM25, first_failure, normalize, words

BRANDS = ["HP", "Dell", "Lenovo", "Asus", "hp", ""]
RAMS = ["8GB", "16 GB", "32GB", "1TB", "", None, "lots", "4096 MB"]
DISPLAYS = ["OLED", "IPS", "oled", "", None]
WEIGHTS = ["1.2kg", "1300 g", "2.5 lbs", "heavy", None, "1.28kg"]
BATTERIES = ["5000mAh", "4 Ah", "long", None]


def catalog(size, seed):
    rng = random.Random(seed)
    rows = {}
    for i in range(size):
        specs = {"ram": rng.choice(RAMS), "storage": rng.choice(RAMS), "display": rng.choice(DISPLAYS),
                 "weight": rng.choice(WEIGHTS), "battery": rng.choice(BATTERIES)}
        row = normalize({"id": f"p{i}", "name": f"{rng.choice(BRANDS)} Model {rng.randrange(40)}",
                         "brand": rng.choice(BRANDS), "category": rng.choice(["laptop", "phone", "Laptop"]),
                         "price": rng.choice([rng.randrange(10000, 100000), None, 55000.0, float("inf")]),
                         "rating": rng.choice([3.5, 4.0, 4.5, None]), "specs": specs})
        rows[row["product_id"]] = row
    return rows


def random_filters(rng):
    filters = {}
    for key, pool in (("min_price", [20000, 55000, 80000]), ("max_price", [30000, 55000, 90000]),
                      ("min_rating", [3.5, 4.5]), ("max_rating", [4.0]), ("min_ram", [8, 16, 1024]),
                      ("max_ram", [16, 32]), ("min_storage", [8]), ("max_storage", [1024]),
                      ("min_weight", [1000]), ("max_weight", [1300, 2000]), ("min_battery", [4000]),
                      ("max_battery", [5000]), ("ram", ["16GB", "8 GB", "lots", "4GB"]),
                      ("storage", ["1TB", "8GB"]), ("weight", ["1.28kg", "heavy"]),
                      ("battery", ["long"]), ("display", ["OLED", "IPS", "oled"]),
                      ("brand", ["HP", "hp", "Nope"]), ("category", ["laptop", "Phone"]),
                      ("brands", [["HP", "dell"], ["nobody"]]), ("excluded_brands", [["HP"], ["Dell", "Asus"]])):
        if rng.random() < .25:
            filters[key] = rng.choice(pool)
            if key.startswith(("min_", "max_")) and key[4:] in ("price", "rating", "ram") and rng.random() < .5:
                filters[key + "_exclusive"] = True
    return filters


@pytest.mark.parametrize("seed", range(6))
def test_vectorized_mask_matches_first_failure(seed):
    products = catalog(400, seed)
    columns = Columns(list(products), products)
    rng = random.Random(seed)
    for _ in range(150):
        filters = random_filters(rng)
        expected = {pid for pid, row in products.items() if first_failure(row, filters) is None}
        assert columns.ids_where(columns.mask(filters)) == expected, filters


def legacy_scores(documents, query, eligible, limit):
    postings, lengths = defaultdict(list), {}
    for pid, text in documents.items():
        tokens = words(text)
        lengths[pid] = len(tokens)
        for token, count in Counter(tokens).items():
            postings[token].append((pid, count))
    average = sum(lengths.values()) / max(1, len(documents)) or 1
    scores = Counter()
    for token in sorted(set(words(query))):
        posting = postings.get(token, ())
        idf = math.log(1 + (len(documents) - len(posting) + .5) / (len(posting) + .5))
        for pid, freq in posting:
            if pid in eligible:
                scores[pid] += idf * freq * 2.2 / (freq + 1.2 * (.25 + .75 * lengths[pid] / average))
    return {pid: scores[pid] for pid in nsmallest(limit, scores, key=lambda pid: (-scores[pid], pid))}


@pytest.mark.parametrize("seed", range(4))
def test_numpy_bm25_matches_reference_including_ties(seed):
    rng = random.Random(seed)
    vocabulary = ["laptop", "hp", "dell", "oled", "16gb", "ssd", "pro", "air", "silver"]
    items = [(f"id{i:03d}", " ".join(rng.choices(vocabulary, k=rng.randrange(1, 6)))) for i in range(300)]
    rng.shuffle(items)  # insertion order must not decide ties
    documents = dict(items)
    index = BM25(documents)
    for _ in range(60):
        query = " ".join(rng.sample(vocabulary + ["unknown"], rng.randrange(1, 4)))
        eligible = {pid for pid in documents if rng.random() < .6}
        limit = rng.choice([1, 5, 40, 500])
        got = index.ranked_scores(query, eligible, limit)
        want = legacy_scores(documents, query, eligible, limit)
        assert list(got) == list(want)
        assert got == pytest.approx(want, rel=1e-12)


def test_integer_ids_break_ties_numerically():
    index = BM25({10: "hp", 9: "hp", 100: "hp"})
    assert index.rank("hp", {9, 10, 100}, 3) == [9, 10, 100]


def test_concurrent_first_requests_build_one_snapshot(monkeypatch):
    from services.catalog import qdrant_store as store
    from services.search import snapshot as snapshots

    built = []

    class Slow:
        def __init__(self, db, name):
            time.sleep(.2)
            built.append(name)

    monkeypatch.setattr(snapshots, "Snapshot", Slow)
    monkeypatch.setattr(store, "database", lambda: None)
    snapshots.clear_snapshots()
    results = []
    threads = [threading.Thread(target=lambda: results.append(snapshots.snapshot("v1"))) for _ in range(12)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert built == ["v1"] and len({id(r) for r in results}) == 1
    snapshots.clear_snapshots()


def legacy_refine(products, filters, selected):
    """The per-product implementation that vectorized refine() replaced."""
    from collections import Counter
    from services.search.query_units import capacity
    facets = {k: Counter() for k in ("brand", "category", "ram", "storage")}
    total = 0
    for p in products.values():
        if first_failure(p, filters):
            continue
        gb = capacity(p["specs"].get("ram"))
        storage = capacity(p["specs"].get("storage"))
        values = dict(brand=p.get("brand"), category=p["category"],
                      storage=f"{storage:g}GB" if storage else None, ram=f"{gb:g}GB" if gb else None)
        if selected.max_price is not None and p["price"] > selected.max_price:
            continue
        if selected.min_rating is not None and (p.get("rating") is None or p["rating"] < selected.min_rating):
            continue
        mismatch = {k for k, v in values.items() if getattr(selected, k) and getattr(selected, k) != v}
        total += not mismatch
        for key, value in values.items():
            if value and (not mismatch or mismatch == {key}):
                facets[key][value] += 1
    return {k: dict(v.most_common(50)) for k, v in facets.items()}, total


@pytest.mark.parametrize("seed", range(6))
def test_vectorized_refine_matches_legacy(seed):
    from types import SimpleNamespace
    from services.search.discovery import Selection, refine
    products = {pid: row for pid, row in catalog(500, seed).items()
                if isinstance(row["price"], (int, float)) and math.isfinite(row["price"])}
    index = SimpleNamespace(products=products, columns=Columns(list(products), products))
    rng = random.Random(seed)
    for _ in range(80):
        filters = random_filters(rng)
        selection = Selection(
            brand=rng.choice([None, "HP", "Dell", "hp", "Nope"]), category=rng.choice([None, "laptop", "phone"]),
            ram=rng.choice([None, "16GB", "8GB", "1024GB", "7GB"]), storage=rng.choice([None, "8GB", "1024GB"]),
            min_rating=rng.choice([None, 4.0]), max_price=rng.choice([None, 55000, 90000]))
        _, facets, total = refine(index, filters, selection)
        want_facets, want_total = legacy_refine(products, filters, selection)
        assert (facets, total) == (want_facets, want_total), (filters, selection)
        assert [list(v) for v in facets.values()] == [list(v) for v in want_facets.values()]


def test_searches_keep_the_previous_version_while_a_large_one_loads(monkeypatch):
    from services.search import snapshot as snapshots
    active, release, loads = ["v1"], threading.Event(), []

    class Loaded:
        def __init__(self, db, name):
            loads.append(name)
            if name == "v2":
                release.wait(5)
            if name == "broken":
                raise ConnectionError
            self.name = name

    monkeypatch.setattr(snapshots, "Snapshot", Loaded)
    monkeypatch.setattr(snapshots, "GRACE_SECONDS", .05)
    monkeypatch.setattr(snapshots.store, "database", lambda: None)
    monkeypatch.setattr(snapshots.store, "current", lambda db: active[0])
    assert snapshots.active_snapshot().name == "v1"
    active[0] = "v2"
    assert [snapshots.active_snapshot().name for _ in range(5)] == ["v1"] * 5
    loader = snapshots._refreshing["v2"][0]
    release.set()
    loader.join(5)
    assert snapshots.active_snapshot().name == "v2" and loads == ["v1", "v2"]
    active[0] = "broken"  # A failed load never takes search down, and the next request retries it.
    assert snapshots.active_snapshot().name == "v2"
    active[0] = "v3"
    snapshots.GRACE_SECONDS = 5
    assert snapshots.active_snapshot().name == "v3"  # A quick load is visible to the first request.
