"""Local shopping query interpretation, independent of retrieval and model loading."""
import re
from decimal import Decimal

from rapidfuzz.distance import DamerauLevenshtein
from services.search.query_units import MEMORY, MEASURE, capacity, amount_in_base_units

CATEGORIES = {
    "laptop": r"laptops?|notebooks?|chromebooks?|macbooks?|thinkpad|ideapad|vivobook",
    "phone": r"phones?|smartphones?|iphones?|mobiles?",
    "headphone": r"headphones?|earbuds?|headsets?|earphones?",
}
BRANDS = "HP Dell Lenovo Asus Acer Apple Samsung OnePlus Xiaomi Redmi Motorola MSI Infinix Realme Vivo Oppo".split()


def category(text):
    return next((k for k, pattern in CATEGORIES.items() if re.search(rf"\b(?:{pattern})\b", text, re.I)), None)


FIXES = {
    "laptpo": "laptop", "lapotp": "laptop", "laptob": "laptop", "labtop": "laptop",
    "lenvo": "lenovo", "samsng": "samsung", "headphons": "headphones",
    "gigabytes": "gb", "gigabyte": "gb", "terabytes": "tb", "terabyte": "tb",
    "kilograms": "kg", "kilogram": "kg", "grams": "g", "gram": "g", "pounds": "lb",
    "megabytes": "mb", "megabyte": "mb", "gigs": "gb", "thousand": "k", "kilos": "kg",
    "lacs": "lakh", "lac": "lakh", "upto": "up to",
}
VOCABULARY = {b.lower() for b in BRANDS if len(b) >= 5} | set(
    "laptop laptops notebook notebooks chromebook chromebooks smartphone smartphones phone phones "
    "headphone headphones earbuds headset earphones storage memory battery gaming lightweight "
    "wireless bluetooth budget portable keyboard display rating speakers".split()
)


def normalize_text(query, frequency=None):
    """Fix spelling. `frequency` counts catalog products per word, so real catalog words are left alone."""
    corrections = {}

    def established(term, word):
        # Rare misspellings also occur in titles. A real word is not a hundred times rarer than its neighbor.
        return frequency is not None and frequency(term) * 100 >= max(1, frequency(word))

    def replace(match):
        term = match[0]
        if term in FIXES:
            corrected = FIXES[term]
        elif 5 <= len(term) <= 14 and term not in VOCABULARY:
            candidates = [word for word in VOCABULARY if word[0] == term[0]
                          and DamerauLevenshtein.distance(term, word, score_cutoff=1) == 1]
            corrected = candidates[0] if len(candidates) == 1 and not established(term, candidates[0]) else term
        else:
            corrected = term
        if corrected != term:
            corrections[term] = corrected
        return corrected

    normalized = re.sub(r"\b[a-z]+\b", replace, query.casefold())
    normalized = re.sub(r"(?<=\d),(?=\d)", "", normalized)
    return normalized, corrections


BRAND = r"\b(?:" + "|".join(b.lower() for b in BRANDS) + r")\b"
NEGATIVE = re.compile(r"\b(?:not|except|without|excluding|avoid|no)\s+(" + BRAND +
                      r"(?:\s*(?:,|or|and)\s*" + BRAND + r")*)")
PREFER = re.compile(r"\b(?:prefer(?:ably|red)?|ideally|if possible)\s+(.+?)(?=[,;]|\b(?:but|must|under|below|between|excluding|except)\b|$)")
NUMBER = r"(?:₹|inr|rs\.?)?\s*(\d+(?:\.\d+)?)\s*(k|lakhs?)?\b(?!\.\d)"
INTERVAL = re.compile(r"\b(?:between\s+|from\s+)?" + NUMBER + r"\s*(?:to|[-–]|and)\s*" + NUMBER)
OP = r"cheaper than|no more than|no less than|less than|more than|under|below|up to|at most|max(?:imum)?|above|over|at least|min(?:imum)?"
COMPARISON = re.compile(r"\b(" + OP + r")\s*" + NUMBER)
UPPER = {"cheaper than", "under", "below", "less than", "up to", "at most", "max", "maximum", "no more than"}
STRICT = {"cheaper than", "under", "below", "less than", "above", "over", "more than"}
STARS = r"(?:stars?|rating|rated)\b"


