"""Read one pinned catalog version: filters, lexical and dense retrieval, fusion and reranking."""
import logging
import math
from collections import OrderedDict, defaultdict
from threading import Lock, Thread
from time import monotonic

from qdrant_client import models as m

from services.catalog import qdrant_store as store
from services.catalog.catalog_index import Catalog
from services.search.decisions import DecisionColumns, values
from services.search.discovery import Suggestions
from services.search.eligibility import Columns
from services.search.entities import Entities
from services.search.ranking import BM25, document, first_failure, fuse

PREFIX_CAP = 2000
JUDGE_BATCH = 10  # Small batches of similar length waste less time on padding.


class DenseUnavailable(RuntimeError):
    pass


class Snapshot:
    def __init__(self, db, name):
        self.db, self.name = db, name
        catalog = Catalog(db, name)
        self.products, self.layers = catalog.products, catalog.layers
        self.hidden = dict(catalog.hidden)
        self.all_ids = set(self.products)
        self.categories = defaultdict(list)
        self.browse = list(self.products.values())
        self.demo = all(str(row.get("id", "")).startswith("demo-") for row in self.browse)
        if self.demo:
            self.browse.sort(key=lambda row: row["id"])
        for row in self.browse:
            self.categories[row["category"]].append(row)
        self.docs = {pid: document(row) for pid, row in self.products.items()}
        self.lexical = BM25(self.docs)
        self.columns = Columns(self.lexical.ids, self.products)
        self.entities = Entities(self.products)
        self.suggestions = Suggestions(self.products)
        self.decision_values = {pid: values(row) for pid, row in self.products.items()}
        self.decision_columns = DecisionColumns(self.columns.ids, self.decision_values)

    def neighbors(self, vector, eligible, limit):
        candidates = []
        for layer, ids in self.layers.items():
            allowed = ids if eligible is self.all_ids else eligible & ids
            if not allowed:
                continue
            hidden = self.hidden.get(layer, set())
            points = self.prefix(layer, vector, allowed, limit, len(ids) + len(hidden))
            if points is None:
                points = self.gated(layer, vector, ids, allowed, hidden, limit)
            candidates.extend((r.score, r.id) for r in points if r.id in allowed)
        candidates.sort(key=lambda pair: (-pair[0], pair[1]))
        return candidates[:limit]

    def prefix(self, layer, vector, allowed, limit, total):
        """Read the unfiltered nearest neighbours and keep the allowed ones.

        Once the prefix holds `limit` allowed points they are the nearest allowed points, so no ID list
        has to cross the network. Returns None when the filter is too selective for this to pay off.
        """
        fetch = min(total, max(2 * limit, math.ceil(2 * limit * total / len(allowed))))
        while fetch <= PREFIX_CAP:
            points = self.db.query_points(layer, query=vector, limit=fetch, with_payload=False).points
            hits = [r for r in points if r.id in allowed]
            if len(hits) >= limit or len(points) < fetch:
                return hits[:limit]
            if fetch >= total:
                return hits
            fetch = min(total, fetch * 4)
        return None

    def gated(self, layer, vector, ids, allowed, hidden, limit):
        gate = None
        # A small delta shadows only a few points in its parent. Send the smaller side.
        if len(ids) - len(allowed) + len(hidden) < len(allowed):
            denied = hidden if allowed is ids else hidden | (ids - allowed)
            if denied:
                gate = m.Filter(must_not=[m.HasIdCondition(has_id=list(denied))])
        else:
            gate = m.Filter(must=[m.HasIdCondition(has_id=list(allowed))])
        return self.db.query_points(layer, query=vector, query_filter=gate, limit=limit,
                                    with_payload=False).points

    def signals(self, query, vector, order, known):
        """BM25 score and cosine similarity of every candidate, including those only one retriever returned."""
        lexical = self.lexical.scores(query)
        cosine = dict(known)
        for layer, ids in self.layers.items():
            missing = [pid for pid in order if pid in ids and pid not in cosine]
            if missing:
                gate = m.Filter(must=[m.HasIdCondition(has_id=missing)])
                cosine.update((r.id, r.score) for r in self.db.query_points(
                    layer, query=vector, query_filter=gate, limit=len(missing), with_payload=False).points)
        return {pid: (float(lexical[self.lexical.index[pid]]), cosine[pid]) for pid in order}

    def judge(self, query, candidates, model):
        values = [float(value) for value in model.predict(
            [(query, self.docs[pid]) for pid in candidates], batch_size=JUDGE_BATCH, show_progress_bar=False)]
        if len(values) != len(candidates) or not all(map(math.isfinite, values)):
            raise ValueError("Reranker returned unusable scores")
        return values

    def rescore(self, query, order, top_k, model):
        candidates = order[:max(15, top_k)]
        scores = dict(zip(candidates, self.judge(query, candidates, model), strict=True))
        return sorted(candidates, key=lambda pid: -scores[pid]), scores

    def retrieve(self, query, filters, top_k, strategy="hybrid", model=None, cross_encoder=None,
                 trace=None, policy=None, learned=None):
        mask = None
        if trace:
            eligible = set()
            for pid, product in self.products.items():
                reason = first_failure(product, filters)
                if reason is None:
                    eligible.add(pid)
                else:
                    trace.reject(reason, product)
        else:
            mask = self.columns.mask(filters)
            eligible = self.all_ids if mask.all() else self.columns.ids_where(mask)
        if trace:
            trace.eligible = len(eligible)
            trace.mark("Filtering")
        if not eligible:
            return []
        limit = min(len(eligible), max(40, top_k * 2))
        keyword = self.lexical.ranked_scores(query, eligible, limit, mask) if strategy != "dense" else {}
        lexical = list(keyword)
        if trace:
            trace.mark("BM25")
            trace.record("keyword", lexical, keyword, self.products)
        dense, signals = [], None
        if strategy != "keyword":
            try:
                vector = (model or store.encoder()).encode([query], show_progress_bar=False)[0].tolist()
                if trace:
                    trace.mark("Embedding")
                candidates = self.neighbors(vector, eligible, limit)
            except Exception as exc:
                raise DenseUnavailable("Vector retrieval failed") from exc
            dense = [pid for _, pid in candidates[:limit]]

            def signals(order):
                return self.signals(query, vector, order, {pid: score for score, pid in candidates})
            if trace:
                trace.mark("Vector search")
                trace.record("dense", dense, {pid: score for score, pid in candidates[:limit]}, self.products)
        order, scores = fuse(lexical, dense)
        if trace:
            trace.mark("Fusion")
            trace.record("hybrid", order, scores, self.products)
        if policy is not None:
            order = self.entities.collapse(order)
            order, scores = policy.apply(query, order, scores, self, top_k, signals)
        elif learned is not None and order and signals:
            order, scores = learned.rank(query, order, self.products, signals(order))
            if trace:
                trace.mark("LambdaMART")
                trace.record("reranked", order, scores, self.products)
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


