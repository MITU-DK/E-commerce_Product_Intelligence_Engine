"""Optional LambdaMART ranking. Query and candidate features match the blind review format."""

from functools import lru_cache
from pathlib import Path
import math
import os

from rapidfuzz.fuzz import token_set_ratio, ratio, partial_ratio
from services.search.ranking import words


def features(query, item):
    terms = words(query)
    title = words(item["name"])
    q, t = set(terms), set(title)
    overlap = len(q & t)
    numbers = {term for term in q if any(c.isdigit() for c in term)}
    left, right = " ".join(terms), " ".join(title)
    return [
        overlap,
        overlap / max(1, len(q)),
        overlap / max(1, len(t)),
        token_set_ratio(left, right) / 100,
        ratio(left, right) / 100,
        partial_ratio(left, right) / 100,
        len(title),
        len(terms),
        int(left in right),
        len(numbers - t),
        len(numbers & t),
        len(q & set(title[:4])),
        len(q & set(title[:10])),
        sum(len(term) for term in q & t),
        len(q - t),
    ]


def artifact():
    return os.getenv("RANK_MODEL") or str(Path(__file__).resolve().parents[2] / "models" / "esci.txt")


@lru_cache(maxsize=1)
def load(path):
    from lightgbm import Booster

    return Booster(model_file=str(Path(path)))


def rank(query, order, products):
    scores = load(artifact()).predict([features(query, products[i]) for i in order], num_threads=1)
    if not all(math.isfinite(s) for s in scores):
        raise ValueError("Invalid ranking scores")
    values = dict(zip(order, map(float, scores), strict=True))
    return sorted(order, key=lambda pid: -values[pid]), values
