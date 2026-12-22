"""Kaggle GPU job: fine-tune small embedding models on real shopping queries and compare them.

Self-contained on purpose: Kaggle runs this file alone. Input is pairs.parquet from tools.export_training_pairs.
"""
import json
import math
import random
import time
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from huggingface_hub import model_info
from sentence_transformers import SentenceTransformer
from transformers import get_linear_schedule_with_warmup

SMOKE = False
OUT = Path("/kaggle/working")
MODELS = {"minilm": "sentence-transformers/all-MiniLM-L6-v2", "bge": "BAAI/bge-small-en-v1.5", "gte": "thenlper/gte-small"}
LENGTH, BATCH, EPOCHS, RATE, SCALE = 96, 128, 2, 2e-5, 20.0


@torch.inference_mode()
def encode(model, texts):
    return model.encode(texts, batch_size=256, convert_to_tensor=True, normalize_embeddings=True,
                        show_progress_bar=False).float()


def evaluate(model, queries, judged, ids, docs):
    """Retrieval over every product in the training pool. Unjudged products count as irrelevant."""
    model.eval()
    with torch.autocast("cuda", dtype=torch.float16):
        corpus, asked = encode(model, docs), encode(model, queries)
    top = torch.cat([(asked[i:i + 100] @ corpus.T).topk(100).indices for i in range(0, len(queries), 100)]).cpu().tolist()

    def gain(grades):
        return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(grades[:10]))

    scores = defaultdict(list)
    for grades, rows in zip(judged, top):
        ranked = [ids[i] for i in rows]
        exact = {pid for pid, grade in grades.items() if grade == 3}
        scores["ndcg_at_10"].append(gain([grades.get(pid, 0) for pid in ranked]) / (gain(sorted(grades.values(), reverse=True)) or 1))
        if exact:
            scores["exact_recall_at_100"].append(len(exact & set(ranked)) / len(exact))
    return {name: round(float(np.mean(values)), 4) for name, values in scores.items()}


def examples(train):
    """(query ID, query, exact product, a product judged worse for the same query or None)."""
    rows = []
    for query_id, group in train.groupby("query_id", sort=True):
        exact = group[group.grade == 3].doc.tolist()
        worse = group[group.grade <= 1].doc.tolist() or group[group.grade == 2].doc.tolist()
        query = group["query"].iloc[0]
        rows.extend((query_id, query, doc, worse) for doc in exact)
    return rows


def fit(name, base, rows, evaluation):
    random.seed(7)
    torch.manual_seed(7)
    model = SentenceTransformer(base, device="cuda").float()
    model.max_seq_length = LENGTH
    before = evaluate(model, *evaluation)
    print(name, "before", before, flush=True)
    steps = math.ceil(len(rows) / BATCH) * EPOCHS
    optimizer = torch.optim.AdamW(model.parameters(), lr=RATE, weight_decay=0.01)
    schedule = get_linear_schedule_with_warmup(optimizer, steps // 20, steps)
    scaler = torch.amp.GradScaler("cuda")
    started, step = time.time(), 0

    def embed(texts):
        features = {key: value.to("cuda") if torch.is_tensor(value) else value for key, value in model.tokenize(texts).items()}
        return torch.nn.functional.normalize(model(features)["sentence_embedding"], dim=1)

    for epoch in range(EPOCHS):
        model.train()
        order = rows[:]
        random.shuffle(order)
        for start in range(0, len(order), BATCH):
            batch = order[start:start + BATCH]
            hard = [(i, random.choice(row[3])) for i, row in enumerate(batch) if row[3]]
            with torch.autocast("cuda", dtype=torch.float16):
                asked = embed([row[1] for row in batch])
                offered = embed([row[2] for row in batch] + [doc for _, doc in hard])
            logits = SCALE * asked.float() @ offered.float().T
            ids = torch.tensor([row[0] for row in batch], device="cuda")
            # Another exact product of the same query is not a negative.
            clash = (ids[:, None] == ids[None, :]) & ~torch.eye(len(batch), dtype=torch.bool, device="cuda")
            logits[:, :len(batch)] = logits[:, :len(batch)].masked_fill(clash, -1e4)
            # A hard negative counts only for its own query.
            if hard:
                owner = torch.tensor([i for i, _ in hard], device="cuda")
                other = owner[None, :] != torch.arange(len(batch), device="cuda")[:, None]
                logits[:, len(batch):] = logits[:, len(batch):].masked_fill(other, -1e4)
            loss = torch.nn.functional.cross_entropy(logits, torch.arange(len(batch), device="cuda"))
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            optimizer.zero_grad(set_to_none=True)
            schedule.step()
            step += 1
            if step % 200 == 0:
                print(name, f"step {step}/{steps} loss {loss.item():.4f} {time.time() - started:.0f}s", flush=True)
        print(name, "epoch", epoch + 1, evaluate(model, *evaluation), flush=True)
    result = {"base": base, "revision": model_info(base).sha, "length": LENGTH, "examples": len(rows), "before": before,
              "after": evaluate(model, *evaluation), "seconds": round(time.time() - started)}
    model.save(str(OUT / name))
    return result


def main():
    frame = pd.read_parquet(next(Path("/kaggle/input").rglob("pairs.parquet")))
    train, tune = frame[frame.split == "train"], frame[frame.split == "tune"]
    products = frame.drop_duplicates("product_id")
    queries, judged = [], []
    for _, group in tune.groupby("query_id", sort=True):
        queries.append(group["query"].iloc[0])
        judged.append(dict(zip(group.product_id, group.grade.tolist())))
    rows = examples(train)
    if SMOKE:
        rows, products, queries, judged = rows[:640], products.head(2000), queries[:50], judged[:50]
    evaluation = (queries, judged, products.product_id.tolist(), products.doc.tolist())
    report = {"gpu": torch.cuda.get_device_name(), "torch": torch.__version__, "corpus": len(products)}
    for name, base in MODELS.items():
        report[name] = fit(name, base, rows, evaluation)
        (OUT / "report.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
