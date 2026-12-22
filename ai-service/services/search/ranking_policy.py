"""Two-stage ranking with a time budget: LambdaMART orders every candidate, a cross-encoder refines the top."""
import logging
from threading import Lock
from time import perf_counter

import numpy as np

from services.search import learned
from services.search.ranking import words

# Tuned on ESCI training queries. Deeper reranking still gains a little, at about 5 ms per product.
DEPTH = 20
CROSS_ENCODER_WEIGHT = 2


class RerankCost:
    """Running estimate of the cross-encoder's time per product. It rises under load, so depth shrinks."""

    def __init__(self, milliseconds=8.0):
        self.milliseconds = milliseconds
        self.lock = Lock()

    def observe(self, elapsed_ms, products):
        with self.lock:
            self.milliseconds += .2 * (elapsed_ms / products - self.milliseconds)

    def affordable(self, remaining_ms):
        return max(0, int(remaining_ms // self.milliseconds))

    def relax(self):
        """Forget a slow spell gradually. Without this, a skipped rerank would never be tried again."""
        with self.lock:
            self.milliseconds *= .9


COST = RerankCost()


def standardize(values):
    values = np.asarray(values, dtype=float)
    return (values - values.mean()) / (values.std() or 1)


class RankingPolicy:
    """Modes: "0" keeps hybrid order, "learned" stops after LambdaMART, "auto" adds the cross-encoder when
    the budget allows and "1" always adds it."""

    def __init__(self, mode, started, budget_ms, loader, cost=COST):
        self.mode = mode
        self.started = started
        self.budget_ms = budget_ms
        self.loader = loader
        self.cost = cost
        self.method = "hybrid"
        self.reason = "no_candidates"
        self.degraded = False  # A degraded answer is served but never cached.

    def apply(self, query, order, scores, index, top_k, signals=None):
        if not order:
            return order, scores
        if self.mode == "0":
            self.reason = "disabled"
            return order, scores
        try:
            order, scores = learned.rank(query, order, index.products, signals(order))
        except Exception as exc:
            logging.warning("Ranking model unavailable (%s)", type(exc).__name__)
            self.degraded, self.reason = True, "rank_model_unavailable"
            return order, scores
        self.method, self.reason = "learned", "lambdamart"
        if self.mode == "learned" or len(order) < 2:
            return order, scores
        tokens = words(query)
        exact = [pid for pid in order if words(index.products[pid]["name"]) == tokens]
        if exact:
            self.reason = "exact_title"
            return exact + [pid for pid in order if pid not in exact], scores
        return self.refine(query, order, scores, index, top_k)

    def refine(self, query, order, scores, index, top_k):
        depth = wanted = min(len(order), max(DEPTH, top_k))
        if self.mode == "auto":
            depth = min(wanted, self.cost.affordable(self.budget_ms - (perf_counter() - self.started) * 1000))
            if depth < min(wanted, top_k):
                # Refining part of the visible page would mix two orders.
                self.cost.relax()
                self.degraded, self.reason = True, "budget_spent"
                return order, scores
        head = order[:depth]
        try:
            began = perf_counter()
            judged = index.judge(query, head, self.loader())
            self.cost.observe((perf_counter() - began) * 1000, depth)
        except Exception as exc:
            logging.warning("Reranker unavailable (%s)", type(exc).__name__)
            self.degraded, self.reason = True, "reranker_unavailable"
            return order, scores
        combined = standardize([scores[pid] for pid in head]) + CROSS_ENCODER_WEIGHT * standardize(judged)
        final = scores | dict(zip(head, map(float, combined), strict=True))
        self.method = "reranked"
        # A shallower pass is still cached. Repeating it under load would only add to the load.
        self.reason = "refined" if depth == wanted else "refined_partly"
        return sorted(head, key=lambda pid: -final[pid]) + order[depth:], final
