"""Offline recommendation checks using deterministic seeds and measurable proxy outcomes."""
import json
from statistics import mean

from services.search.recommendations import recommend
from services.search.snapshot import active_snapshot


def evaluate(index, count=50):
    seeds = sorted(index.products)[:count]
    report = {}
    for preference in ("similarity", "price", "brand", "rating"):
        rows = []
        served = 0
        for pid in seeds:
            seed = index.products[pid]
            hits = recommend(index, pid, {}, True, 3, preference)
            served += bool(hits)
            for row in hits:
                assert row["price"] < seed["price"] and row["category"] == seed["category"]
                assert row["product_id"] not in index.entities.siblings.get(pid, (pid,))
                rows.append((row["similarity"], row["saving"], row["brand"] == seed["brand"], row["rating"]))
        if not rows:
            raise ValueError("No cheaper alternatives for these seeds")
        report[preference] = {"seeds": len(seeds), "served": served, "suggestions": len(rows)}
        for key, values in zip(("cosine", "saving_inr", "same_brand", "rating"), zip(*rows)):
            known = [value for value in values if value is not None]
            report[preference][key] = round(mean(known), 4) if known else None
    return report


if __name__ == "__main__":
    print(json.dumps(evaluate(active_snapshot()), indent=2))
