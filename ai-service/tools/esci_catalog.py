"""Real marketplace catalog, queries and human relevance labels from the public ESCI dataset.

The catalog holds every product judged for the 8,956 held-out US queries, plus the products of 5,000 training
queries. The training queries fit and select rankers. Held-out queries are only read by tools.evaluate_esci.
Vectors are cached in .local/esci-eval so an interrupted run resumes.
"""
import hashlib
import json
import math
import random
from collections import defaultdict
from pathlib import Path

import duckdb
import numpy as np

import config
from services.catalog import qdrant_store as store
from services.search.ranking import catalog_metadata, digest, document, normalize

REVISION = "7916cdf6ab75a462e77f20ab40428a10923998d5"
SOURCE = "https://github.com/amazon-science/esci-data/tree/" + REVISION
DATA = Path(".local/esci")
DIGESTS = {
    "examples": "4a735b693b4a424a6fc67f5be6e4c811495c488bbf66d02a602d308b2744263a",
    "products": "25124442d064d64b26f74082d6fa09438d679efc0c183cf28d19064a2b65a265",
}
GRADES = {"E": 3, "S": 2, "C": 1, "I": 0}
CACHE = Path(".local/esci-eval")
TRAINING, TUNING = 4000, 1000
CHUNK = 10_000


def dataset(key):
    path = DATA / f"shopping_queries_dataset_{key}.parquet"
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != DIGESTS[key]:
            raise ValueError(f"Check the source revision and download of {path}")
    return str(path)


def ndcg(ranked, judged, k=10):
    """nDCG with exponential gains. Products nobody judged count as irrelevant, so this is a lower bound."""
    def dcg(grades):
        return sum((2 ** grade - 1) / math.log2(i + 2) for i, grade in enumerate(grades[:k]))
    ideal = dcg(sorted(judged.values(), reverse=True))
    return dcg([judged.get(pid, 0) for pid in ranked[:k]]) / ideal if ideal else 0.0


def load():
    """Return (products, splits). Splits map test, train and tune to {query: {supplier ID: grade}}."""
    db = duckdb.connect(config={"threads": 4, "memory_limit": "2GB"})
    examples, products = dataset("examples"), dataset("products")
    rows = db.execute("""SELECT query_id,query,product_id,esci_label,split FROM read_parquet(?)
        WHERE small_version=1 AND product_locale='us' ORDER BY query_id,product_id""", [examples]).fetchall()
    held_out = {query.strip().casefold() for _, query, _, _, split in rows if split == "test"}
    # The same text must never appear on both sides, whatever its query ID.
    usable = sorted({qid for qid, query, _, _, split in rows
                     if split == "train" and query.strip().casefold() not in held_out})
    random.Random(7).shuffle(usable)
    group = dict.fromkeys(usable[:TRAINING], "train")
    group.update(dict.fromkeys(usable[TRAINING:TRAINING + TUNING], "tune"))
    grades, text = defaultdict(dict), {}
    for qid, query, pid, label, split in rows:
        if split == "test" or qid in group:
            text[qid] = query
            grades["test" if split == "test" else group[qid], qid][pid] = GRADES[label]
    wanted = sorted({pid for judged in grades.values() for pid in judged})
    found = db.execute("""SELECT product_id,product_title,product_brand,product_color FROM read_parquet(?)
        WHERE product_locale='us' AND product_id IN (SELECT unnest(?::varchar[])) ORDER BY 1""",
                       [products, wanted]).fetchall()
    db.close()
    items = []
    for pid, title, brand, color in found:
        if title := (title or "").strip():
            brand, category = catalog_metadata(title, (brand or "").strip())
            items.append(dict(id=pid, name=title, brand=brand, category=category, price=None, rating=None,
                              description="", specs={"color": color} if color else {}))
    splits = defaultdict(list)
    for (split, qid), judged in grades.items():
        splits[split].append((text[qid], judged))
    return items, dict(splits)


class CachedEncoder:
    """The production encoder with catalog vectors stored on disk. Queries are always encoded live."""

    def __init__(self, items):
        self.model = store.encoder()
        texts = sorted({document(normalize(item)) for item in items}, key=lambda text: (len(text), text))
        # Vectors from one model must never be read back as another's.
        name = config.EMBEDDING_MODEL_NAME
        folder = CACHE / digest(texts if name == "all-MiniLM-L6-v2" else [name, texts])[:16]
        folder.mkdir(parents=True, exist_ok=True)
        blocks = []
        for start in range(0, len(texts), CHUNK):
            path = folder / f"{start}.npy"
            if not path.exists():
                partial = path.with_suffix(".partial.npy")
                np.save(partial, self.model.encode(texts[start:start + CHUNK], batch_size=64, show_progress_bar=False))
                partial.rename(path)
            blocks.append(np.load(path))
            print(json.dumps({"encoded": min(start + CHUNK, len(texts)), "of": len(texts)}), flush=True)
        self.vectors = np.concatenate(blocks)
        self.rows = {text: i for i, text in enumerate(texts)}

    def encode(self, texts, **kwargs):
        if all(text in self.rows for text in texts):
            return self.vectors[[self.rows[text] for text in texts]]
        return self.model.encode(texts, **kwargs)
