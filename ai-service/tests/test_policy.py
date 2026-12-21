from time import perf_counter

from services.search.ranking_policy import RankingPolicy
from services.search.snapshot import Snapshot


class Model:
    def predict(self, pairs):
        return [0.2, 0.9]


def test_policy_and_failure_fallback():
    index = Snapshot.__new__(Snapshot)
    index.products = {1: {"name": "Laptop A"}, 2: {"name": "Laptop B"}}
    index.docs = {1: "A", 2: "B"}
    def run(query, budget=1000, loader=Model):
        policy = RankingPolicy("auto", perf_counter(), budget, loader)
        order, _ = policy.apply(query, [1, 2], {1: 1, 2: .5}, index, 2)
        return policy.reason, order
    assert run("Laptop B") == ("exact_title", [2, 1])
    assert run("Laptop for school") == ("intent", [2, 1])
    assert run("Laptop for school", 0) == ("budget_spent", [1, 2])
    assert run("Laptop under 50k") == ("structured_or_lookup", [1, 2])
    assert run("Laptop for school", loader=lambda: None) == ("reranker_unavailable", [1, 2])


def test_diversification_preserves_leader_and_candidate_set():
    from services.search.ranking_policy import diversify
    rows = {i: {"brand": "HP", "name": "HP Pavilion " + str(i)} for i in range(5)}
    rows[3] = {"brand": "Dell", "name": "Dell XPS"}
    order = diversify(list(rows), rows, 3)
    assert order[:2] == [0, 3] and sorted(order) == list(rows)
