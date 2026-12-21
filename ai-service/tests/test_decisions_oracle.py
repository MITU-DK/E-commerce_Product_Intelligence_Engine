"""The array-based `decide` must return exactly what the per-product reference returned."""
import random
from collections import defaultdict
from types import SimpleNamespace

import pytest

from services.search.decisions import PANELS, DecisionColumns, Goal, Scenario, decide, values
from services.search.eligibility import Columns
from services.search.ranking import normalize
from tests.decision_reference import decide_reference

NUMERIC = {"price": [30000, 45000, 60000, 90000], "ram": [8, 16, 32], "storage": [256, 512, 1024],
           "weight": [1000, 1300, 1800], "rating": [3.5, 4.0, 4.5], "battery": [4000, 5000],
           "performance": [50, 70, 90], "runtime": [8, 10, 14]}


def catalog(size, seed):
    rng = random.Random(seed)
    products = {}
    for i in range(size):
        specs = {"ram": rng.choice(["8GB", "16GB", "32GB", None, "lots"]),
                 "storage": rng.choice(["256GB", "512GB", "1TB", None]),
                 "weight": rng.choice(["1kg", "1.3kg", "1800 g", "heavy", None]),
                 "battery": rng.choice(["4000mAh", "5000mAh", "10 hours", "14 hrs", None]),
                 "display": rng.choice(["OLED", "IPS", None, "weird"]),
                 "spec_score": rng.choice([55, 71, 92, None, "n/a", 140])}
        row = normalize({"id": f"p{i % (size - 3)}x{i}", "name": f"Model {rng.randrange(6)}", "brand": rng.choice(["HP", "Dell", "Asus"]),
                         "category": rng.choice(["Laptop", "laptop", "Laptop", "phone"]),
                         "price": rng.choice([30000, 45000, 60000, 60000, rng.randrange(25000, 100000)]),
                         "rating": rng.choice([3.5, 4.0, 4.5, None]), "specs": {k: v for k, v in specs.items() if v is not None}})
        products[row["product_id"]] = row
    return products


def index_for(products):
    decision_values = {pid: values(p) for pid, p in products.items()}
    categories = defaultdict(list)
    for p in products.values():
        categories[p["category"]].append(p)
    return SimpleNamespace(name="v", products=products, categories=categories, decision_values=decision_values,
                           columns=Columns(list(products), products),
                           decision_columns=DecisionColumns(list(products), decision_values))


def scenario(rng):
    goals = {}
    for key in rng.sample(list(NUMERIC) + ["display"], rng.randrange(1, 5)):
        if key == "display":
            goals[key] = Goal(op="eq", target=rng.choice(PANELS), locked=rng.random() < .3, priority=rng.randrange(1, 11))
        else:
            goals[key] = Goal(op=rng.choice(["min", "max", "lt", "gt", "eq"]), target=float(rng.choice(NUMERIC[key])),
                              locked=rng.random() < .3, priority=rng.randrange(1, 11))
    fixed = rng.choice([{}, {}, {"max_price": 80000.0}, {"brand": "HP"}, {"excluded_brands": ["Dell"], "min_rating": 3.5}])
    return Scenario(category=rng.choice(["laptop", "Laptop", "phone", "tablet"]), goals=goals, fixed=fixed)


def comparable(answer):
    return dict(answer, blocked=dict(answer["blocked"]), unknown=dict(answer["unknown"]))


@pytest.mark.parametrize("seed", range(8))
def test_vectorized_decision_matches_reference(seed):
    products = catalog(220, seed)
    index = index_for(products)
    rng = random.Random(1000 + seed)
    nonempty = 0
    for _ in range(40):
        s = scenario(rng)
        want = decide_reference(index, s)
        if want["frontierSize"] and rng.random() < .5:
            s = s.model_copy(update={"selected": want["points"][-1]["id"]})
            want = decide_reference(index, s)
        got = decide(index, s)
        nonempty += bool(want["feasible"])
        assert comparable(got) == comparable(want), s
    assert nonempty > 10  # The scenarios must exercise real answers, not only empty ones.
