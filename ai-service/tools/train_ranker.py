"""Train only from completed reviews. Never fit on the evaluation questions."""

import argparse
import json
from pathlib import Path
from statistics import mean
import math
from lightgbm import LGBMRanker
from tools.judgments import score
from services.search.learned import features


def read(folder):
    labels, ranks = [
        json.loads((Path(folder) / name).read_text()) for name in ("ratings.json", "rankings.json")
    ]
    score(labels, ranks)
    return labels, ranks


def train(training, validation, target):
    train_set, _ = read(training)
    held, baseline = read(validation)
    queries = {c["query"].casefold().strip() for c in train_set["data"]}
    if any(c["query"].casefold().strip() in queries for c in held["data"]):
        raise ValueError("Training and validation queries overlap")
    x, y, sizes = [], [], []
    for case in train_set["data"]:
        rows = case["candidates"]
        if len({c["grade"] for c in rows}) < 2:
            continue
        sizes.append(len(rows))
        x.extend(features(case["query"], c) for c in rows)
        y.extend(c["grade"] for c in rows)
    if len(sizes) < 2:
        raise ValueError("Need multiple queries with different relevance grades")
    model = LGBMRanker(
        objective="lambdarank",
        n_estimators=50,
        num_leaves=7,
        min_child_samples=3,
        verbosity=-1,
        n_jobs=1,
        random_state=42,
    )
    model.fit(x, y, group=sizes)
    scores = []
    for case in held["data"]:
        rows = case["candidates"]
        if not any(c["grade"] for c in rows):
            continue

        def dcg(ranking):
            return sum((2 ** c["grade"] - 1) / math.log2(i + 2) for i, c in enumerate(ranking[:5]))

        pred = model.booster_.predict([features(case["query"], c) for c in rows], num_threads=1)
        ranked = [rows[i] for i in sorted(range(len(rows)), key=lambda i: -pred[i])]
        ideal = dcg(sorted(rows, key=lambda c: -c["grade"]))
        scores.append(dcg(ranked) / ideal)
    if not scores:
        raise ValueError("No graded relevant candidates in validation")
    model.booster_.save_model(str(target))
    return dict(
        training_groups=len(sizes),
        validation_groups=len(scores),
        pooled_ndcg_at_5=mean(scores),
        baselines=score(held, baseline),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("training", "validation", "target"):
        parser.add_argument(name, type=Path)
    print(json.dumps(train(**vars(parser.parse_args())), indent=2))
