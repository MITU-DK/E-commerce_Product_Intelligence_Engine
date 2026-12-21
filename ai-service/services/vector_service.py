"""Publish immutable Qdrant snapshots, then retrieve against one pinned version."""
import os
import math
from collections import defaultdict
import uuid
from functools import lru_cache

from qdrant_client import QdrantClient, models as m

import config
from services.entities import Entities
from services.discovery import Suggestions
from services.decisions import values
from services.catalog_store import catalog_writer, load_catalog, postgres_catalog
from services.query_plan import interpret
from services.ranking import BM25, digest, document, fuse, first_failure, normalize

ALIAS = config.COLLECTION_NAME + "_active"
BATCH = 50
INDEX_FORMAT = 2
MAX_LAYERS = 5



@lru_cache(maxsize=1)
def database():
    if config.QDRANT_URL and config.QDRANT_API_KEY:
        return QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY, timeout=60)
    return QdrantClient(host=config.QDRANT_HOST, port=config.QDRANT_PORT, timeout=60)


@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import SentenceTransformer
    root = os.getenv("MODEL_DIR")
    return SentenceTransformer(os.path.join(root, "encoder") if root else config.EMBEDDING_MODEL_NAME)


@lru_cache(maxsize=1)
def reranker():
    from sentence_transformers import CrossEncoder
    root = os.getenv("MODEL_DIR")
    return CrossEncoder(os.path.join(root, "reranker") if root else "cross-encoder/ms-marco-MiniLM-L-6-v2")


def current(db):
    return next((a.collection_name for a in db.get_aliases().aliases if a.alias_name == ALIAS), None)


def records(db, name):
    offset = None
    while True:
        items, offset = db.scroll(name, limit=100, offset=offset, with_payload=True, with_vectors=False)
        yield from items
        if offset is None:
            return


class Catalog:
    """Resolve immutable layers newest first. An older version can stay pinned during publication."""
    def __init__(self, db, name):
        self.products, self.signatures = {}, {}
        self.layers = {}
        self.hidden = defaultdict(set)
        seen = set()
        while name:
            if name in self.layers or len(self.layers) >= MAX_LAYERS:
                raise RuntimeError("Invalid catalog lineage")
            self.layers[name] = set()
            parent = None
            for record in records(db, name):
                payload = record.payload
                parent = payload.get("_parent")
                pid = record.id
                if pid in seen:
                    self.hidden[name].add(pid)
                    continue
                seen.add(pid)
                if payload.get("_deleted"):
                    self.hidden[name].add(pid)
                    continue
                self.layers[name].add(pid)
                self.signatures[pid] = payload.get("_embedding")
                self.products[pid] = {k: v for k, v in payload.items()
                                      if k not in {"_parent", "_embedding", "_deleted"}}
            name = parent


