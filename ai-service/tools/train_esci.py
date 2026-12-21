"""Reproduce a title-only ranking comparison on public ESCI annotations."""

import hashlib
from itertools import groupby
import json
import math
from pathlib import Path
import random
from statistics import mean

import duckdb
import numpy as np
from lightgbm import LGBMRanker

from services.search.learned import features
from services.search.ranking import BM25

DATA = Path(".local/esci")
REVISION = "7916cdf6ab75a462e77f20ab40428a10923998d5"
DIGESTS = {
    "examples": "4a735b693b4a424a6fc67f5be6e4c811495c488bbf66d02a602d308b2744263a",
    "products": "25124442d064d64b26f74082d6fa09438d679efc0c183cf28d19064a2b65a265",
}
GRADES = {"E": 3, "S": 2, "C": 1, "I": 0}


def dataset(key):
    path = DATA / f"shopping_queries_dataset_{key}.parquet"
    with path.open("rb") as file:
        if hashlib.file_digest(file, "sha256").hexdigest() != DIGESTS[key]:
            raise ValueError(f"Check the source revision and download of {path}")
    return str(path)


def batches(db, split):
    rows = db.execute(
        """
      SELECT e.query_id,e.query,e.esci_label,coalesce(p.product_title,'')
      FROM read_parquet(?) e JOIN read_parquet(?) p USING(product_id,product_locale)
      WHERE e.small_version=1 AND e.product_locale='us' AND e.split=?
      ORDER BY e.query_id,e.product_id
    """,
        [dataset("examples"), dataset("products"), split],
    )

    def stream():
        while batch := rows.fetchmany(8192):
            yield from batch

    for _, group in groupby(stream(), key=lambda row: row[0]):
        items = list(group)
        yield items[0][1], [row[3] for row in items], [GRADES[row[2]] for row in items]


def dcg(labels, order):
    return sum((2 ** labels[i] - 1) / math.log2(k + 2) for k, i in enumerate(order[:5]))


def run():
    db = duckdb.connect(config={"threads": 2, "memory_limit": "512MB"})
    rng = random.Random(42)
    seen = set()
    blocks, grades, groups = [], [], []
    for query, titles, labels in batches(db, "train"):
        seen.add(query.strip().casefold())
        blocks.append(np.asarray([features(query, {"name": name}) for name in titles], dtype=np.float32))
        grades.extend(labels)
        groups.append(len(titles))
    ranker = LGBMRanker(
        objective="lambdarank",
        n_estimators=90,
        num_leaves=15,
        min_child_samples=50,
        random_state=42,
        n_jobs=2,
        verbosity=-1,
    )
    ranker.fit(np.concatenate(blocks), grades, group=groups)
    del blocks
    scores = []
    excluded = empty = pairs = 0
    for query, titles, labels in batches(db, "test"):
        if query.strip().casefold() in seen:
            excluded += 1
            continue
        ids = list(range(len(titles)))
        ideal = dcg(labels, sorted(ids, key=labels.__getitem__, reverse=True))
        if not ideal:
            empty += 1
            continue
        rng.shuffle(ids)
        index = BM25(dict(enumerate(titles)))
        baseline = index.ranked_scores(query, set(ids), len(ids))
        keywords = sorted(ids, key=lambda i: -baseline.get(i, 0))
        x = [features(query, {"name": name}) for name in titles]
        pred = ranker.booster_.predict(x, num_threads=1)
        learned = sorted(ids, key=lambda i: -pred[i])
        scores.append([dcg(labels, order) / ideal for order in (keywords, learned)])
        pairs += len(ids)
    db.close()
    Path("models").mkdir(exist_ok=True)
    ranker.booster_.save_model("models/esci.txt")
    return dict(
        source="https://github.com/amazon-science/esci-data/tree/" + REVISION,
        locale="us",
        small_version=1,
        grades=GRADES,
        training_queries=len(groups),
        training_pairs=len(grades),
        evaluated_queries=len(scores),
        evaluated_pairs=pairs,
        zero_gain_queries=empty,
        overlapping_queries_excluded=excluded,
        ndcg_at_5=dict(zip(["pool_bm25", "lambdamart"], [round(mean(col), 5) for col in zip(*scores)])),
    )


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
