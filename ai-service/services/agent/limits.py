"""The limits a shopper actually stated, read by the local parser. The model may add filters, never drop these."""
from services.search.discovery import translate
from services.search.query_plan import interpret

SPECS = ("ram", "storage", "weight", "battery", "display")
FIELDS = ("price", "rating", "ram", "storage", "weight", "battery")


def merge(older, newer):
    """A later statement wins. Exclusions add up unless the shopper asks for that brand again."""
    merged = dict(older)
    if newer.get("category") and newer["category"] != older.get("category"):
        for key in list(merged):
            if key.removeprefix("min_").removeprefix("max_").removesuffix("_exclusive") in SPECS:
                del merged[key]
    for field in FIELDS:
        keys = [key for key in newer if key in (field, "min_" + field, "max_" + field)]
        for key in keys:
            merged.pop(key + "_exclusive", None)
            if key == field:
                merged.pop("min_" + field, None)
                merged.pop("max_" + field, None)
            else:
                merged.pop(field, None)
                opposite = ("max_" if key.startswith("min_") else "min_") + field
                if opposite in merged and (merged[opposite] - newer[key]) * (1 if opposite[1] == "a" else -1) < 0:
                    del merged[opposite]
                    merged.pop(opposite + "_exclusive", None)
    if "brand" in newer or "brands" in newer:
        merged.pop("brand", None)
        merged.pop("brands", None)
    wanted = {brand.casefold() for brand in [newer.get("brand"), *newer.get("brands", [])] if brand}
    excluded = [b for b in older.get("excluded_brands", []) if b.casefold() not in wanted]
    excluded += [b for b in newer.get("excluded_brands", []) if b not in excluded]
    merged.update(newer)
    merged.pop("excluded_brands", None)
    if excluded:
        merged["excluded_brands"] = excluded
        gone = {b.casefold() for b in excluded}
        if str(merged.get("brand", "")).casefold() in gone:
            del merged["brand"]
    return merged


def enforce(chosen, limits):
    """The filters to search with: what the model chose, made at least as strict as what the shopper said.

    Numbers and exclusions cannot be loosened. A brand the parser saw is only a default, because
    "my friend says skip Dell" mentions a brand without asking for it.
    """
    result = {key: value for key, value in limits.items() if key not in ("brand", "brands")}
    for key, value in chosen.items():
        if key.startswith("max_"):
            tighter = key not in result or value < result[key]
        elif key.startswith("min_"):
            exact = key.removeprefix("min_")
            tighter = exact not in result and (key not in result or value > result[key])
        else:
            tighter = key != "excluded_brands"
        if tighter:
            result[key] = value
            result.pop(key + "_exclusive", None)
    excluded = list(limits.get("excluded_brands", []))
    excluded += [b for b in chosen.get("excluded_brands", []) if b.casefold() not in {e.casefold() for e in excluded}]
    gone = {brand.casefold() for brand in excluded}
    if excluded:
        result["excluded_brands"] = excluded
    if "brand" not in result and "brands" not in result:
        result.update({key: limits[key] for key in ("brand", "brands") if key in limits})
    if str(result.get("brand", "")).casefold() in gone:
        del result["brand"]
    if "brands" in result:
        result["brands"] = [b for b in result["brands"] if b.casefold() not in gone]
        if not result["brands"]:
            del result["brands"]
    return result


def stated(messages, frequency=None):
    limits = {}
    for text in messages:
        try:
            limits = merge(limits, interpret(translate(text), None, frequency)["filters"])
        except ValueError:
            continue  # A message with contradictory numbers states no usable limit.
    return limits