def publish(db, products, model):
    if not products:
        raise ValueError("Upload a nonempty catalog first")
    rows = {}
    for product in products:
        p = normalize(product)
        pid = p["product_id"]
        if pid in rows:
            raise ValueError("Duplicate product ID in catalog")
        rows[pid] = p

    old = current(db)
    version = digest([INDEX_FORMAT, config.EMBEDDING_MODEL_NAME, rows])
    prefix = config.COLLECTION_NAME + "_v_" + version[:20] + "_"
    if old and old.startswith(prefix):
        return {"indexed": len(rows), "embedded": 0, "reused": len(rows), "collection": old,
                "written": 0, "removed": 0, "mode": "unchanged"}

    previous = Catalog(db, old)
    removed = previous.products.keys() - rows.keys()
    changed = {pid for pid, row in rows.items() if previous.products.get(pid) != row}
    # A delta is cheaper only when fewer points change than a complete snapshot.
    delta = bool(old and changed.union(removed) and len(previous.layers) < MAX_LAYERS
                 and len(changed) + len(removed) < len(rows))
    parent = old if delta else None
    writes = sorted(changed if delta else rows.keys())
    tombstones = sorted(removed) if delta else []
    name = prefix + uuid.uuid4().hex[:10]
    db.create_collection(name, vectors_config=m.VectorParams(size=config.VECTOR_SIZE, distance=m.Distance.COSINE))
    embedded = 0
    try:
        for start in range(0, len(writes), BATCH):
            batch = writes[start:start+BATCH]
            texts = {pid: document(rows[pid]) for pid in batch}
            signatures = {pid: digest([config.EMBEDDING_MODEL_NAME, text]) for pid, text in texts.items()}
            vectors = {}
            for layer, ids in previous.layers.items():
                reuse = [pid for pid in batch if pid in ids and previous.signatures[pid] == signatures[pid]]
                if reuse:
                    vectors.update({r.id: r.vector for r in db.retrieve(
                        layer, ids=reuse, with_vectors=True, with_payload=False)})
            missing = [pid for pid in batch if pid not in vectors]
            if missing:
                encoded = model.encode([texts[pid] for pid in missing], show_progress_bar=False)
                vectors.update(zip(missing, encoded.tolist(), strict=True))
                embedded += len(missing)
            points = [m.PointStruct(id=pid, vector=vectors[pid],
                                    payload=dict(rows[pid], _embedding=signatures[pid], _parent=parent))
                      for pid in batch]
            db.upsert(name, points=points, wait=True)
        for start in range(0, len(tombstones), BATCH):
            points = [m.PointStruct(id=pid, vector=[0.] * config.VECTOR_SIZE,
                                    payload={"_deleted": True, "_parent": parent})
                      for pid in tombstones[start:start+BATCH]]
            db.upsert(name, points=points, wait=True)
        written = len(writes) + len(tombstones)
        if db.count(name, exact=True).count != written:
            raise RuntimeError("Incomplete index")
        if current(db) != old:
            raise RuntimeError("The active catalog changed during indexing")
    except Exception:
        db.delete_collection(name)
        raise
    # A network timeout while switching could mean the alias already moved.
    # Never delete the target after attempting publication.
    ops = [m.DeleteAliasOperation(delete_alias=m.DeleteAlias(alias_name=ALIAS))] if old else []
    ops.append(m.CreateAliasOperation(create_alias=m.CreateAlias(collection_name=name, alias_name=ALIAS)))
    db.update_collection_aliases(change_aliases_operations=ops)
    return {"indexed": len(rows), "embedded": embedded, "reused": len(rows)-embedded, "collection": name,
            "written": written, "removed": len(removed), "mode": "delta" if delta else "full"}


def publish_products(products):
    return publish(database(), products, encoder())


def process_and_upsert_embeddings(revision=None):
    if store := postgres_catalog():
        report = store.process(publish_products, revision)
        return {"status": "success", **report}
    with catalog_writer(config.CATALOG_PATH):
        products = load_catalog(config.CATALOG_PATH, revision)
        report = publish_products(products)
    return {"status": "success", **report}


class DenseUnavailable(RuntimeError):
    pass


