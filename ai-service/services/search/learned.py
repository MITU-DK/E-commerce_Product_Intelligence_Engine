"""LambdaMART ranking of retrieved candidates, from title overlap and both retrieval scores.

tools.train_esci fits the bundled model on human relevance labels with these same features.
"""

from functools import lru_cache
from pathlib import Path
import math
import os

from rapidfuzz.fuzz import token_set_ratio, ratio, partial_ratio
from services.search.ranking import words


def features(query, item, lexical, cosine, best_lexical, best_cosine):
    """`lexical` and `cosine` are this candidate's scores. The best values are the highest in its pool."""
    terms = words(query)
    title = words(item["name"])
    q, t = set(terms), set(title)
    overlap = len(q & t)
    numbers = {term for term in q if any(c.isdigit() for c in term)}
    left, right = " ".join(terms), " ".join(title)
    brand = set(words(item.get("brand") or ""))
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
        lexical,
        lexical / max(best_lexical, 1e-6),
        cosine,
        best_cosine - cosine,
        int(bool(brand) and brand <= q),
    ]


def matrix(query, items, signals):
    """One feature row per candidate. `signals` holds (BM25 score, cosine) pairs in the same order."""
    best_lexical = max(lexical for lexical, _ in signals)
    best_cosine = max(cosine for _, cosine in signals)
    return [features(query, item, lexical, cosine, best_lexical, best_cosine)
            for item, (lexical, cosine) in zip(items, signals, strict=True)]


def artifact():
    return os.getenv("RANK_MODEL") or str(Path(__file__).resolve().parents[2] / "models" / "esci.txt")


@lru_cache(maxsize=1)
def load(path):
    from lightgbm import Booster

    return Booster(model_file=str(Path(path)))


def rank(query, order, products, signals):
    rows = matrix(query, [products[pid] for pid in order], [signals[pid] for pid in order])
    scores = load(artifact()).predict(rows, num_threads=1)
    if not all(math.isfinite(s) for s in scores):
        raise ValueError("Invalid ranking scores")
    values = dict(zip(order, map(float, scores), strict=True))
    return sorted(order, key=lambda pid: -values[pid]), values
