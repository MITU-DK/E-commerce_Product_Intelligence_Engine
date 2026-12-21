"""Time the decision engine against its per-product reference on a synthetic catalog (no services needed).

Run from ai-service: python decision_scale_check.py --size 100000
The reference implementation is the one that shipped before decisions used arrays; it also checks equality.
"""
import argparse
import json
import random
import statistics
from time import perf_counter

from services.search.decisions import Scenario, decide
from services.search.ranking import normalize
from tests.decision_reference import decide_reference
from tests.test_decisions_oracle import comparable, index_for


def catalog(size):
    rng = random.Random(5)
    rows = {}
    for i in range(size):
        row = normalize({"id": f"p{i}", "name": f"Model {i % 300}", "brand": rng.choice(["HP", "Dell", "Lenovo", "Asus"]),
                         "category": "laptop", "price": rng.randrange(25000, 120000), "rating": round(rng.uniform(3, 5), 1),
                         "specs": {"ram": rng.choice(["8GB", "16GB", "32GB"]), "weight": f"{rng.randrange(900, 2200)} g",
                                   "display": rng.choice(["OLED", "IPS"]), "spec_score": rng.randrange(40, 100)}})
        rows[row["product_id"]] = row
    return rows


def scenario(price, weight):
    return Scenario(category="laptop", goals={
        "price": {"op": "max", "target": float(price), "locked": False, "priority": 7},
        "ram": {"op": "min", "target": 16.0, "locked": True, "priority": 5},
        "weight": {"op": "max", "target": float(weight), "locked": False, "priority": 4},
        "display": {"op": "eq", "target": "OLED", "locked": False, "priority": 3}})


def median_ms(function, runs):
    times = []
    for _ in range(runs):
        start = perf_counter()
        function()
        times.append((perf_counter() - start) * 1000)
    return round(statistics.median(times), 2)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--size", type=int, default=100000)
    cli.add_argument("--runs", type=int, default=5)
    args = cli.parse_args()
    index = index_for(catalog(args.size))
    results = []
    for price, weight in ((50000, 1300), (70000, 1500), (40000, 1100)):
        s = scenario(price, weight)
        assert comparable(decide(index, s)) == comparable(decide_reference(index, s)), "implementations disagree"
        answer = decide(index, s)
        results.append(dict(price_limit=price, weight_limit=weight, feasible=answer["feasible"],
                            frontier=answer["frontierSize"], relaxations=len(answer["relaxations"]),
                            reference_median_ms=median_ms(lambda: decide_reference(index, s), args.runs),
                            vectorized_median_ms=median_ms(lambda: decide(index, s), args.runs)))
    print(json.dumps(dict(offers=args.size, runs=args.runs, results=results), indent=2))
