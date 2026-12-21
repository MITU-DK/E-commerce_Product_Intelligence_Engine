"""The per-product decision implementation that the vectorized `decide` replaced. Kept as a test oracle."""
from collections import Counter

from services.search.ranking import first_failure
from services.search.decisions import FIELDS, Goal, Option, changes, gap, objective, passes, priority_switch


def dominates(a, b):
    return a != b and all(x <= y for x, y in zip(a, b, strict=True))


def skyline(options):
    # Lexicographic order guarantees no later vector dominates an earlier one.
    kept = []
    vectors = []
    for row in sorted(options, key=lambda r: r.vector):
        if not any(dominates(v, row.vector) for v in vectors):
            kept.append(row)
            if not vectors or row.vector != vectors[-1]:
                vectors.append(row.vector)
    return sorted(kept, key=lambda r: r.order)


def decide_reference(index, scenario):
    goals = scenario.goals
    scoped = []
    eligible = []
    blocked = Counter()
    unknown = Counter()
    exact = 0
    for category, rows in index.categories.items():
        if category.casefold() != scenario.category.casefold():
            continue
        for p in rows:
            if first_failure(p, scenario.fixed):
                continue
            pid = p["product_id"]
            v = index.decision_values[pid]
            scoped.append(v)
            failures = {k for k, g in goals.items() if not passes(g, v[k])}
            missing = {k for k in failures if v[k] is None}
            blocked.update(failures)
            unknown.update(missing)
            if any(goals[k].locked for k in failures) or missing - {"display"}:
                continue
            losses = {k: gap(k, g, v[k]) for k, g in goals.items() if k in failures}
            exact += not losses
            vector = (v["price"],) + tuple(objective(k, goals[k], v[k]) for k in FIELDS if k in goals)
            penalty = sum(cost * goals[k].priority for k, cost in losses.items())
            eligible.append(Option(pid, v, losses, vector, penalty))
    frontier = skyline(eligible)
    answer = dict(
        version=index.name,
        scoped=len(scoped),
        exact=exact,
        feasible=len(eligible),
        blocked=blocked,
        unknown=unknown,
        frontierSize=len(frontier),
        options=[],
        points=[],
        relaxations=[],
    )
    if not frontier:
        return answer
    # Preserve distinct minimal edits even when a single highly rated model dominates the shortlist.
    offered = set()
    for row in sorted(eligible, key=lambda r: (len(r.losses), r.order)):
        signature = tuple(row.losses)
        if not signature or signature in offered:
            continue
        adjusted, edits = changes(row, goals)
        if not adjusted:
            adjusted["price"] = Goal(op="min", target=0)
            edits["price"] = adjusted["price"]
        offered.add(signature)
        matches = sum(all(passes(g, v[k]) for k, g in adjusted.items()) for v in scoped)
        if exact and matches <= exact:
            continue
        answer["relaxations"].append(
            dict(edits=edits, matches=matches, example=index.products[row.pid]["name"])
        )
        if len(answer["relaxations"]) >= 8:
            break
    selected = next((r for r in frontier if r.pid == scenario.selected), None)
    visible = frontier[:6]
    if selected and selected not in visible:
        visible = visible[:5] + [selected]
    for row in visible:
        p = index.products[row.pid]
        _, edits = changes(row, goals)
        answer["options"].append(
            dict(
                id=row.pid,
                name=p["name"],
                brand=p["brand"],
                values=row.vals,
                penalty=round(row.penalty, 6),
                edits=edits,
                priceDelta=row.vals["price"] - frontier[0].vals["price"],
                switch=None if row is frontier[0] else priority_switch(row, frontier, goals),
                product=p,
            )
        )
    answer["points"] = [
        dict(id=r.pid, name=index.products[r.pid]["name"], values=r.vals) for r in frontier
    ]
    return answer
