"""Publish immutable Qdrant layers: full snapshots or small deltas with tombstones."""
import logging
import uuid
from collections import defaultdict

from qdrant_client import models as m

import config
from services.catalog import qdrant_store as store
from services.search.ranking import digest, document, normalize

BATCH = 50
INDEX_FORMAT = 2
MAX_LAYERS = 5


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
            for record in store.records(db, name):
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

    old = store.current(db)
    version = digest([INDEX_FORMAT, config.EMBEDDING_MODEL_NAME, rows])
    prefix = config.COLLECTION_NAME + "_v_" + version[:20] + "_"
    if old and old.startswith(prefix):
        return {"indexed": len(rows), "embedded": 0, "reused": len(rows), "collection": old,
                "previous": old, "written": 0, "removed": 0, "mode": "unchanged"}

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
        if store.current(db) != old:
            raise RuntimeError("The active catalog changed during indexing")
    except Exception:
        db.delete_collection(name)
        raise
    # A network timeout while switching could mean the alias already moved.
    # Never delete the target after attempting publication.
    ops = [m.DeleteAliasOperation(delete_alias=m.DeleteAlias(alias_name=store.ALIAS))] if old else []
    ops.append(m.CreateAliasOperation(create_alias=m.CreateAlias(collection_name=name, alias_name=store.ALIAS)))
    db.update_collection_aliases(change_aliases_operations=ops)
    return {"indexed": len(rows), "embedded": embedded, "reused": len(rows)-embedded, "collection": name,
            "previous": old, "written": written, "removed": len(removed), "mode": "delta" if delta else "full"}


def lineage(db, name):
    """The collection and the parents it builds on, read from one point per layer."""
    chain = []
    while name and name not in chain and len(chain) <= MAX_LAYERS:
        chain.append(name)
        points, _ = db.scroll(name, limit=1, with_payload=["_parent"])
        name = points[0].payload.get("_parent") if points else None
    return chain


def collect_garbage(db, keep):
    """Delete version collections that no kept version builds on.

    Call while holding the publisher lock, so no other publication has a half-built collection.
    The previous version stays, so a reader that pinned it a moment ago can finish.
    """
    live = {layer for name in keep if name for layer in lineage(db, name)}
    prefix = config.COLLECTION_NAME + "_v_"
    stale = [c.name for c in db.get_collections().collections if c.name.startswith(prefix) and c.name not in live]
    for name in stale:
        db.delete_collection(name)
    return stale


def publish_products(products):
    db = store.database()
    report = publish(db, products, store.encoder())
    try:
        report["collected"] = len(collect_garbage(db, [report["collection"], report["previous"]]))
    except Exception:  # Cleanup is housekeeping. It must never fail a publication that already succeeded.
        logging.exception("Could not remove retired collections")
    return report
