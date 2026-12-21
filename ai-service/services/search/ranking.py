"""Deterministic catalog normalization, query constraints and rank fusion."""
import hashlib
import json
import math
import re
import uuid
import numpy as np
from collections import Counter, defaultdict

from services.search.query_units import measurement
from services.search.query_plan import BRANDS, CATEGORIES, capacity, category

TOKEN = re.compile(r"[^\W_]+")

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def identity(product):
    # Explicit supplier IDs survive price changes. Identical ID-less rows coalesce.
    for source in (product, product.get("specs", {})):
        for field in ("id", "product_id", "sku"):
            key = source.get(field)
            if key is not None and str(key).strip():
                return str(key).strip()
    return "content:" + digest(product)


def point_id(product):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "catalog:" + identity(product)))


def words(text):
    return TOKEN.findall(re.sub(r"(\d)\s+(gb|tb)\b", r"\1\2", text.casefold()))


def catalog_metadata(name, brand="", label=""):
    """Use explicit catalog labels first, then infer from whole words in titles."""
    if not brand or brand.casefold() == "generic":
        parts = name.split(maxsplit=1)
        first = parts[0] if parts else "Generic"
        brand = next((b for b in BRANDS if b.casefold() == first.casefold()), first)
    if label.casefold() in ("", "unknown", "uncategorized"):
        label = category(name)
        if not label:
            for kind, pattern in (("laptop", "inspiron|pavilion|zenbook"),
                                  ("headphone", "airpods|buds"),
                                  ("phone", "galaxy|pixel|oneplus")):
                if re.search(rf"\b(?:{pattern})\b", name, re.I):
                    label = kind
                    break
    else:
        label = next((kind for kind, pattern in CATEGORIES.items()
                      if re.fullmatch(pattern, label, re.I)), label)
    return brand, label or "Uncategorized"


def normalize(row):
    p = dict(row, product_id=point_id(row), specs=dict(row.get("specs") or {}))
    specs = p["specs"]
    features = str(specs.get("key features", ""))
    if str(p.get("category", "")).lower() in ("", "uncategorized", "unknown"):
        inferred = category(p["name"])
        if not inferred and re.search(r"windows (?:10|11)|chrome os|laptop", features + p["name"], re.I):
            inferred = "laptop"
        p["category"] = inferred or "Uncategorized"
    for field, pattern in (("ram", r"(\d+\s*GB)\s*(?:LP)?DDR\d*\w*\s*RAM|(\d+\s*GB)\s*RAM"),
                           ("storage", r"(\d+\s*[GT]B)\s*(?:SSD|HDD|EMMC|storage)")):
        match = re.search(pattern, features + " " + p["name"], re.I)
        if match and not specs.get(field):
            specs[field] = next(v for v in match.groups() if v)
    panel = str(specs.get("display", ""))+" "+name_for_panel(p)
    if match := re.search(r"\b(OLED|AMOLED|IPS|LCD|TN|VA)\b", panel, re.I):
        specs['display'] = match[1].upper()
    return p


def name_for_panel(p):
    return " ".join([p['name'],str(p.get('description') or ''),str(p['specs'].get('key features',''))])


def document(p):
    fields = [p["name"], p.get("brand"), p.get("category"), p.get("description")]
    for k, v in sorted(p["specs"].items()):
        if k.casefold() not in {"id", "timestamp", "product_id", "sku", "reviews", "seller"} and not re.search(r"https?://|www\.", str(v)):
            fields.append(f"{k} {v}")
    return " ".join(str(x) for x in fields if x)


