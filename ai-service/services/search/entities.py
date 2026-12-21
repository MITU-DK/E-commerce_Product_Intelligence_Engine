"""Conservative offer grouping. Never merge on fuzzy title similarity alone."""
from collections import defaultdict
import re

from rapidfuzz.fuzz import token_sort_ratio

from services.search.query_plan import capacity


def clean(value):
    return " ".join(str(value or "").casefold().split())


def identifier(product):
    specs = product.get("specs") or {}
    gtin = re.sub(r"[ -]", "", str(specs.get("gtin") or specs.get("ean") or specs.get("upc") or ""))
    if len(gtin) in (8, 12, 13, 14) and gtin.isascii() and gtin.isdigit() and int(gtin):
        total = sum(int(n) * (3 if i % 2 else 1) for i, n in enumerate(reversed(gtin)))
        if total % 10 == 0:
            return "gtin", gtin.zfill(14)
    brand = clean(product.get("brand"))
    mpn = clean(specs.get("mpn") or specs.get("manufacturer part number"))
    if brand not in ("", "generic", "unknown") and mpn not in ("", "na", "n/a", "none", "unknown", "-"):
        return "mpn", brand, mpn


def variant(product):
    specs = product["specs"]
    return (clean(product.get("category")), clean(product.get("brand")),
            clean(specs.get("color") or specs.get("colour")),
            *(capacity(specs.get(k)) or clean(specs.get(k)) for k in ("ram", "storage")),
            *(clean(specs.get(k)) for k in ("size", "condition", "processor", "model")))


def fuzzy_block(product):
    specs = product["specs"]
    if not clean(specs.get("seller")) or clean(product.get("brand")) in ("", "generic", "unknown"):
        return None
    # A malformed barcode or an unsupported identifier must not silently become a fuzzy match.
    if any(specs.get(key) for key in ("gtin", "ean", "upc", "mpn", "manufacturer part number")):
        return None
    tokens = re.findall(r"[a-z0-9]+", clean(product["name"]))
    model = clean(specs.get("model"))
    codes = tuple(sorted(t for t in tokens if len(t) >= 5 and re.search("[a-z]", t)
                         and re.search("[0-9]", t) and not re.fullmatch(r"\d+(?:gb|tb|mah|hz)", t)))
    if not codes and (len(model) < 4 or not re.search("[0-9]", model)):
        return None
    qualifiers = {"pro", "max", "plus", "ultra", "lite", "mini", "refurbished", "renewed",
                  "used", "black", "silver", "blue", "red", "white", "gold", "green", "pink"}
    return (variant(product), codes, tuple(sorted(t for t in tokens if any(c.isdigit() for c in t))),
            tuple(sorted(qualifiers.intersection(tokens))))


def fuzzy_groups(ids, products):
    # Complete-link comparisons prevent chains of marginal matches. Skip overly broad blocks.
    if len(ids) > 64:
        return
    clusters = []
    for pid in sorted(ids):
        row = products[pid]
        for group in clusters:
            if all(clean(row["specs"]["seller"]) != clean(products[other]["specs"]["seller"])
                   and token_sort_ratio(clean(row["name"]), clean(products[other]["name"])) >= 92
                   for other in group):
                group.append(pid)
                break
        else:
            clusters.append([pid])
    yield from clusters


class Entities:
    def __init__(self, products):
        grouped, blocks = defaultdict(list), defaultdict(list)
        for pid, product in products.items():
            key = identifier(product)
            if key:
                grouped[key, variant(product)].append(pid)
            elif block := fuzzy_block(product):
                blocks[block].append(pid)
        self.siblings = {}
        self.evidence = {}

        def register(group, evidence):
            if len(group) > 1:
                members = tuple(sorted(group, key=lambda pid: (products[pid]["price"], pid)))
                for pid in members:
                    self.siblings[pid] = members
                    self.evidence[pid] = evidence

        for (key, _), group in grouped.items():
            register(group, key[0])
        for ids in blocks.values():
            for group in fuzzy_groups(ids, products):
                register(group, "similar_title_and_model")

    def collapse(self, order):
        seen = set()
        result = []
        for pid in order:
            group = self.siblings.get(pid)
            if group:
                if group[0] in seen:
                    continue
                seen.add(group[0])
            result.append(pid)
        return result

    def offers(self, pid, products, eligible):
        rows = []
        for member in self.siblings.get(pid, ()):
            if member in eligible:
                p = products[member]
                rows.append({"id": member, "price": p["price"],
                             "seller": str(p["specs"].get("seller") or p.get("id") or member)})
        return rows if len(rows) > 1 else []
