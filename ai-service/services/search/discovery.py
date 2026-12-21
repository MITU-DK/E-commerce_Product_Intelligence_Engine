"""Catalog-aware completions and structured refinements."""

from bisect import bisect_left
from collections import defaultdict
import re

import numpy as np
from pydantic import BaseModel, Field
from rapidfuzz import process
from rapidfuzz.distance import OSA

from services.search.query_plan import bound
from services.search.ranking import TOKEN


class Selection(BaseModel):
    brand: str | None = Field(None, max_length=100)
    category: str | None = Field(None, max_length=100)
    ram: str | None = Field(None, pattern=r"^\d+(?:\.\d+)?GB$", max_length=20)
    storage: str | None = Field(None, pattern=r"^\d+(?:\.\d+)?GB$", max_length=20)
    min_rating: float | None = Field(None, ge=0, le=5)
    max_price: float | None = Field(None, ge=0, le=10**15)


class Suggestions:
    """Completions from a word index, so a keystroke reads a few posting lists instead of every title.

    Titles starting with the typed text come first. Then titles containing the most typed words, where the
    last word may be unfinished and a word the catalog lacks may be misspelled. Shorter titles win ties.
    """

    LIMIT = 6

    def __init__(self, products):
        spellings = {}
        for product in products.values():
            for text in (product["name"], product.get("brand"), product.get("category")):
                if text:
                    text = text.strip()[:120]
                    key = text.lower()
                    # One spelling per completion, whichever the catalog order.
                    spellings[key] = min(text, spellings.get(key, text))
        self.keys = sorted(spellings)
        self.terms = [spellings[key] for key in self.keys]
        self.sizes = np.array([len(key) for key in self.keys], dtype=np.int32)
        postings = defaultdict(list)
        for i, key in enumerate(self.keys):
            for word in set(TOKEN.findall(key)):
                postings[word].append(i)
        self.words = sorted(postings)
        self.postings = [np.array(postings[word], dtype=np.int32) for word in self.words]
        self.shapes = defaultdict(list)
        for i, word in enumerate(self.words):
            self.shapes[word[0], len(word)].append(i)

    def complete(self, text):
        text = text.strip().lower()
        if not text:
            return []
        start = bisect_left(self.keys, text)
        hits = [i for i in range(start, min(start + self.LIMIT, len(self.keys))) if self.keys[i].startswith(text)]
        if len(hits) < self.LIMIT and len(text) >= 2:
            hits += [i for i in self.containing(TOKEN.findall(text)) if i not in hits]
        return [self.terms[i] for i in hits[: self.LIMIT]]

    def containing(self, typed):
        """Titles holding the most typed words, shortest first."""
        matched = np.zeros(len(self.keys), dtype=np.int32)
        for position, word in enumerate(typed):
            choices = self.spelled(word) if position < len(typed) - 1 else []
            choices = choices or self.starting(word) or self.similar(word)
            if choices:
                found = np.zeros(len(self.keys), dtype=bool)
                found[np.concatenate([self.postings[i] for i in choices])] = True
                matched += found
        most = matched.max(initial=0)
        if not most:
            return []
        rows = np.flatnonzero(matched == most)
        # Prefix hits may repeat here, so keep enough rows to replace them.
        keep = 2 * self.LIMIT
        return rows[np.argsort(self.sizes[rows], kind="stable")[:keep]].tolist()

    def spelled(self, word):
        i = bisect_left(self.words, word)
        return [i] if i < len(self.words) and self.words[i] == word else []

    def starting(self, prefix):
        first = bisect_left(self.words, prefix)
        return range(first, bisect_left(self.words, prefix + "\U0010ffff", first))

    def similar(self, word):
        """The closest catalog words sharing the first letter, within one typo or two for long words."""
        if len(word) < 4:
            return []
        typos = 1 if len(word) < 8 else 2
        near = [i for size in range(len(word) - typos, len(word) + typos + 1)
                for i in self.shapes.get((word[0], size), ())]
        found = process.extract(word, [self.words[i] for i in near], scorer=OSA.distance,
                                score_cutoff=typos, limit=None)
        closest = min((distance for _, distance, _ in found), default=0)
        return [near[position] for _, distance, position in found if distance == closest]


def refine(index, filters, selected):
    # Counts exclude a facet's own selection, so changing the brand stays possible.
    columns = index.columns
    keep = columns.mask(filters)
    if selected.max_price is not None:
        keep &= ~(columns.numbers["price"] > selected.max_price)
    if selected.min_rating is not None:
        keep &= columns.numbers["rating"] >= selected.min_rating
    facets, mismatch = {}, {}
    for key in ("brand", "category", "ram", "storage"):
        codes, labels = columns.facet(key)
        facets[key] = (codes, labels)
        wanted = getattr(selected, key)
        # A selection naming a label nobody has mismatches every product.
        mismatch[key] = (codes != labels.index(wanted)) if wanted in labels else np.full(len(codes), bool(wanted))
    total = int((keep & ~np.logical_or.reduce(list(mismatch.values()))).sum())
    counts = {}
    for key, (codes, labels) in facets.items():
        others = np.logical_or.reduce([m for k, m in mismatch.items() if k != key])
        rows = keep & ~others & (codes >= 0)
        found, first, number = np.unique(codes[rows], return_index=True, return_counts=True)
        # Counter.most_common keeps first-seen order among ties.
        order = sorted(range(len(found)), key=lambda i: (-number[i], first[i]))[:50]
        counts[key] = {labels[found[i]]: int(number[i]) for i in order}
    out = dict(filters)
    for key in facets:
        if value := getattr(selected, key):
            out[key] = value
    if selected.max_price is not None:
        bound(out, "price", "at most", selected.max_price)
    if selected.min_rating is not None:
        bound(out, "rating", "at least", selected.min_rating)
    return out, counts, total


def translate(text):
    text = text.casefold().translate(str.maketrans("०१२३४५६७८९", "0123456789"))
    for pattern, replacement in [
        ("लैपटॉप|लैपटाप", "laptop"),
        ("मोबाइल|फोन|फ़ोन", "phone"),
        ("हेडफोन|हेडफ़ोन", "headphones"),
        ("हज़ार|हजार|hazaar|hazar", "k"),
        ("रुपये|रुपए|rupees|rs", " "),
        ("जीबी", "GB"),
        ("रैम", "ram"),
        ("सस्ता|सस्ते|sasta|saste", "cheap"),
        ("हल्का|हल्के|halka", "lightweight"),
        ("बैटरी", "battery"),
        ("दिखाओ|dikhao|chahiye|चाहिए|मुझे|mujhe", " "),
        ("कम से कम|kam se kam", "at least"),
        ("सैमसंग", "samsung"),
        ("डेल", "dell"),
    ]:
        text = re.sub(r"(?<!\w)(?:" + pattern + r")(?!\w)", replacement, text)
    text = re.sub(r"(\d[\d,]*\s*k?)\s*(?:से कम|के नीचे|se kam|ke neeche|ke niche)", r"under \1 ", text)
    text = re.sub(r"(\d[\d,]*\s*k?)\s*(?:तक|tak|के अंदर|ke andar)", r"up to \1 ", text)
    return " ".join(text.split())
