"""Write labelled (query, product text) pairs for GPU training. Held-out test queries are never written.

Queries used to fit LambdaMART are left out too, so its retrieval features stay honest on that data.
Product text is built by the same functions the search service uses.

Run from ai-service: python -m tools.export_training_pairs
"""
import json
import random
from pathlib import Path

import duckdb

from services.search.ranking import catalog_metadata, document, normalize
from tools.esci_catalog import GRADES, TRAINING, TUNING, dataset

OUT = Path(".local/training")


def run():
    db = duckdb.connect(config={"threads": 4, "memory_limit": "3GB"})
    examples, products = dataset("examples"), dataset("products")
    rows = db.execute("""SELECT query_id,query,product_id,esci_label,split FROM read_parquet(?)
        WHERE small_version=1 AND product_locale='us' ORDER BY query_id,product_id""", [examples]).fetchall()
    held_out = {query.strip().casefold() for _, query, _, _, split in rows if split == "test"}
    usable = sorted({qid for qid, query, _, _, split in rows
                     if split == "train" and query.strip().casefold() not in held_out})
    # The same shuffle as tools.esci_catalog, so both agree on which queries are which.
    random.Random(7).shuffle(usable)
    group = dict.fromkeys(usable[TRAINING + TUNING:], "train")
    group.update(dict.fromkeys(usable[TRAINING:TRAINING + TUNING], "tune"))
    wanted = sorted({pid for qid, _, pid, _, split in rows if split == "train" and qid in group})
    found = db.execute("""SELECT product_id,product_title,product_brand,product_color FROM read_parquet(?)
        WHERE product_locale='us' AND product_id IN (SELECT unnest(?::varchar[]))""", [products, wanted]).fetchall()
    text = {}
    for pid, title, brand, color in found:
        if title := (title or "").strip():
            brand, category = catalog_metadata(title, (brand or "").strip())
            text[pid] = document(normalize(dict(id=pid, name=title, brand=brand, category=category, price=None,
                                                rating=None, description="",
                                                specs={"color": color} if color else {})))
    pairs = [(qid, query, pid, text[pid], GRADES[label], group[qid])
             for qid, query, pid, label, split in rows if split == "train" and qid in group and pid in text]
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "pairs.jsonl"
    with path.open("w") as file:
        for qid, query, pid, doc, grade, split in pairs:
            file.write(json.dumps({"query_id": qid, "query": query, "product_id": pid, "doc": doc,
                                   "grade": grade, "split": split}) + "\n")
    db.execute("COPY (SELECT * FROM read_json_auto(?)) TO '" + str(OUT / "pairs.parquet") + "' (FORMAT parquet, COMPRESSION zstd)",
               [str(path)])
    path.unlink()
    db.close()
    counts = {split: len({p[0] for p in pairs if p[5] == split}) for split in ("train", "tune")}
    return {"pairs": len(pairs), "queries": counts, "file": str(OUT / "pairs.parquet")}


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
