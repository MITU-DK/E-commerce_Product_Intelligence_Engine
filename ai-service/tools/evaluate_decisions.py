"""Deterministic scenario sweep. Independently enumerate feasibility and pairwise dominance."""

import hashlib
import json
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
import resource
from statistics import mean, median
import sys
from time import perf_counter
from types import SimpleNamespace

from services.search.eligibility import Columns
from services.search.decisions import DecisionColumns, Scenario, Goal, decide, values
from services.search.ranking import normalize


def scenarios():
    for category, prices, capacities, field, limits in [
        ("laptop", [30000, 50000, 70000], [8, 16, 32], "weight", [1200, 1500, 1800]),
        ("phone", [8000, 15000, 25000], [6, 8, 12], "battery", [4500, 5000, 6000]),
    ]:
        for price, ram, limit in product(prices, capacities, limits):
            goals = dict(
                price=Goal(op="max", target=price, priority=7),
                ram=Goal(op="min", target=ram, locked=True),
            )
            goals[field] = Goal(op="max" if field == "weight" else "min", target=limit, priority=4)
            yield Scenario(category=category, goals=goals), field


def evaluate(path):
    raw = path.read_bytes()
    products = {}
    categories = defaultdict(list)
    for p in json.loads(raw):
        row = normalize(p)
        products[row["product_id"]] = row
        categories[row["category"]].append(row)
    decision_values = {pid: values(p) for pid, p in products.items()}
    index = SimpleNamespace(
        products=products,
        columns=Columns(list(products), products),
        categories=categories,
        name="offline",
        decision_values=decision_values,
        decision_columns=DecisionColumns(list(products), decision_values),
    )
    costs = defaultdict(list)
    latency = []
    baseline = []
    winners = set()
    stats = Counter()
    for s, key in scenarios():
        start = perf_counter()
        result = decide(index, s)
        latency.append((perf_counter() - start) * 1000)
        start = perf_counter()
        limit = s.goals[key].target
        price = s.goals["price"].target
        ram = s.goals["ram"].target
        direction = 1 if key == "weight" else -1
        candidates = {}
        for p in categories[s.category]:
            pid = p["product_id"]
            v = index.decision_values[pid]
            if v[key] is not None and (v["ram"] or 0) >= ram:
                candidates[pid] = (v["price"], -v["ram"], direction * v[key])

        def count(budget, target):
            return sum(a <= budget and c <= direction * target for a, _, c in candidates.values())

        exact = count(price, limit)
        baseline.append((perf_counter() - start) * 1000)
        assert exact == result["exact"] and len(candidates) == result["feasible"]
        expected = {
            pid
            for pid, (x, y, z) in candidates.items()
            if not any(
                a <= x and b <= y and c <= z and (a < x or b < y or c < z)
                for a, b, c in candidates.values()
            )
        }
        assert expected == {r["id"] for r in result["points"]}
        stats["verified_frontier_members"] += len(expected)
        stats["no_exact"] += not exact
        for move in result["relaxations"]:
            edits = move["edits"]
            assert "ram" not in edits
            updated = s.goals | edits
            assert count(updated["price"].target, updated[key].target) == move["matches"] > exact
            stats["verified_edits"] += 1
        if not candidates:
            assert not result["options"]
            continue

        def cost(pid):
            x, _, z = candidates[pid]
            return 7 * max(0, x - price) / price + 4 * max(0, z - direction * limit) / limit

        best = result["options"][0]["id"]
        winners.add(best)
        assert abs(cost(best) - min(map(cost, candidates))) < 1e-8
        if not exact:
            assert result["relaxations"]
            stats["recovered"] += 1
            costs["cheapest"].append(cost(min(candidates, key=candidates.get)))
            costs["fewest_changes_then_price"].append(
                cost(
                    min(
                        candidates,
                        key=lambda p: (
                            int(candidates[p][0] > price) + int(candidates[p][2] > direction * limit),
                            candidates[p],
                        ),
                    )
                )
            )
            costs["weighted"].append(cost(best))

    def times(samples):
        return dict(
            p50_ms=round(median(samples), 3),
            p95_ms=round(sorted(samples)[int(0.95 * len(samples))], 3),
            sequential_per_second=round(1000 / mean(samples), 2),
        )

    return dict(
        input_sha256=hashlib.sha256(raw).hexdigest(),
        offers=len(products),
        scenarios=len(latency),
        unique_winners=len(winners),
        **stats,
        mean_loss_on_recovered={k: round(mean(v), 4) for k, v in costs.items()},
        filter_scan=times(baseline),
        decision_function=times(latency),
        linux_process_max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])), indent=2))
