"""Fit the bundled LambdaMART ranker on ESCI training queries. Never reads the held-out queries' labels.

Run from ai-service: python -m tools.train_esci
"""
import json
import time

import numpy as np
from lightgbm import LGBMRanker

from services.search.learned import artifact, features, matrix
from services.search.ranking import BM25, document, fuse, normalize
from tools.esci_catalog import SOURCE, CachedEncoder, load, ndcg

POOL = 40


def run():
    items, splits = load()
    del splits["test"]
    encoder = CachedEncoder(items)
    row = {item["id"]: i for i, item in enumerate(items)}
    texts = [document(normalize(item)) for item in items]
    vectors = encoder.encode(texts)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    lexical = BM25(dict(enumerate(texts)))
    everything = np.ones(len(items), dtype=bool)

    queries = [query for split in splits.values() for query, _ in split]
    encoded = dict(zip(queries, encoder.model.encode(queries, show_progress_bar=False, normalize_embeddings=True)))

    def scores(query):
        return lexical.scores(query), vectors @ encoded[query]

    blocks, grades, groups = [], [], []
    for query, judged in splits["train"]:
        keyword, cosine = scores(query)
        best = keyword.max(), cosine.max()
        rows = [row[pid] for pid in judged if pid in row]
        blocks.append(np.array([features(query, items[i], keyword[i], cosine[i], *best) for i in rows], np.float32))
        grades.extend(judged[items[i]["id"]] for i in rows)
        groups.append(len(rows))
    # Small trees generalize best here. Larger ones scored lower on the tuning queries.
    ranker = LGBMRanker(objective="lambdarank", n_estimators=150, num_leaves=7, learning_rate=.05,
                        min_child_samples=50, random_state=42, n_jobs=4, verbosity=-1, deterministic=True)
    ranker.fit(np.concatenate(blocks), grades, group=groups)

    results = {"hybrid": [], "learned": []}
    for query, judged in splits["tune"]:
        keyword, cosine = scores(query)
        nearest = np.argpartition(-cosine, POOL)[:POOL]
        dense = nearest[np.argsort(-cosine[nearest], kind="stable")].tolist()
        order, _ = fuse(list(lexical.ranked_scores(query, (), POOL, everything)), dense)
        rows = matrix(query, [items[i] for i in order], [(keyword[i], cosine[i]) for i in order])
        better = np.argsort(-ranker.booster_.predict(rows, num_threads=1), kind="stable")
        for name, ranked in (("hybrid", order), ("learned", [order[i] for i in better])):
            results[name].append(ndcg([items[i]["id"] for i in ranked], judged))
    ranker.booster_.save_model(artifact())
    return {"source": SOURCE, "catalog_products": len(items), "training_queries": len(groups),
            "training_pairs": len(grades), "tuning_queries": len(results["hybrid"]),
            "tuning_ndcg_at_10": {name: round(float(np.mean(values)), 4) for name, values in results.items()}}


if __name__ == "__main__":
    started = time.perf_counter()
    print(json.dumps({**run(), "seconds": round(time.perf_counter() - started)}, indent=2))
