"""Repeat retrieval against an already published synthetic snapshot, without rebuilding."""
from concurrent.futures import ThreadPoolExecutor
import json
import math
import statistics
import time

from services.query_plan import constraints
from services.ranking import matches
from services.qdrant_store import encoder
from services.snapshot import active_snapshot


def replay(index, clients=3, runs=100):
    queries = ["HP 16GB RAM under 60k", "laptop for school", "Ryzen 7", "Dell Studio", "Lenovo 512GB SSD"]
    model = encoder()
    model.encode(["warmup"])

    def search(i):
        query = queries[i % len(queries)]
        start = time.perf_counter()
        filters = constraints(query)
        hits = index.retrieve(query, filters, 5, model=model)
        assert len(hits) == 5 and all(matches(hit, filters) for hit in hits)
        return (time.perf_counter() - start) * 1000

    with ThreadPoolExecutor(max_workers=clients) as executor:
        started = time.perf_counter()
        times = sorted(executor.map(search, range(runs)))
        throughput = runs / (time.perf_counter() - started)
    return dict(count=len(index.products), version=index.name, clients=clients, runs=runs,
                searches_per_second=round(throughput, 2), p50_ms=round(statistics.median(times), 2),
                p95_ms=round(times[math.ceil(.95*runs)-1], 2), p99_ms=round(times[math.ceil(.99*runs)-1], 2))


if __name__ == "__main__":
    print(json.dumps(replay(active_snapshot()), indent=2))