_snapshots = OrderedDict()
_snapshot_lock = Lock()
_loading = {}
_refreshing = {}
KEPT_SNAPSHOTS = 2
GRACE_SECONDS = 1


def snapshot(name):
    """Build each snapshot once. Concurrent first requests wait for one load instead of starting many."""
    with _snapshot_lock:
        if name in _snapshots:
            _snapshots.move_to_end(name)
            return _snapshots[name]
        gate = _loading.setdefault(name, Lock())
    with gate:
        with _snapshot_lock:
            if name in _snapshots:
                return _snapshots[name]
        built = Snapshot(store.database(), name)  # A failed load leaves the gate for the next attempt.
        with _snapshot_lock:
            _snapshots[name] = built
            _loading.pop(name, None)
            while len(_snapshots) > KEPT_SNAPSHOTS:
                _snapshots.popitem(last=False)
        return built


def clear_snapshots():
    with _snapshot_lock:
        _snapshots.clear()


def _refresh(name):
    try:
        snapshot(name)
    except Exception:
        logging.exception("Could not load catalog version %s; still serving the previous one", name)
    finally:
        with _snapshot_lock:
            _refreshing.pop(name, None)


def active_snapshot():
    """The active version, or the previous one while a new version is still loading.

    Loading a large catalog takes many seconds. Searches wait at most GRACE_SECONDS for it, counted from the
    start of the load, so small catalogs appear at once and large ones never stall traffic.
    """
    name = store.current(store.database())
    if not name:
        raise LookupError("Publish a catalog before searching")
    with _snapshot_lock:
        previous = next(reversed(_snapshots.values()), None)
        if previous is not None and name not in _snapshots:
            if name not in _refreshing:
                _refreshing[name] = Thread(target=_refresh, args=(name,), daemon=True), monotonic() + GRACE_SECONDS
                _refreshing[name][0].start()
            loader, deadline = _refreshing[name]
        else:
            loader = None
    if loader is None:
        return snapshot(name)
    loader.join(max(0, deadline - monotonic()))
    with _snapshot_lock:
        return _snapshots.get(name, previous)
