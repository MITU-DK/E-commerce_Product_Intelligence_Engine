"""Score the real search pipeline on held-out ESCI queries over the full catalog.

Publishes into a private namespace of a local Qdrant, then runs the production parser, filters, retrieval and
ranking. Run from ai-service: python -m tools.evaluate_esci --port 6333
"""
import argparse
import json
import random
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import numpy as np
from qdrant_client import QdrantClient, models as m

import config
from services.catalog import catalog_index
from services.catalog import qdrant_store as store
from services.search import ranking_policy
from services.search.query_plan import interpret
from services.search.ranking_policy import RankingPolicy
from services.search.search_service import DEFAULT_BUDGET_MS
from services.search.snapshot import Snapshot
from tools.esci_catalog import SOURCE, CachedEncoder, load, ndcg

METHODS = {"keyword": ("keyword", "0"), "dense": ("dense", "0"), "hybrid": ("hybrid", "0"),
           "adaptive": ("hybrid", "auto"), "learned": ("hybrid", "learned")}
TOP = 10


def measure(ids, judged):
    exact = {pid for pid, grade in judged.items() if grade == 3}
    found = len(exact.intersection(ids))
    return (ndcg(ids, judged, TOP), found / min(TOP, len(exact)) if exact else np.nan,
            float(found > 0) if exact else np.nan, len(judged.keys() & set(ids)) / TOP)


def interval(difference):
    """95% bootstrap interval of a mean paired difference."""
    rng = np.random.default_rng(42)
    means = [rng.choice(difference, len(difference)).mean() for _ in range(2000)]
    return [round(float(value), 4) for value in np.percentile(means, [2.5, 97.5])]


def use_reranker(model, weight):
    """Swap the cross-encoder and its blend weight, and forget the old model's measured cost."""
    config.RERANKER_MODEL_NAME = model
    ranking_policy.CROSS_ENCODER_WEIGHT = weight
    store.reranker.cache_clear()
    ranking_policy.COST.milliseconds = ranking_policy.RerankCost().milliseconds
    store.reranker().predict([("warm up", "warm up")])


def run(db, methods, split, limit, threads, rerankers=(), weights=()):
    items, splits = load()
    encoder = CachedEncoder(items)
    published = catalog_index.publish(db, items, encoder)
    index = Snapshot(db, published["collection"])
    model = encoder.model
    queries = splits[split]
    if limit:
        queries = random.Random(1).sample(queries, limit)

    def search(query, method):
        strategy, mode = METHODS[method.split(" ")[0]]
        started = time.perf_counter()
        plan = interpret(query, frequency=index.lexical.frequency)
        hits = index.retrieve(plan["retrieval_query"], plan["filters"], TOP, strategy=strategy, model=model,
                              policy=RankingPolicy(mode, started, DEFAULT_BUDGET_MS, store.reranker))
        return [hit["id"] for hit in hits], (time.perf_counter() - started) * 1000

    if "adaptive" in methods:
        store.reranker().predict([("warm up", "warm up")])
    variants = {}
    if rerankers:
        methods = [method for method in methods if method != "adaptive"]
        variants = {f"adaptive {Path(model).name} w{weight:g}": (model, weight)
                    for model in rerankers for weight in weights or [ranking_policy.CROSS_ENCODER_WEIGHT]}
    report, scores = {}, {}
    for method in [*methods, *variants]:
        if method in variants:
            use_reranker(*variants[method])
        search("warm up", method)
        # More threads slow each query down, so the adaptive budget would rerank fewer products.
        times = [search(query, method)[1] for query, _ in random.Random(2).sample(queries, min(200, len(queries)))]
        with ThreadPoolExecutor(threads) as executor:
            rows = list(executor.map(lambda case: measure(search(case[0], method)[0], case[1]), queries))
        table = np.array(rows)
        scores[method] = table[:, 0]
        report[method] = dict(zip(("ndcg_at_10", "exact_recall_at_10", "queries_with_an_exact_match", "judged_at_10"),
                                  [round(float(value), 4) for value in np.nanmean(table, axis=0)]),
                              p50_ms=round(float(np.percentile(times, 50)), 1),
                              p95_ms=round(float(np.percentile(times, 95)), 1))
        print(json.dumps({method: report[method]}), flush=True)
    base = scores.get("keyword")
    gains = {method: {"ndcg_gain": round(float((values - base).mean()), 4), "interval_95": interval(values - base)}
             for method, values in scores.items() if base is not None and method != "keyword"}
    return {"source": SOURCE, "split": split, "catalog_products": len(items), "queries": len(queries),
            "judged_pairs": sum(len(judged) for _, judged in queries), "methods": report,
            "gain_over_keyword": gains}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--port", type=int, required=True)
    cli.add_argument("--methods", nargs="+", choices=METHODS, default=list(METHODS))
    cli.add_argument("--split", choices=("tune", "test"), default="tune")
    cli.add_argument("--limit", type=int, default=0)
    cli.add_argument("--threads", type=int, default=1)
    cli.add_argument("--out")
    cli.add_argument("--rerankers", nargs="+", default=[], help="Compare the adaptive method across these models.")
    cli.add_argument("--weights", nargs="+", type=float, default=[])
    args = cli.parse_args()
    namespace = "esci_" + uuid.uuid4().hex[:8]
    database = QdrantClient(host="127.0.0.1", port=args.port, timeout=120)
    with patch.object(config, "COLLECTION_NAME", namespace), patch.object(store, "ALIAS", namespace + "_active"), \
            patch.object(catalog_index, "BATCH", 500):
        try:
            result = run(database, args.methods, args.split, args.limit, args.threads, args.rerankers, args.weights)
        finally:
            if store.current(database):
                database.update_collection_aliases(change_aliases_operations=[
                    m.DeleteAliasOperation(delete_alias=m.DeleteAlias(alias_name=store.ALIAS))])
            for collection in database.get_collections().collections:
                if collection.name.startswith(namespace + "_v_"):
                    database.delete_collection(collection.name)
    print(json.dumps(result, indent=2))
    if args.out:
        with open(args.out, "w") as file:
            file.write(json.dumps(result, indent=2) + "\n")
