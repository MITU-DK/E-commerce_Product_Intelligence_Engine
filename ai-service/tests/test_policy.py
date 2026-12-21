from time import perf_counter

import pytest

from services.search.ranking_policy import RankingPolicy, RerankCost
from services.search.snapshot import Snapshot


class Model:
    def predict(self, pairs, **kwargs):
        return [float("B" in text) for _, text in pairs]


def fixture(count=2):
    index = Snapshot.__new__(Snapshot)
    index.products = {i: {"name": f"Laptop {chr(64 + i)}"} for i in range(1, count + 1)}
    index.docs = {i: row["name"] for i, row in index.products.items()}
    return index


def signals(order):
    return {pid: (1.0, 0.5) for pid in order}


@pytest.fixture(autouse=True)
def first_stage(monkeypatch):
    """A first stage that keeps the given order, so tests see only what the policy changes."""
    def rank(query, order, products, signals):
        return list(order), {pid: float(-place) for place, pid in enumerate(order) if signals[pid]}
    monkeypatch.setattr("services.search.learned.rank", rank)


def test_policy_and_failure_fallback():
    index = fixture()

    def run(query, mode="auto", budget=1000, loader=Model, signals=signals):
        policy = RankingPolicy(mode, perf_counter(), budget, loader, RerankCost())
        order, scores = policy.apply(query, [1, 2], {1: 1, 2: .5}, index, 2, signals)
        assert set(scores) >= set(order)
        return policy.method, policy.reason, order, policy.degraded
    assert run("cheap laptops") == ("reranked", "refined", [2, 1], False)
    assert run("Laptop A") == ("learned", "exact_title", [1, 2], False)
    assert run("cheap laptops", "learned") == ("learned", "lambdamart", [1, 2], False)
    assert run("cheap laptops", "0") == ("hybrid", "disabled", [1, 2], False)
    # A spent budget keeps the first-stage order, unless reranking is forced.
    assert run("cheap laptops", budget=0) == ("learned", "budget_spent", [1, 2], True)
    assert run("cheap laptops", "1", budget=0)[1] == "refined"
    assert run("cheap laptops", loader=lambda: None) == ("learned", "reranker_unavailable", [1, 2], True)
    assert run("cheap laptops", signals=None) == ("hybrid", "rank_model_unavailable", [1, 2], True)


def test_rerank_depth_follows_measured_cost():
    index = fixture(26)
    cost = RerankCost(10)
    policy = RankingPolicy("auto", perf_counter(), 105, Model, cost)
    order, _ = policy.apply("cheap laptops", list(range(1, 27)), dict.fromkeys(range(1, 27), 0), index, 5, signals)
    assert policy.reason == "refined_partly" and not policy.degraded and order[0] == 2
    assert sorted(order) == list(range(1, 27))
    assert cost.milliseconds < 10  # The stub is fast, so the next query may go deeper.
    cost.milliseconds = 1000
    for _ in range(60):
        RankingPolicy("auto", perf_counter(), 100, Model, cost).apply(
            "cheap laptops", [1, 2], {1: 1, 2: 1}, index, 2, signals)
    assert cost.milliseconds < 50  # A slow spell is forgotten instead of disabling reranking for good.
