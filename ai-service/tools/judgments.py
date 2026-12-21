"""Export blinded candidate pools and evaluate completed 0–3 relevance judgments."""
import argparse
import json
import math
import random
from pathlib import Path
from statistics import mean


def export_pool(folder, index, runs, groups=None):
    path = Path(folder)
    path.mkdir(parents=True, exist_ok=False)
    cases = []
    rng = random.Random(42)
    for query, methods in runs.items():
        ids = sorted({pid for ranking in methods.values() for pid in ranking})
        rng.shuffle(ids)
        candidates = []
        for pid in ids:
            p = index.products[pid]
            details = f"Brand {p.get('brand')} · Category {p.get('category')} · Rating {p.get('rating')} · "
            candidates.append({"id": pid, "name": p["name"], "price": p["price"],
                               "details": details + index.docs[pid][:550], "grade": None})
        cases.append({"query": query, "candidates": candidates})
    metadata = {"groups": groups or {q: "all" for q in runs}}
    for filename, data in (("ratings", cases), ("rankings", runs)):
        (path / (filename + ".json")).write_text(json.dumps(
            {"catalog": index.name, "data": data, **(metadata if filename == "rankings" else {})}, indent=2, ensure_ascii=False), encoding="utf-8")


def paired_difference(deltas, samples=2000):
    """Resample whole query pairs. A single query has no uncertainty estimate."""
    values = list(deltas.values())
    interval = None
    if len(values) >= 2:
        rng = random.Random(42)
        draws = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(samples))
        interval = [round(draws[i], 4) for i in (samples // 40, samples - samples // 40 - 1)]
    return {"queries": len(values), "mean_delta": round(mean(values), 4),
            "bootstrap_95": interval,
            "wins": sum(v > 0 for v in values), "ties": values.count(0),
            "regressions": [{"query": q, "delta": round(v, 4)}
                            for q, v in sorted(deltas.items(), key=lambda pair: pair[1]) if v < 0]}


def score(ratings, rankings):
    if ratings["catalog"] != rankings["catalog"]:
        raise ValueError("Catalog versions differ")
    runs = rankings["data"]
    cases = ratings["data"]
    if len(cases) != len(runs) or {c["query"] for c in cases} != set(runs):
        raise ValueError("Query sets differ")
    groups = rankings.get("groups", {q: "all" for q in runs})
    if not runs or set(groups) != set(runs):
        raise ValueError("Missing query groups")
    expected = set(next(iter(runs.values())))
    result = {}
    empty = []
    unanswerable = 0
    for case in cases:
        methods = runs[case["query"]]
        if not methods or set(methods) != expected or any(len(r) != len(set(r)) for r in methods.values()):
            raise ValueError("Invalid or inconsistent rankings")
        if not any(methods.values()):
            empty.append(case["query"])
            if case["candidates"]:
                raise ValueError("Candidate set changed")
            continue
        labels = {c["id"]: c["grade"] for c in case["candidates"]}
        pool = {pid for ranked in methods.values() for pid in ranked}
        if set(labels) != pool or len(labels) != len(case["candidates"]):
            raise ValueError("Candidate set changed")
        if any(type(g) is not int or g not in range(4) for g in labels.values()):
            raise ValueError("Complete every grade with an integer from 0 to 3")
        def dcg(ids):
            return sum((2**labels[pid] - 1)/math.log2(i + 2) for i, pid in enumerate(ids[:5]))
        ideal = dcg(sorted(labels, key=labels.get, reverse=True))
        if not ideal:
            unanswerable += 1
            continue
        for method, ranked in methods.items():
            result.setdefault(method, {})[case["query"]] = dcg(ranked)/ideal
    paired = {}
    baseline = "keyword" if "keyword" in result else next(iter(result), None)
    for method, scores in result.items():
        if method == baseline:
            continue
        differences = {q: value - result[baseline][q] for q, value in scores.items()}
        paired[method] = {"overall": paired_difference(differences), "by_type": {
            group: paired_difference({q: v for q, v in differences.items() if groups[q] == group})
            for group in sorted({groups[q] for q in differences})
        }}
    return {"graded_queries": len(cases) - len(empty), "empty_queries": empty,
            "baseline": baseline, "paired": paired, "no_relevant_candidate": unanswerable,
            "pooled_ndcg_at_5": {m: round(mean(values.values()), 4) for m, values in result.items()}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    print(json.dumps(score(*(json.loads((folder / f"{key}.json").read_text(encoding="utf-8"))
                             for key in ("ratings", "rankings"))), indent=2))
