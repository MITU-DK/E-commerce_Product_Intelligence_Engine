"""Optional deterministic reranking policy with a soft admission budget."""
import logging
import re
from time import perf_counter

from services.search.ranking import words
from services.search import learned


class RankingPolicy:
    def __init__(self, mode, started, budget_ms, loader):
        self.mode = mode
        self.started = started
        self.budget_ms = budget_ms
        self.loader = loader
        self.method = "hybrid"
        self.reason = "no_candidates"
        self.degraded = False

    def apply(self, query, order, scores, index, top_k):
        if self.mode == 'learned' and order:
            try:
                result = learned.rank(query, order, index.products)
                self.method, self.reason = 'learned', 'lambdamart'
                return result
            except Exception:
                self.degraded = True
                self.reason = 'rank_model_unavailable'
                return order, scores
        ranked, values = self.rank(query, order, scores, index, top_k)
        if self.mode == "auto" and self.reason != "exact_title" and len(ranked) > 1:
            # Keep candidates matching explicit model terms ahead of weaker title matches.
            terms = set(words(query)) - {"for", "the", "and", "with", "under", "above", "or", "a", "in"}
            support = {pid: len(terms.intersection(words(index.products[pid]["name"]))) for pid in ranked}
            best = max(support.values())
            if best:
                anchored = [pid for pid in ranked if support[pid] == best]
                ranked = anchored + [pid for pid in ranked if support[pid] != best]
            ranked = diversify(ranked, index.products, top_k, support)
        return ranked, values

    def rank(self, query, order, scores, index, top_k):
        if self.mode == "0":
            self.reason = "disabled"
            return order, scores
        pool = order
        if self.mode == "auto":
            tokens = words(query)
            exact = [pid for pid in order if words(index.products[pid]["name"]) == tokens]
            if exact:
                self.reason = "exact_title"
                return exact + [pid for pid in order if pid not in exact], scores
            if len(order) < 2:
                self.reason = "single_candidate"
                return order, scores
            if not re.search(r"\b(for|preferably|prefer|ideally|quiet|lightweight|comfortable|gaming|portable|long)\b", query, re.I):
                self.reason = "structured_or_lookup"
                return order, scores
            # Soft estimate from local CPU profiling. Cold model loads can exceed this.
            remaining = self.budget_ms - (perf_counter() - self.started) * 1000
            capacity = int(remaining // 40)
            if capacity < min(len(order), top_k):
                self.reason = "budget_spent"
                return order, scores
            pool = order[:capacity]
        try:
            ranked, values = index.rescore(query, pool, top_k, self.loader())
        except Exception as exc:
            logging.warning("Reranker unavailable (%s)", type(exc).__name__)
            self.degraded = True
            self.reason = "reranker_unavailable"
            return order, scores
        self.method = "reranked"
        self.reason = "intent" if self.mode == "auto" else "enabled"
        return ranked, values


def diversify(order, products, limit, support=None):
    """Keep the first hit and favor new brands/families within a narrow rank window."""
    pending = list(order)
    chosen, brands, families = [], {}, {}
    while pending and len(chosen) < limit:
        def signature(pid):
            item = products[pid]
            brand = item.get("brand", "").casefold()
            family = tuple(t for t in words(item["name"]) if t != brand)[:1]
            return brand, (brand, family)

        def penalty(position):
            brand, family = signature(pending[position])
            if support and support[pending[position]] < support[pending[0]]:
                return float("inf")
            return position + 1.25 * brands.get(brand, 0) + 2 * families.get(family, 0)

        best = min(range(min(4, len(pending))), key=penalty)
        pid = pending.pop(best)
        brand, family = signature(pid)
        brands[brand] = brands.get(brand, 0) + 1
        families[family] = families.get(family, 0) + 1
        chosen.append(pid)
    return chosen + pending
