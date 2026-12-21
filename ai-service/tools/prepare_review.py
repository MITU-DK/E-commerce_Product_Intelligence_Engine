"""Freeze a blinded candidate pool without deriving labels from product names."""
import argparse
import json
from pathlib import Path

from tools.judgments import export_pool
from services.search.query_plan import interpret
from services.catalog.qdrant_store import reranker
from services.search.snapshot import active_snapshot
from services.search.search_trace import SearchTrace


def prepare(index, queries, model, folder):
    runs, groups = {}, {}
    for group, cases in queries.items():
        for query in cases:
            if query in runs:
                raise ValueError("Duplicate review query")
            plan = interpret(query)
            trace = SearchTrace()
            index.retrieve(plan["retrieval_query"], plan["filters"], 5, cross_encoder=model, trace=trace)
            runs[query] = {method: [row["id"] for row in rows[:5]] for method, rows in trace.ranks.items()}
            groups[query] = group
    export_pool(folder, index, runs, groups)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("--queries", type=Path, default=Path(__file__).with_name("review_queries.json"))
    args = cli.parse_args()
    prepare(active_snapshot(), json.loads(args.queries.read_text(encoding="utf-8")), reranker(), args.folder)
