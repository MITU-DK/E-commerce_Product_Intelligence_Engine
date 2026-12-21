"""Read-only ranking comparison. Labels are explicit product-family proxies, not user judgements."""
import argparse
import json
import math
from statistics import mean
from time import perf_counter

from services.search.query_plan import interpret
from services.search.ranking_policy import RankingPolicy
from services.search.ranking import matches
from services.catalog.qdrant_store import encoder, reranker
from services.search.search_service import DEFAULT_BUDGET_MS
from services.search.snapshot import active_snapshot

# Query, required phrase in product title. No LLM or paid requests.
CASES = [
    ("school chromebook", "chromebook"),
    ("victus laptop for games", "victus"),
    ("Yoga convertible laptop", "yoga"),
    ("Pavilion computer", "pavilion"),
    ("AMD ryzen 7 laptop", "ryzen 7"),
    ("Intel Celeron", "celeron"),
    ("Spectre laptop", "spectre"),
    ("Omen gaming laptop", "omen"),
    ("HP Pavilion under 80k", "pavilion"),
    ("Lenovo Yoga", "yoga"),
    ("Victus 16GB RAM", "victus"),
    ("chromebook under ₹25,000", "chromebook"),
]


def measures(ids, relevant, k):
    hits = [pid in relevant for pid in ids[:k]]
    dcg = sum(hit / math.log2(i + 2) for i, hit in enumerate(hits))
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
    return {"precision": sum(hits)/k, "recall": sum(hits)/len(relevant), "ndcg": dcg/ideal}


def evaluate(index, cases, k=5, cross=False, pool=None, adaptive=False):
    engine = encoder()
    ranker = reranker() if cross or adaptive else None
    engine.encode(["warmup"])
    if ranker is not None:
        ranker.predict([("warmup", "warmup")])
    report = {"version": index.name, "products": len(index.products), "k": k, "skipped": [], "methods": {}}
    queries = []
    for query, phrase in cases:
        plan = interpret(query)
        filters = plan["filters"]
        relevant = {pid for pid, p in index.products.items()
                    if phrase.casefold() in p["name"].casefold() and matches(p, filters)}
        if relevant:
            queries.append((query, plan["retrieval_query"], filters, relevant))
        else:
            report["skipped"].append(query)
    if not queries:
        raise ValueError("No labels apply to this catalog. Provide --cases for your products.")
    report["queries"] = len(queries)
    for method in ["keyword", "dense", "hybrid"] + (["reranked"] if cross else []) + (["auto"] if adaptive else []):
        values, times = [], []
        for query, text, filters, relevant in queries:
            start = perf_counter()
            policy = RankingPolicy("auto", start, DEFAULT_BUDGET_MS, lambda: ranker) if method == "auto" else None
            hits = index.retrieve(text, filters, k, strategy=method, model=engine, policy=policy,
                                  cross_encoder=ranker if method == "reranked" else None)
            times.append((perf_counter()-start)*1000)
            if any(not matches(hit, filters) for hit in hits):
                raise AssertionError(f"Constraint violation for {query}")
            ids = [p["product_id"] for p in hits]
            metrics = measures(ids, relevant, k)
            metrics["unique_brands"] = len({row.get("brand") for row in hits})
            values.append(metrics)
            if pool is not None:
                pool.setdefault(query, {})[method] = ids
        summary = {key: round(mean(r[key] for r in values), 4) for key in values[0]}
        summary["p95_ms"] = round(sorted(times)[math.ceil(.95 * len(times))-1], 2)
        report["methods"][method] = summary
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--adaptive", action="store_true")
    parser.add_argument("--rerank", action="store_true")
    parser.add_argument("--cases", type=argparse.FileType("r"), help="JSON array of [query, title substring] pairs")
    parser.add_argument("--pool", help="New output directory for blind relevance assessments")
    args = parser.parse_args()
    index = active_snapshot()
    pool = {} if args.pool else None
    report = evaluate(index, json.load(args.cases) if args.cases else CASES,
                      cross=args.rerank, pool=pool, adaptive=args.adaptive)
    if args.pool:
        from tools.judgments import export_pool
        export_pool(args.pool, index, pool)
    print(json.dumps(report, indent=2))
