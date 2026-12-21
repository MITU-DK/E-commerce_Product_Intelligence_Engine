"""Seeded CPU benchmark in a unique local Qdrant namespace. Never touches the application alias."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import resource
import numpy as np
import json
import math
import random
import statistics
import time
import uuid
from unittest.mock import patch

from qdrant_client import QdrantClient, models as m
import config
from services.catalog import catalog_index
from services.catalog import qdrant_store as store
from services.search import ranking
from services.search import snapshot as snapshots
from services.search.query_plan import constraints
from services.search.ranking import matches


def sample(size):
    rng = random.Random(42)
    for i in range(size):
        brand = rng.choice(["HP", "Dell", "Lenovo", "Asus"])
        series = rng.choice(["Studio", "Air", "Edge", "Creator", "Pro"])
        cpu = rng.choice(["Intel i5", "Intel i7", "Ryzen 7", "Ryzen 5"])
        yield dict(id=str(i), name=f"{brand} {series} {i} {cpu}", brand=brand, category="laptop",
                   price=rng.randrange(20000, 110000), rating=rng.randrange(25, 51)/10,
                   specs={"ram": rng.choice(["8GB", "16GB", "32GB"]),
                          "storage": rng.choice(["512GB", "1TB"])})


def distinct_catalog(size):
    """Unique combinations of specifications, independent of IDs, prices and model numbers."""
    axes = (["HP", "Dell", "Lenovo", "Asus", "Acer"],
            ["Studio", "Air", "Edge", "Creator", "Pro"],
            ["Intel i5", "Intel i7", "Ryzen 7", "Ryzen 5", "Intel i3"],
            ["8GB", "16GB", "24GB", "32GB", "64GB"],
            ["256GB", "512GB", "1TB", "2TB"],
            ["13 inch", "14 inch", "15 inch", "16 inch", "17 inch"],
            ["OLED", "IPS", "touch", "matte"], ["blue", "silver", "black", "white"])
    population = math.prod(map(len, axes))
    rng = random.Random(42)
    for i, code in enumerate(rng.sample(range(population), size)):
        values = []
        for axis in axes:
            code, pos = divmod(code, len(axis))
            values.append(axis[pos])
        brand, series, cpu, ram, disk, screen, panel, color = values
        yield dict(id=str(i), name=f"{brand} {series} {cpu}", category="laptop", brand=brand,
                   description=f"{color} {screen} {panel} display", price=rng.randrange(25000, 120000),
                   rating=rng.randrange(25, 51)/10, specs={"ram": ram, "storage": disk})


class OfferEncoder:
    """Synthetic offers with repeated descriptions. Only encode distinct catalog text."""
    def __init__(self, model, rows):
        texts = sorted({ranking.document(row) for row in rows})
        self.model = model
        self.vectors = dict(zip(texts, model.encode(texts, show_progress_bar=False), strict=True))

    def encode(self, texts, **kwargs):
        if all(text in self.vectors for text in texts):
            return np.array([self.vectors[text] for text in texts])
        return self.model.encode(texts, **kwargs)


def run(db, size, runs, clients=1, repeated=False, distinct=False):
    rows = list(distinct_catalog(size) if distinct else sample(size))
    if distinct:
        assert len({ranking.document(row) for row in rows}) == size
    model = store.encoder()
    model.encode(["warmup"])
    start = time.perf_counter()
    builder = model
    if repeated:
        for row in rows:
            row["name"] = row["name"].replace(" " + row["id"] + " ", " ")
        builder = OfferEncoder(model, rows)
    initial = catalog_index.publish(db, rows, builder)
    seconds = time.perf_counter() - start
    old = snapshots.Snapshot(db, initial["collection"])
    original = rows[0]["price"]
    rows[0]["price"] += 1
    rows[1]["name"] += " OLED"
    rows.pop()
    queries = ["HP 16GB RAM under 60k", "laptop for school", "Ryzen 7", "Dell Studio", "Lenovo 512GB SSD"]

    def search(index, i):
        query = queries[i % len(queries)]
        started = time.perf_counter()
        filters = constraints(query)
        hits = index.retrieve(query, filters, 5, model=model)
        assert len(hits) == 5 and all(matches(hit, filters) for hit in hits)
        return (time.perf_counter() - started) * 1000

    with ThreadPoolExecutor(max_workers=clients) as executor:
        start = time.perf_counter()
        pending = [executor.submit(search, old, i) for i in range(clients)]
        update = catalog_index.publish(db, rows, model)
        delta_seconds = time.perf_counter() - start
        for task in pending:
            task.result()
        assert update["written"] == 3 and update["embedded"] == 1 and update["removed"] == 1
        assert old.products[ranking.normalize(rows[0])["product_id"]]["price"] == original
        assert len(old.products) == size
        del old
        index = snapshots.Snapshot(db, update["collection"])
        assert len(index.products) == size - 1
        assert index.products[ranking.normalize(rows[0])["product_id"]]["price"] == original + 1
        assert {p["id"] for p in index.products.values()} == {r["id"] for r in rows}
        start = time.perf_counter()
        times = sorted(executor.map(lambda i: search(index, i), range(runs)))
        throughput = runs / (time.perf_counter() - start)
    return dict(synthetic_products=size, unique_initial_texts=len(builder.vectors) if repeated else size,
                clients=clients, successful_reads_during_update=len(pending),
                initial_build_seconds=round(seconds, 2), update_seconds=round(delta_seconds, 2),
                points_written=update["written"], reembedded=update["embedded"], runs=runs,
                python_peak_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024, 1),
                searches_per_second=round(throughput, 2), p50_ms=round(statistics.median(times), 2),
                p95_ms=round(times[math.ceil(.95*runs)-1], 2), p99_ms=round(times[math.ceil(.99*runs)-1], 2))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--port", type=int, required=True)
    cli.add_argument("--size", type=int, default=10000)
    cli.add_argument("--runs", type=int, default=100)
    cli.add_argument("--clients", type=int, choices=range(1, 9), default=1)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--repeated-offers", action="store_true")
    mode.add_argument("--distinct", action="store_true")
    cli.add_argument("--batch", type=int, default=catalog_index.BATCH)
    args = cli.parse_args()
    if not 1 <= args.batch <= 500:
        cli.error("Batch size must be between 1 and 500")
    catalog_index.BATCH = args.batch
    if args.size < 1000 or args.runs < 1:
        cli.error("Use at least 1,000 products and a positive query count")
    namespace = "bench_" + uuid.uuid4().hex
    db = QdrantClient(host="127.0.0.1", port=args.port, timeout=60)
    with patch.object(config, "COLLECTION_NAME", namespace), patch.object(store, "ALIAS", namespace + "_active"):
        try:
            print(json.dumps(run(db, args.size, args.runs, args.clients, args.repeated_offers, args.distinct), indent=2))
        finally:
            if store.current(db):
                db.update_collection_aliases(change_aliases_operations=[
                    m.DeleteAliasOperation(delete_alias=m.DeleteAlias(alias_name=store.ALIAS))])
            for collection in db.get_collections().collections:
                if collection.name.startswith(namespace + "_v_"):
                    db.delete_collection(collection.name)
            db.close()