def first_failure(p, filters):
    if filters.get("display") and str(p["specs"].get("display","")).upper()!=filters["display"]:
        return "display"
    for key in ("brand", "category"):
        if filters.get(key) and str(p.get(key, "")).casefold() != filters[key].casefold():
            return key
    if filters.get("brands") and p.get("brand", "").casefold() not in {b.casefold() for b in filters["brands"]}:
        return "brands"
    if filters.get("excluded_brands") and p.get("brand", "").casefold() in {
        b.casefold() for b in filters["excluded_brands"]
    }:
        return "excluded_brands"
    for key in ("min_price", "max_price", "min_rating", "max_rating",
                "min_ram", "max_ram", "min_storage", "max_storage",
                "min_weight", "max_weight", "min_battery", "max_battery"):
        if key not in filters:
            continue
        field = key.split("_")[1]
        if field in ("weight", "battery"):
            val = measurement(p["specs"].get(field), field)
        elif field in ("ram", "storage"):
            val = capacity(p["specs"].get(field))
        else:
            val = p.get(field)
        bound = filters[key]
        if val is None or not math.isfinite(val) or (val > bound if key.startswith("max") else val < bound):
            return key
        if val == bound and filters.get(key + "_exclusive"):
            return key
    for key in ("ram", "storage", "weight", "battery"):
        if key not in filters:
            continue
        got = str(p["specs"].get(key, ""))
        expected = filters[key]
        if key in ("ram", "storage") and capacity(expected):
            if capacity(got) != capacity(expected):
                return key
        elif not got or words(got) != words(expected):
            return key
    return None


def matches(p, filters):
    return first_failure(p, filters) is None


class BM25:
    """Snapshot-pinned BM25. Postings are NumPy arrays so a query is a few vectorized adds."""

    def __init__(self, documents):
        self.ids = list(documents)
        self.index = {pid: i for i, pid in enumerate(self.ids)}
        self.size = len(self.ids)
        # Tie-break rank: position of each ID in sorted order, so ties resolve like sorted(pid).
        self.tiebreak = np.empty(self.size, dtype=np.int64)
        self.tiebreak[sorted(range(self.size), key=self.ids.__getitem__)] = np.arange(self.size)
        counts = defaultdict(list)
        lengths = np.zeros(self.size)
        for i, pid in enumerate(self.ids):
            tokens = words(documents[pid])
            lengths[i] = len(tokens)
            for token, count in Counter(tokens).items():
                counts[token].append((i, count))
        self.average = float(lengths.sum()) / max(1, self.size) or 1
        # Term contributions are constant for every request pinned to this snapshot.
        self.postings = {}
        for token, posting in counts.items():
            docs = np.fromiter((i for i, _ in posting), dtype=np.int64, count=len(posting))
            freq = np.fromiter((f for _, f in posting), dtype=np.float64, count=len(posting))
            idf = math.log(1 + (self.size - len(posting) + .5) / (len(posting) + .5))
            self.postings[token] = (docs, idf * freq * 2.2 / (freq + 1.2 * (.25 + .75 * lengths[docs] / self.average)))

    def set_weight(self, token, weight):
        """Give every document containing `token` one fixed contribution."""
        if token in self.postings:
            docs, _ = self.postings[token]
            self.postings[token] = (docs, np.full(len(docs), float(weight)))

    def frequency(self, token):
        """How many documents contain the word."""
        return len(self.postings[token][0]) if token in self.postings else 0

    def mask(self, eligible):
        mask = np.zeros(self.size, dtype=bool)
        mask[[self.index[pid] for pid in eligible if pid in self.index]] = True
        return mask

    def rank(self, query, eligible, limit):
        return list(self.ranked_scores(query, eligible, limit))

    def scores(self, query):
        """The score of every document, in `ids` order."""
        scores = np.zeros(self.size)
        for token in sorted(set(words(query))):
            posting = self.postings.get(token)
            if posting is not None:
                scores[posting[0]] += posting[1]
        return scores

    def ranked_scores(self, query, eligible, limit, mask=None):
        if mask is None:
            mask = self.mask(eligible)
        scores = self.scores(query)
        found = np.flatnonzero((scores > 0) & mask)
        if limit <= 0 or not len(found):
            return {}
        if len(found) > limit:
            values = scores[found]
            cutoff = np.partition(values, len(values) - limit)[len(values) - limit]
            found = found[values >= cutoff]
        top = found[np.lexsort((self.tiebreak[found], -scores[found]))][:limit]
        return {self.ids[i]: float(scores[i]) for i in top}


def fuse(*rankings, k=60):
    scores = Counter()
    for ranking in rankings:
        for position, pid in enumerate(ranking, 1):
            scores[pid] += 1 / (k + position)
    return sorted(scores, key=lambda pid: (-scores[pid], pid)), scores