# Something sold for a device. "iphone case" asks for a case, so the device must not become a filter.
ACCESSORY = re.compile(
    r"\b(?:cases?|covers?|chargers?|cables?|cords?|adapters?|stands?|bags?|backpacks?|sleeves?|mounts?|holders?"
    r"|protectors?|docks?|stickers?|skins?|straps?|bands?|pencils?|stylus|hubs?|(?:sd|memory) cards?"
    r"|(?:external|portable|flash|usb|thumb) (?:hard )?drives?|external (?:hdd|ssd)|replacement|parts)\b")
EXTRAS = re.compile(r"\b(?:with|without|including|includes|plus)\b.*")
HORSEPOWER = re.compile(r"(?<![\d.])\d{1,3}(?:\.\d+)?\s*-?\s*hp\b")


def is_accessory(text):
    """Whether the query names an accessory. What a product comes with does not count."""
    return bool(ACCESSORY.search(EXTRAS.sub(" ", text)))


def amount(n, unit):
    value = Decimal(n) * (1000 if unit == "k" else 100000 if unit else 1)
    if value > 10**15:
        raise ValueError("Price exceeds supported range")
    return float(value)


def bound(filters, field, op, value):
    if field == "rating" and not 0 <= value <= 5:
        raise ValueError("Ratings must be between 0 and 5")
    upper = op in UPPER
    key = ("max_" if upper else "min_") + field
    old = filters.get(key)
    if old is None or (value < old if upper else value > old):
        filters[key] = value
        filters.pop(key + "_exclusive", None)
    if value == filters[key] and op in STRICT:
        filters[key + "_exclusive"] = True


CAPACITY_RANGE = re.compile(
    r"\b(?:between\s+|from\s+)?(\d+(?:\.\d+)?)\s*([mgt]i?b)?\s*"
    r"(and|to|[-–])\s*(\d+(?:\.\d+)?)\s*([mgt]i?b)\b(?:\s+(ram|memory|ssd|storage|hdd|emmc)\b)?"
)


def parse_numbers(q, filters, specs=True):
    """Read limits into `filters`. `specs` is off for accessories, whose device specs are not their own."""
    if not specs:
        q = MEASURE.sub(" ", MEMORY.sub(" ", q))

    def capacity_interval(m):
        left, first_unit, separator, right, second_unit, label = m.groups()
        if separator == "and" and not m[0].startswith("between"):
            return m[0]
        lo = capacity(left + (first_unit or second_unit))
        hi = capacity(right + second_unit)
        storage = label in ("ssd", "storage", "hdd", "emmc") or (not label and hi >= 128)
        field = "storage" if storage else "ram"
        bound(filters, field, "at least", lo)
        bound(filters, field, "up to", hi)
        return " "

    q = CAPACITY_RANGE.sub(capacity_interval, q)
    for m in INTERVAL.finditer(q):
        lo, left, hi, right = m.groups()
        if "and" in m[0] and not m[0].startswith("between"):
            continue
        if re.match(r"\s*(?:[mgt]i?b|kg|g|lbs?|mah|ah|hours?|hrs?|stars?|rating)\b", q[m.end():]):
            continue
        if not (left or right or "₹" in m[0] or m[0].startswith(("between", "from")) or
                (min(float(lo), float(hi)) >= 1000 and "and" not in m[0])):
            continue
        bound(filters, "price", "at least", amount(lo, left or (right if float(lo) < 1000 else None)))
        bound(filters, "price", "up to", amount(hi, right))
    for m in COMPARISON.finditer(q):
        op, n, unit = m.groups()
        suffix = q[m.end():].strip()
        if op in ("max", "min") and not unit and float(n) < 1000 and not re.search(r"₹|inr|rs", m[0]) \
                and not re.match(STARS, suffix) and not re.search(r"\b(?:price|budget|cost|rating|rated)\s*$", q[:m.start()]):
            continue  # "Air Max 90" is a model name.
        if re.match(STARS, suffix) or re.search(r"\b(?:rating|rated)\s*$", q[:m.start()]):
            bound(filters, "rating", op, float(n))
        elif not re.match(r"(?:[mgt]i?b|kg|g|lbs?|mah|ah|hours?|hrs?|inches|hz|mp|w|mm|g)\b", suffix):
            bound(filters, "price", op, amount(n, unit))
    for m in re.finditer(r"\b(\d+(?:\.\d+)?)\s*\+?\s*" + STARS, q):
        if not re.search(r"\b(?:" + OP + r")\s*$", q[:m.start()]):
            bound(filters, "rating", "at least", float(m[1]))
    for m in MEASURE.finditer(q):
        if re.fullmatch(r"[2-6]g", m[0]) and not re.search(r"\b(?:weight|weighs|under|below|over)\s*$", q[:m.start()]):
            # 5G usually denotes cellular connectivity. Spaced "5 g" remains a mass.
            continue
        field = "battery" if m[2] in ("mah", "ah") else "weight"
        prefix = re.search(r"\b(" + OP + r")\s*$", q[:m.start()])
        if not prefix and "category" not in filters and not re.search(r"\b(?:battery|weight|weighs)\b", q):
            continue  # "20 lb aquarium sand" states a pack size, not a limit.
        op = prefix[1] if prefix else ("at least" if field == "battery" else "at most")
        bound(filters, field, op, amount_in_base_units(m))
    for m in MEMORY.finditer(q):
        tail = q[m.end():].lstrip()
        capacity_gb = capacity(m[0])
        storage = re.match(r"storage|ssd|hdd|emmc", tail) or (
            capacity_gb >= 128 and not re.match(r"ram|memory", tail))
        field = "storage" if storage else "ram"
        prefix = re.search(r"\b(" + OP + r")\s*$", q[:m.start()])
        if prefix or tail.startswith("+"):
            bound(filters, field, prefix[1] if prefix else "at least", capacity_gb)
        else:
            value = m[1] + m[2].upper()
            if field in filters and capacity(filters[field]) != capacity_gb:
                raise ValueError(f"Specify one {field} capacity or a minimum.")
            filters[field] = value
    for field in ("price", "rating", "ram", "storage", "battery", "weight"):
        lo, hi = filters.get("min_" + field, 0), filters.get("max_" + field, float("inf"))
        left, right = (filters.get(side + field + "_exclusive") for side in ("min_", "max_"))
        value = capacity(filters.get(field))
        if (lo > hi or (lo == hi and (left or right)) or
                (value is not None and (value < lo or value > hi or (left and value == lo) or (right and value == hi)))):
            raise ValueError(f"Conflicting {field} limits. Check the range.")


