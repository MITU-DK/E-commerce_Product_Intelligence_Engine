"""Qdrant and model clients, plus the alias that points at the active catalog version."""
import os
from functools import lru_cache

from qdrant_client import QdrantClient

import config

ALIAS = config.COLLECTION_NAME + "_active"
SCROLL_PAGE = 1000


@lru_cache(maxsize=1)
def database():
    if config.QDRANT_URL and config.QDRANT_API_KEY:
        return QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY, timeout=60)
    return QdrantClient(host=config.QDRANT_HOST, port=config.QDRANT_PORT, timeout=60)


@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import SentenceTransformer
    root = os.getenv("MODEL_DIR")
    if root:
        return SentenceTransformer(os.path.join(root, "encoder"))
    name = config.EMBEDDING_MODEL_NAME
    return SentenceTransformer(name, revision=config.TUNED_REVISION if name == config.TUNED_ENCODER else None)


@lru_cache(maxsize=1)
def reranker():
    import torch
    from sentence_transformers import CrossEncoder
    root = os.getenv("MODEL_DIR")
    model = CrossEncoder(os.path.join(root, "reranker") if root else config.RERANKER_MODEL_NAME)
    # Names come first in a document. Longer inputs cost time and did not rank better on ESCI tuning queries.
    model.max_length = 64
    # Int8 weights take about a third off CPU time. Scores correlate 0.99 with the original model.
    torch.ao.quantization.quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8, inplace=True)
    return model


def current(db):
    return next((a.collection_name for a in db.get_aliases().aliases if a.alias_name == ALIAS), None)


def records(db, name):
    offset = None
    while True:
        items, offset = db.scroll(name, limit=SCROLL_PAGE, offset=offset, with_payload=True, with_vectors=False)
        yield from items
        if offset is None:
            return
