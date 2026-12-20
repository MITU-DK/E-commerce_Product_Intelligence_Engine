"""Request-local diagnostics. Keep one sample per first failed rule."""
from time import perf_counter


class SearchTrace:
    def __init__(self):
        self.started = self.previous = perf_counter()
        self.eligible = 0
        self.rejections = {}
        self.timings = {}
        self.products = {}
        self.ranks = {"keyword": [], "dense": [], "hybrid": [], "reranked": []}

    def mark(self, stage):
        now = perf_counter()
        self.timings[stage] = round((now - self.previous) * 1000, 3)
        self.previous = now

    def reject(self, rule, product):
        if rule not in self.rejections:
            field = "brand" if rule in ("brands", "excluded_brands") else rule.split("_")[-1]
            actual = product.get(field, product["specs"].get(field))
            self.rejections[rule] = {"count": 0, "name": product["name"], "actual": actual}
        self.rejections[rule]["count"] += 1

    def record(self, stage, order, scores, catalog):
        for pid in order:
            item = catalog[pid]
            self.products[pid] = {key: item.get(key) for key in ("name", "price", "brand", "rating")}
            self.ranks[stage].append({"id": pid, "score": float(scores[pid])})
        self.previous = perf_counter()
