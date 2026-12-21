"""Deterministic cross-seller fixture. Labels come from controlled listing edits."""
from collections import Counter
import json

from services.search.entities import Entities


def evaluate():
    products, cases = {}, []
    for i in range(40):
        brand = ("Dell", "Lenovo", "Acer", "Asus")[i % 4]
        code = f"AX{10000 + 2 * i}"
        title = f"{brand} Studio {code} Laptop"
        seed = f"{i}-seed"
        products[seed] = dict(name=title, price=1000, category="laptop", brand=brand,
                              specs=dict(ram="16GB", storage="512GB", color="silver", seller="store-a"))
        examples = [
            ("reorder", f"{brand} Laptop Studio {code}", {}, True),
            ("typo", title.replace("Laptop", "Laptpo"), {}, True),
            ("extra words", title + " for students", {}, True),
            ("case", title.upper(), {}, True),
            ("ram", title, {"ram": "32GB"}, False),
            ("color", title, {"color": "blue"}, False),
            ("model", title.replace(code, f"AX{10001 + 2*i}"), {}, False),
            ("edition", title + " Pro", {}, False),
            ("condition", title + " renewed", {}, False),
            ("storage", title, {"storage": "1TB"}, False),
        ]
        for label, name, spec, expected in examples:
            key = f"{i}-{label}"
            products[key] = dict(products[seed], name=name,
                                 specs=dict(products[seed]["specs"], seller=label, **spec))
            cases.append((seed, key, label, expected))
    groups = Entities(products)
    counts, errors = Counter(), Counter()
    for seed, key, label, truth in cases:
        predicted = key in groups.siblings.get(seed, ())
        counts[("true_" if truth == predicted else "false_") + ("positive" if predicted else "negative")] += 1
        if truth != predicted:
            errors[label] += 1
    tp = counts["true_positive"]
    return dict(pairs=len(cases), counts=counts, errors=errors,
                precision=tp / max(1, tp + counts["false_positive"]),
                recall=tp / max(1, tp + counts["false_negative"]))


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2))
