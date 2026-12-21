"""Content-based alternatives pinned to the same search snapshot."""

def prefer(products, ids, seed, scores, preference):
    """Personal preferences break close similarity ties after all hard constraints."""
    def adjusted(pid):
        row = products[pid]
        if preference == "price":
            boost = max(0, 1 - row["price"] / max(seed["price"], 1))
        elif preference == "rating":
            boost = max(0, (row.get("rating") or 0) - 3) / 2
        elif preference == "brand":
            boost = row["brand"].casefold() == seed["brand"].casefold()
        else:
            boost = 0
        return scores[pid] + .08 * boost
    return sorted(ids, key=adjusted, reverse=True)


def recommend(index, seed_id, filters, cheaper, limit, preference="similarity"):
    seed = index.products[seed_id]
    excluded = set(index.entities.siblings.get(seed_id, (seed_id,)))
    category = seed.get("category", "").casefold()
    if category in ("", "uncategorized", "unknown"):
        return []
    columns = index.columns
    mask = columns.mask(filters) & columns.equals("category", category)
    if cheaper:
        mask &= columns.numbers["price"] < seed["price"]
    eligible = columns.ids_where(mask) - excluded
    if not eligible:
        return []
    layer = next(name for name, ids in index.layers.items() if seed_id in ids)
    source = index.db.retrieve(layer, ids=[seed_id], with_vectors=True, with_payload=False)
    if not source or source[0].vector is None:
        raise LookupError("Seed vector unavailable")
    candidates = index.neighbors(source[0].vector, eligible, min(40, len(eligible)))
    scores = {pid: score for score, pid in candidates}
    unique = index.entities.collapse([pid for _, pid in candidates])
    unique = prefer(index.products, unique, seed, scores, preference)
    return [dict(index.products[pid], similarity=round(scores[pid], 5),
                 saving=round(seed["price"] - index.products[pid]["price"], 2)) for pid in unique[:limit]]