def interpret(query, hints=None, frequency=None):
    normalized, corrections = normalize_text(query, frequency)
    if re.search(r"\b(?:laptop|phone|headphone)s?\s+(?:or|and)\s+(?:laptop|phone|headphone)s?\b", normalized):
        raise ValueError("Choose one product category per search.")
    if re.search(r"\b\d+\s*(?:gb|tb)?\s+or\s+\d+\s*(?:gb|tb)\b", normalized):
        raise ValueError("Choose one capacity, or specify a minimum such as at least 8GB.")
    excluded = {b for m in NEGATIVE.finditer(normalized) for b in re.findall(BRAND, m[1])}
    retrieval = " ".join(NEGATIVE.sub(" ", normalized).split()).strip(",; ")
    retrieval = re.sub(r"\s+([,;])", r"\1", retrieval)
    preferences = [m[1].strip() for m in PREFER.finditer(retrieval)]
    hard = PREFER.sub(" ", retrieval)
    filters = {}
    accessory = is_accessory(hard)
    detected = category(hard)
    if not accessory:
        if panel := re.search(r"\b(oled|amoled|ips|lcd)\b", hard):
            filters["display"] = panel[1].upper()
        if detected:
            filters["category"] = detected
    # Horsepower is not Hewlett-Packard, unless the query is about a computer.
    named = hard if detected else HORSEPOWER.sub(" ", hard)
    brands = [b for b in BRANDS if re.search(rf"\b{b.lower()}\b", named)]
    if excluded.intersection(b.lower() for b in brands):
        raise ValueError("A brand cannot be both required and excluded.")
    if excluded:
        filters["excluded_brands"] = [b for b in BRANDS if b.lower() in excluded]
    if brands and not accessory:
        filters["brand" if len(brands) == 1 else "brands"] = brands[0] if len(brands) == 1 else brands
    parse_numbers(hard, filters, specs=not accessory)
    # Only accept model hints with literal evidence in the mandatory clause.
    if isinstance(hints, dict) and not accessory:
        for key in ("category", "brand", "weight", "battery"):
            val = hints.get(key)
            if not isinstance(val, str) or not val.strip() or val.lower() in ("any", "none", "null"):
                continue
            if key == "brand" and ("brands" in filters or excluded):
                continue
            if key in ("battery", "weight") and (not re.search(r"\d", val) or "min_"+key in filters or "max_"+key in filters):
                continue
            if re.search(r"(?<!\w)" + re.escape(val.strip().lower()) + r"(?!\w)", hard):
                filters.setdefault(key, val.strip())
    return {"filters": filters, "corrections": corrections, "retrieval_query": retrieval or "products", "preferences": preferences}


def constraints(query, hints=None):
    return interpret(query, hints)["filters"]