class Snapshot:
    def __init__(self, db, name):
        self.db, self.name = db, name
        catalog = Catalog(db, name)
        self.products, self.layers = catalog.products, catalog.layers
        self.hidden = dict(catalog.hidden)
        self.all_ids = set(self.products)
        self.facets = defaultdict(set)
        for pid, row in self.products.items():
            for field in ("category", "brand"):
                self.facets[field, str(row.get(field, "")).casefold()].add(pid)
        self.categories = defaultdict(list)
        self.browse = list(self.products.values())
        self.demo = all(str(row.get("id", "")).startswith("demo-") for row in self.browse)
        if self.demo:
            self.browse.sort(key=lambda row: row["id"])
        for row in self.browse:
            self.categories[row["category"]].append(row)
        self.docs = {pid: document(row) for pid, row in self.products.items()}
        self.lexical = BM25(self.docs)
        self.entities = Entities(self.products)
        self.suggestions = Suggestions(self.products)
        self.decision_values = {pid: values(row) for pid,row in self.products.items()}

    def neighbors(self, vector, eligible, limit):
        candidates = []
        for layer, ids in self.layers.items():
            allowed = ids if eligible is self.all_ids else eligible & ids
            if not allowed:
                continue
            gate = None
            # A small delta shadows only a few points in its parent. Send the smaller side.
            hidden = self.hidden.get(layer, set())
            if len(ids) - len(allowed) + len(hidden) < len(allowed):
                denied = hidden if allowed is ids else hidden | (ids - allowed)
                if denied:
                    gate = m.Filter(must_not=[m.HasIdCondition(has_id=list(denied))])
            else:
                gate = m.Filter(must=[m.HasIdCondition(has_id=list(allowed))])
            points = self.db.query_points(layer, query=vector, query_filter=gate, limit=limit,
                                          with_payload=False).points
            candidates.extend((r.score, r.id) for r in points if r.id in allowed)
        candidates.sort(key=lambda pair: (-pair[0], pair[1]))
        return candidates[:limit]

    def rescore(self, query, order, top_k, model):
        candidates = order[:max(15, top_k)]
        values = model.predict([(query, self.docs[pid]) for pid in candidates])
        scores = dict(zip(candidates, map(float, values), strict=True))
        if not all(math.isfinite(value) for value in scores.values()):
            raise ValueError("Reranker returned a non-finite score")
        return sorted(candidates, key=lambda pid: -scores[pid]), scores

    def retrieve(self, query, filters, top_k, strategy="hybrid", model=None, cross_encoder=None,
                 trace=None, policy=None):
        if trace:
            eligible = set()
            for pid, product in self.products.items():
                reason = first_failure(product, filters)
                if reason is None:
                    eligible.add(pid)
                else:
                    trace.reject(reason, product)
        else:
            eligible = self.all_ids
            residual = dict(filters)
            for field in ("brand", "category"):
                value = residual.pop(field, None)
                if value:
                    group = self.facets.get((field, value.casefold()), set())
                    if len(group) != len(self.all_ids):
                        eligible = group if eligible is self.all_ids else eligible & group
            if residual:
                eligible = {pid for pid in eligible if first_failure(self.products[pid], residual) is None}
        if trace:
            trace.eligible = len(eligible)
            trace.mark("Filtering")
        if not eligible:
            return []
        limit = min(len(eligible), max(40, top_k * 2))
        keyword = self.lexical.ranked_scores(query, eligible, limit) if strategy != "dense" else {}
        lexical = list(keyword)
        if trace:
            trace.mark("BM25")
            trace.record("keyword", lexical, keyword, self.products)
        dense = []
        if strategy != "keyword":
            try:
                vector = (model or encoder()).encode([query], show_progress_bar=False)[0].tolist()
                if trace:
                    trace.mark("Embedding")
                candidates = self.neighbors(vector, eligible, limit)
            except Exception as exc:
                raise DenseUnavailable("Vector retrieval failed") from exc
            dense = [pid for _, pid in candidates[:limit]]
            if trace:
                trace.mark("Vector search")
                trace.record("dense", dense, {pid: score for score, pid in candidates[:limit]}, self.products)
        order, scores = fuse(lexical, dense)
        if trace:
            trace.mark("Fusion")
            trace.record("hybrid", order, scores, self.products)
        if policy is not None:
            order = self.entities.collapse(order)
            order, scores = policy.apply(query, order, scores, self, top_k)
        elif cross_encoder is not None and order:
            order, scores = self.rescore(query, order, top_k, cross_encoder)
            if trace:
                trace.mark("Reranking")
                trace.record("reranked", order, scores, self.products)
        return [dict(self.products[pid], score=round(scores[pid], 6),
                     offer_basis=self.entities.evidence.get(pid),
                     offers=self.entities.offers(pid, self.products, eligible) if policy else [],
                     sources=[key for key, ids in (("keyword", lexical), ("semantic", dense)) if pid in ids])
                for pid in order[:top_k]]


@lru_cache(maxsize=2)
def snapshot(name):
    return Snapshot(database(), name)


def active_snapshot():
    name = current(database())
    if not name:
        raise LookupError("Index the catalog with /embed before searching")
    return snapshot(name)


def search_products(query, filters=None, top_k=5):
    plan = interpret(query, filters)
    return active_snapshot().retrieve(plan["retrieval_query"], plan["filters"], top_k)
