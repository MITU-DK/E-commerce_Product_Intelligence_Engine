"""Kaggle GPU job: fine-tune a large teacher reranker, then distil it into CPU-sized students.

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
from transformers import AutoModelForSequenceClassification, AutoTokenizer, get_linear_schedule_with_warmup

SMOKE = False
OUT = Path("/kaggle/working")
GOLD = {3: 1.0, 2: 0.4, 1: 0.1, 0: 0.0}
TEACHER = dict(name="teacher", base="microsoft/deberta-v3-base", length=128, batch=64, epochs=2, rate=2e-5)
STUDENTS = [dict(name=f"student-l{n}", base=f"cross-encoder/ms-marco-MiniLM-L{n}-v2", length=64, batch=128,
                 epochs=3, rate=3e-5) for n in (6, 12)]


def ndcg(grades, scores, k=10):

    def gain(ordered):
        return sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(ordered[:k]))

    ideal = gain(sorted(grades, reverse=True))
    return gain([grades[i] for i in np.argsort(-scores, kind="stable")]) / ideal if ideal else 0.0


def evaluate(scores, frame):
    groups = defaultdict(list)
    for row, query_id in enumerate(frame.query_id):
        groups[query_id].append(row)
    grades = frame.grade.to_numpy()
    return round(float(np.mean([ndcg(grades[rows].tolist(), scores[rows]) for rows in groups.values()])), 4)


@torch.inference_mode()
def predict(model, tokenizer, frame, length):
    model.eval()
    order = np.argsort((frame["query"].str.len() + frame.doc.str.len()).to_numpy())
    scores = np.zeros(len(frame), dtype=np.float32)
    for start in range(0, len(frame), 256):
        rows = order[start:start + 256]
        batch = tokenizer(frame["query"].iloc[rows].tolist(), frame.doc.iloc[rows].tolist(), padding=True,
                          truncation=True, max_length=length, return_tensors="pt").to("cuda")
        with torch.autocast("cuda", dtype=torch.float16):
            scores[rows] = model(**batch).logits[:, 0].float().cpu().numpy()
    return scores


def fit(job, train, targets, tune):
    random.seed(7)
    torch.manual_seed(7)
    tokenizer = AutoTokenizer.from_pretrained(job["base"])
    model = AutoModelForSequenceClassification.from_pretrained(
        job["base"], num_labels=1, ignore_mismatched_sizes=True).float().to("cuda")
    before = evaluate(predict(model, tokenizer, tune, job["length"]), tune)
    steps = math.ceil(len(train) / job["batch"]) * job["epochs"]
    optimizer = torch.optim.AdamW(model.parameters(), lr=job["rate"], weight_decay=0.01)
    schedule = get_linear_schedule_with_warmup(optimizer, steps // 20, steps)
    scaler = torch.amp.GradScaler("cuda")
    queries, docs = train["query"].tolist(), train.doc.tolist()
    started, step = time.time(), 0
    for epoch in range(job["epochs"]):
        model.train()
        order = list(range(len(train)))
        random.shuffle(order)
        for start in range(0, len(order), job["batch"]):
            rows = order[start:start + job["batch"]]
            batch = tokenizer([queries[i] for i in rows], [docs[i] for i in rows], padding=True, truncation=True,
                              max_length=job["length"], return_tensors="pt").to("cuda")
            target = torch.tensor(targets[rows], device="cuda")
            with torch.autocast("cuda", dtype=torch.float16):
                logits = model(**batch).logits[:, 0]
            loss = torch.nn.functional.binary_cross_entropy_with_logits(logits.float(), target)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            optimizer.zero_grad(set_to_none=True)
            schedule.step()
            step += 1
            if step % 200 == 0:
                print(job["name"], f"step {step}/{steps} loss {loss.item():.4f} {time.time() - started:.0f}s", flush=True)
        print(job["name"], "epoch", epoch + 1, "tune nDCG@10", evaluate(predict(model, tokenizer, tune, job["length"]), tune), flush=True)
    result = {"base": job["base"], "revision": model_info(job["base"]).sha, "length": job["length"],
              "tune_ndcg_before": before, "tune_ndcg_after": evaluate(predict(model, tokenizer, tune, job["length"]), tune),
              "seconds": round(time.time() - started)}
    model.save_pretrained(OUT / job["name"])
    tokenizer.save_pretrained(OUT / job["name"])
    print(job["name"], json.dumps(result), flush=True)
    return model, tokenizer, result


def main():
    frame = pd.read_parquet(next(Path("/kaggle/input").rglob("pairs.parquet")))
    train, tune = (frame[frame.split == split].reset_index(drop=True) for split in ("train", "tune"))
    if SMOKE:
        train, tune = train.head(640), tune.head(640)
    gold = train.grade.map(GOLD).to_numpy(np.float32)
    report = {"gpu": torch.cuda.get_device_name(), "torch": torch.__version__, "pairs": len(train)}
    model, tokenizer, report["teacher"] = fit(TEACHER, train, gold, tune)
    taught = 1 / (1 + np.exp(-predict(model, tokenizer, train, TEACHER["length"])))
    np.save(OUT / "teacher_scores.npy", taught.astype(np.float32))
    del model
    torch.cuda.empty_cache()
    soft = (0.5 * taught + 0.5 * gold).astype(np.float32)
    for job in STUDENTS:
        _, _, report[job["name"]] = fit(job, train, soft, tune)
        (OUT / "report.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
