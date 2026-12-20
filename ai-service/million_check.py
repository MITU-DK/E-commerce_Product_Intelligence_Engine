"""Memory-bounded lexical experiment. Each shard sees the same query batch."""

import json
import math
import random
import resource
import time
from heapq import nlargest
from itertools import product, islice

from services.ranking import BM25


def run():
    axes = [
        "HP Dell Lenovo Acer Asus",
        "Studio Air Edge Creator Pro",
        "i3 i5 i7 Ryzen5 Ryzen7",
        "8GB 16GB 24GB 32GB 64GB",
        "256GB 512GB 1TB 2TB",
        "13in 14in 15in 16in 17in",
        "OLED IPS touch matte",
        "blue silver black white",
        "HD FHD QHD UHD 4K",
    ]
    # Single occurrence per feature, equal token lengths and global term frequencies.
    values = [a.split() for a in axes]
    size = 1_000_000
    rng = random.Random(17)
    queries = [" ".join(rng.choice(a) for a in rng.sample(values, 4)) for _ in range(20)]
    data = enumerate(product(*values))
    top = [[] for _ in queries]
    elapsed = [0.0] * len(queries)
    built = 0.0
    count = 0
    while True:
        start = time.perf_counter()
        docs = {i: " ".join(row) for i, row in islice(data, 10000)}
        if not docs:
            break
        count += len(docs)
        index = BM25(docs)
        # Local IDF differs between shards. Replace it with corpus-wide IDF.
        for axis in values:
            df = size / len(axis)
            idf = math.log(1 + (size - df + 0.5) / (df + 0.5))
            for token in axis:
                key = token.lower()
                index.postings[key] = [(pid, idf) for pid, _ in index.postings[key]]
        built += time.perf_counter() - start
        for i, q in enumerate(queries):
            start = time.perf_counter()
            scores = index.ranked_scores(q, docs, 5)
            top[i] = nlargest(5, top[i] + [(s, -pid, docs[pid]) for pid, s in scores.items()])
            elapsed[i] += time.perf_counter() - start
    assert count == size
    assert all(
        len(rows) == 5 and all(set(q.split()) <= set(text.split()) for _, _, text in rows)
        for q, rows in zip(queries, top)
    )
    return dict(
        products=count,
        queries=len(queries),
        shard_size=10000,
        retrieval="BM25 only",
        build_seconds=round(built, 3),
        peak_mib=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2),
        cumulative_search_ms=[round(t * 1000, 2) for t in elapsed],
        all_terms_in_top_five=True,
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
