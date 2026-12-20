"""Catalog-aware completions and structured refinements."""

from bisect import bisect_left
from collections import Counter
from functools import cached_property
import re

from pydantic import BaseModel, Field
from rapidfuzz import process, fuzz

from services.query_plan import bound
from services.query_units import capacity
from services.ranking import first_failure


class Selection(BaseModel):
    brand: str | None = Field(None, max_length=100)
    category: str | None = Field(None, max_length=100)
    ram: str | None = Field(None, pattern=r"^\d+(?:\.\d+)?GB$", max_length=20)
    storage: str | None = Field(None, pattern=r"^\d+(?:\.\d+)?GB$", max_length=20)
    min_rating: float | None = Field(None, ge=0, le=5)
    max_price: float | None = Field(None, ge=0, le=10**15)


class Suggestions:
    def __init__(self, products):
        self.products = products

    @cached_property
    def terms(self):
        return sorted(
            {
                name.strip()[:120]
                for p in self.products.values()
                for name in (p["name"], p.get("brand"), p.get("category"))
                if name
            },
            key=lambda s: (s.lower(), s),
        )

    @cached_property
    def keys(self):
        return [x.lower() for x in self.terms]

    def complete(self, text):
        text = text.strip().lower()
        if not text:
            return []
        start = bisect_left(self.keys, text)
        hits = [i for i in range(start, min(start + 6, len(self.keys))) if self.keys[i].startswith(text)]
        if len(hits) < 6 and len(text) >= 2:
            hits += [
                i
                for _, _, i in process.extract(
                    text, self.keys, scorer=fuzz.WRatio, score_cutoff=70, limit=6
                )
                if i not in hits
            ]
        return [self.terms[i] for i in hits[:6]]


def refine(index, filters, selected):
    # Counts exclude a facet's own selection, so changing the brand stays possible.
    facets = {k: Counter() for k in ("brand", "category", "ram", "storage")}
    total = 0
    for p in index.products.values():
        if first_failure(p, filters):
            continue
        gb = capacity(p["specs"].get("ram"))
        storage = capacity(p["specs"].get("storage"))
        values = dict(
            brand=p.get("brand"),
            category=p["category"],
            storage=f"{storage:g}GB" if storage else None,
            ram=f"{gb:g}GB" if gb else None,
        )
        if selected.max_price is not None and p["price"] > selected.max_price:
            continue
        if selected.min_rating is not None and (
            p.get("rating") is None or p["rating"] < selected.min_rating
        ):
            continue
        mismatch = {k for k, v in values.items() if getattr(selected, k) and getattr(selected, k) != v}
        total += not mismatch
        for key, value in values.items():
            if value and (not mismatch or mismatch == {key}):
                facets[key][value] += 1
    out = dict(filters)
    for key in facets:
        if value := getattr(selected, key):
            out[key] = value
    if selected.max_price is not None:
        bound(out, "price", "at most", selected.max_price)
    if selected.min_rating is not None:
        bound(out, "rating", "at least", selected.min_rating)
    return out, {k: dict(v.most_common(50)) for k, v in facets.items()}, total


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
