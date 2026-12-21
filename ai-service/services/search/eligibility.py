"""Vectorized hard-filter evaluation for one pinned snapshot.

`first_failure` in ranking.py stays the reference definition (it also explains rejections for traces).
This module answers the same question for every product at once by parsing each specification a single
time when the snapshot loads. Filters it cannot express as a column comparison go through
`first_failure`, but only for products that already passed the vectorized checks.
"""
import math

import numpy as np

from services.search.query_units import capacity, measurement
from services.search.ranking import first_failure

BOUNDS = ("price", "rating", "ram", "storage", "weight", "battery")
CAPACITY_FIELDS = ("ram", "storage")


class Columns:
    def __init__(self, ids, products):
        self.ids = ids
        self.position = {pid: i for i, pid in enumerate(ids)}
        self.size = len(ids)
        self.id_array = np.array(ids, dtype=object)
        # Position of each ID in sorted order, to break ties the way `sorted(ids)` would.
        self.rank = np.empty(self.size, dtype=np.int64)
        self.rank[sorted(range(self.size), key=ids.__getitem__)] = np.arange(self.size)
        rows = [products[pid] for pid in ids]
        self.rows = rows
        self._facets = {}
        self.numbers = {
            "price": self._numbers(lambda p: p.get("price"), rows),
            "rating": self._numbers(lambda p: p.get("rating"), rows),
            "ram": self._numbers(lambda p: capacity(p["specs"].get("ram")), rows),
            "storage": self._numbers(lambda p: capacity(p["specs"].get("storage")), rows),
            "weight": self._numbers(lambda p: measurement(p["specs"].get("weight"), "weight"), rows),
            "battery": self._numbers(lambda p: measurement(p["specs"].get("battery"), "battery"), rows),
        }
        self.text = {
            "brand": self._codes(str(p.get("brand", "")).casefold() for p in rows),
            "category": self._codes(str(p.get("category", "")).casefold() for p in rows),
            "display": self._codes(str(p["specs"].get("display", "")).upper() for p in rows),
        }

    def facet(self, key):
        """Exact (not case-folded) labels for facet counting: codes per product (-1 = none) and the labels."""
        if key not in self._facets:
            def label(row):
                if key in CAPACITY_FIELDS:
                    gb = capacity(row["specs"].get(key))
                    return f"{gb:g}GB" if gb else None
                return row.get(key) if key == "brand" else row[key]
            labels, codes = [], {}
            out = np.empty(self.size, dtype=np.int32)
            for i, row in enumerate(self.rows):
                value = label(row)
                out[i] = -1 if not value else codes.setdefault(value, len(codes))
            labels = list(codes)
            self._facets[key] = (out, labels)
        return self._facets[key]

    @staticmethod
    def _numbers(read, rows):
        column = np.full(len(rows), np.nan)
        for i, row in enumerate(rows):
            try:
                value = read(row)
            except (TypeError, ValueError):
                continue  # An unreadable value never satisfies a bound.
            if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                column[i] = value
        return column

    @staticmethod
    def _codes(values):
        vocabulary = {}
        codes = np.fromiter((vocabulary.setdefault(v, len(vocabulary)) for v in values), dtype=np.int32)
        return vocabulary, codes

    def equals(self, field, value):
        vocabulary, codes = self.text[field]
        return codes == vocabulary[value] if value in vocabulary else np.zeros(self.size, dtype=bool)

    def _among(self, field, values):
        vocabulary, codes = self.text[field]
        wanted = [vocabulary[v] for v in values if v in vocabulary]
        return np.isin(codes, wanted) if wanted else np.zeros(self.size, dtype=bool)

    def mask(self, filters):
        """Boolean array equal to `first_failure(product, filters) is None` for every product."""
        ok = np.ones(self.size, dtype=bool)
        if filters.get("display"):
            ok &= self.equals("display", filters["display"])
        for key in ("brand", "category"):
            if filters.get(key):
                ok &= self.equals(key, filters[key].casefold())
        if filters.get("brands"):
            ok &= self._among("brand", {b.casefold() for b in filters["brands"]})
        if filters.get("excluded_brands"):
            ok &= ~self._among("brand", {b.casefold() for b in filters["excluded_brands"]})
        for key in ("min_" + f for f in BOUNDS):
            self._bound(ok, key, filters, np.greater, np.greater_equal)
        for key in ("max_" + f for f in BOUNDS):
            self._bound(ok, key, filters, np.less, np.less_equal)
        remainder = {}
        for key in ("ram", "storage", "weight", "battery"):
            if key not in filters:
                continue
            expected = capacity(filters[key]) if key in CAPACITY_FIELDS else None
            if expected:
                ok &= self.numbers[key] == expected
            else:
                remainder[key] = filters[key]
        if remainder:
            for i in np.flatnonzero(ok):
                if first_failure(self.rows[i], remainder):
                    ok[i] = False
        return ok

    def _bound(self, ok, key, filters, strict, loose):
        if key not in filters:
            return
        compare = strict if filters.get(key + "_exclusive") else loose
        ok &= compare(self.numbers[key.split("_", 1)[1]], filters[key])

    def ids_where(self, mask):
        return set(self.id_array[mask].tolist())
