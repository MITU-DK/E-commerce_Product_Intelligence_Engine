"""Exact feasibility, Pareto screening and actionable threshold changes on a single snapshot."""

import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, model_validator

from services.query_units import capacity, measurement

FIELDS = ("price", "ram", "storage", "weight", "display", "rating", "battery", "performance", "runtime")
PANELS = ("OLED", "IPS", "AMOLED", "LCD", "TN", "VA")


class Goal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    op: Literal["min", "max", "lt", "gt", "eq"]
    target: float | str
    locked: bool = False
    priority: int = Field(ge=1, le=10, default=5)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str = Field(min_length=1, max_length=100)
    goals: dict[str, Goal] = Field(min_length=1, max_length=len(FIELDS))
    fixed: dict = Field(default_factory=dict, max_length=32)
    version: str | None = Field(default=None, max_length=240)
    selected: str | None = Field(default=None, max_length=80)

    @model_validator(mode="after")
    def validate_fields(self):
        for k, g in self.goals.items():
            if k not in FIELDS:
                raise ValueError("Unsupported decision field")
            if k == "display":
                if g.op != "eq" or g.target not in PANELS:
                    raise ValueError("Select a supported panel")
            elif not isinstance(g.target, float) or not 0 <= g.target <= dict(
                rating=5, performance=100
            ).get(k, 1e9):
                raise ValueError("Invalid numeric threshold")
        for key, value in self.fixed.items():
            if key in ("brand", "ram", "storage", "battery", "weight", "display"):
                if isinstance(value, str) and len(value) <= 100:
                    continue
            if (
                key in ("brands", "excluded_brands")
                and isinstance(value, list)
                and len(value) <= 50
                and all(isinstance(v, str) for v in value)
            ):
                continue
            if key.removesuffix("_exclusive") in {
                prefix + k
                for k in FIELDS
                if k not in ("display", "performance", "runtime")
                for prefix in ("min_", "max_")
            }:
                if key.endswith("_exclusive"):
                    if type(value) is bool:
                        continue
                    raise ValueError("Expected boolean flag")
                if type(value) in (int, float) and 0 <= value <= 1e12:
                    continue
            raise ValueError("Invalid fixed constraint")
        return self


def from_filters(filters):
    """Map recognized search constraints to locked controls. Preserve secondary bounds."""
    remaining = dict(filters)
    category = remaining.pop("category", None)
    if not category:
        return None
    goals = {}
    for key in FIELDS:
        if key in remaining and key in ("display", "ram", "storage"):
            value = remaining[key] if key == "display" else capacity(remaining[key])
            if value is not None:
                remaining.pop(key)
                goals[key] = Goal(op="eq", target=value, locked=True)
                continue
        for side in ("max", "min"):
            name = side + "_" + key
            if name in remaining:
                op = (
                    ("lt" if side == "max" else "gt")
                    if remaining.pop(name + "_exclusive", False)
                    else side
                )
                goals[key] = Goal(op=op, target=remaining.pop(name), locked=True)
                break
    return dict(category=category, goals=goals, fixed=remaining) if goals else None


def values(p):
    s = p["specs"]
    duration = re.fullmatch(
        r"([0-9]{1,4}(?:[.][0-9]+)?)\s*(?:h|hrs?|hours?)", str(s.get("battery", "")).strip(), re.I
    )
    try:
        score = float(s.get("spec_score", ""))
    except (TypeError, ValueError):
        score = None
    return dict(
        runtime=float(duration[1]) if duration else None,
        price=p["price"],
        rating=p.get("rating"),
        ram=capacity(s.get("ram")),
        storage=capacity(s.get("storage")),
        weight=measurement(s.get("weight"), "weight"),
        battery=measurement(s.get("battery"), "battery"),
        performance=score if score is not None and 0 <= score <= 100 else None,
        display=s.get("display") if s.get("display") in PANELS else None,
    )


def passes(g, v):
    if v is None:
        return False
    if g.op == "eq":
        return v == g.target
    if g.op == "min":
        return v >= g.target
    if g.op == "max":
        return v <= g.target
    if g.op == "lt":
        return v < g.target
    return v > g.target


def objective(key, g, v):
    # All objectives are minimized. An exact capacity is a distance, not "more is better".
    if key == "display":
        return int(v != g.target)
    if g.op == "eq":
        return abs(v - g.target)
    return v if g.op in ("max", "lt") else -v


def gap(key, g, v):
    if passes(g, v):
        return 0.0
    if key == "display":
        return 1.0
    return max(1e-9, abs(v - g.target) / max(g.target, 1))


@dataclass
class Option:
    pid: str
    vals: dict
    losses: dict
    vector: tuple
    penalty: float

    @property
    def order(self):
        return self.penalty, len(self.losses), self.vector, self.pid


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


def changes(row, goals):
    adjusted = dict(goals)
    edits = {}
    for k in row.losses:
        old = goals[k]
        if k == "display":
            del adjusted[k]
            edits[k] = None
        else:
            op = {"lt": "max", "gt": "min"}.get(old.op, old.op)
            adjusted[k] = old.model_copy(update={"target": row.vals[k], "op": op})
            edits[k] = adjusted[k]
    return adjusted, edits


def priority_switch(row, frontier, goals):
    """Smallest integer change to one priority making this candidate win against every rival."""
    moves = sorted(
        (abs(new - g.priority), k, new - g.priority)
        for k, g in goals.items()
        if not g.locked
        for new in range(1, 11)
        if new != g.priority
    )
    for _, key, delta in moves:

        def rank(other):
            return (
                sum(
                    cost * (goals[k].priority + (delta if k == key else 0))
                    for k, cost in other.losses.items()
                ),
                *other.order[1:],
            )

        target = rank(row)
        if not any(rank(r) < target for r in frontier):
            return {"key": key, "priority": goals[key].priority + delta}
    return None


class DecisionColumns:
    """Per-snapshot arrays of the values `values()` derives, so a decision never loops over products."""

    def __init__(self, ids, decision_values):
        self.numbers = {
            k: np.array([np.nan if (v := decision_values[pid][k]) is None else v for pid in ids], dtype=float)
            for k in FIELDS if k != "display"
        }
        self.panel = np.array([PANELS.index(p) if (p := decision_values[pid]["display"]) else -1 for pid in ids])


def _passes(cols, key, goal, rows):
    """Boolean array equal to `passes(goal, value)` for each selected row. Missing values never pass."""
    if key == "display":
        return cols.panel[rows] == PANELS.index(goal.target)
    value, target = cols.numbers[key][rows], goal.target
    return {"eq": value == target, "min": value >= target, "max": value <= target,
            "lt": value < target, "gt": value > target}[goal.op]


def _gap(cols, key, goal, rows, failed):
    if key == "display":
        return np.where(failed, 1.0, 0.0)
    value = cols.numbers[key][rows]
    with np.errstate(invalid="ignore"):
        loss = np.maximum(1e-9, np.abs(value - goal.target) / max(goal.target, 1))
    return np.where(failed, loss, 0.0)


def _objective(cols, key, goal, rows):
    if key == "display":
        return (cols.panel[rows] != PANELS.index(goal.target)).astype(float)
    value = cols.numbers[key][rows]
    if goal.op == "eq":
        return np.abs(value - goal.target)
    return value if goal.op in ("max", "lt") else -value


def _frontier_mask(vectors):
    """Rows whose vector no other vector dominates. Equal vectors do not dominate each other."""
    unique, inverse = np.unique(vectors, axis=0, return_inverse=True)
    inverse = inverse.reshape(-1)
    alive = np.ones(len(unique), dtype=bool)
    kept = np.zeros(len(unique), dtype=bool)
    while alive.any():
        first = int(np.argmax(alive))  # Lexicographic order: nothing later can dominate it.
        kept[first] = True
        dominated = (unique >= unique[first]).all(axis=1) & (unique != unique[first]).any(axis=1)
        alive &= ~dominated
        alive[first] = False
    return kept[inverse]


def _option(pid, v, goals):
    failures = {k for k, g in goals.items() if not passes(g, v[k])}
    losses = {k: gap(k, g, v[k]) for k, g in goals.items() if k in failures}
    vector = (v["price"],) + tuple(objective(k, goals[k], v[k]) for k in FIELDS if k in goals)
    penalty = sum(cost * goals[k].priority for k, cost in losses.items())
    return Option(pid, v, losses, vector, penalty)


def _screen(index, scenario):
    """Count blockers over the scoped offers and find the eligible rows, with array operations."""
    goals, columns, cols = scenario.goals, index.columns, index.decision_columns
    scope = columns.mask(scenario.fixed) & columns.equals("category", scenario.category.casefold())
    rows = np.flatnonzero(scope)
    failed = {k: ~_passes(cols, k, g, rows) for k, g in goals.items()}
    missing = {k: (cols.panel[rows] < 0) if k == "display" else np.isnan(cols.numbers[k][rows]) for k in goals}
    blocked = Counter({k: int(f.sum()) for k, f in failed.items() if f.any()})
    unknown = Counter({k: int(m.sum()) for k, m in missing.items() if m.any()})
    skip = np.zeros(len(rows), dtype=bool)
    for k, g in goals.items():
        skip |= failed[k] if g.locked else (missing[k] if k != "display" else False)
    return rows, failed, blocked, unknown, ~skip


def decide(index, scenario):
    goals = scenario.goals
    cols = index.decision_columns
    scoped_rows, failed, blocked, unknown, keep = _screen(index, scenario)
    rows = scoped_rows[keep]
    fails = {k: f[keep] for k, f in failed.items()}
    count = np.zeros(len(rows), dtype=int)
    penalty = np.zeros(len(rows))
    signature = np.zeros(len(rows), dtype=np.int64)
    for bit, (k, g) in enumerate(goals.items()):
        count += fails[k]
        penalty += _gap(cols, k, g, rows, fails[k]) * g.priority
        signature |= fails[k].astype(np.int64) << bit
    exact = int((count == 0).sum())
    vectors = np.column_stack([cols.numbers["price"][rows]]
                              + [_objective(cols, k, g, rows) for k, g in sorted(goals.items(), key=lambda kg: FIELDS.index(kg[0]))])
    pids = index.columns.id_array[rows]
    rank = index.columns.rank[rows]
    frontier_rows = np.flatnonzero(_frontier_mask(vectors)) if len(rows) else rows
    frontier = sorted((_option(pids[i], index.decision_values[pids[i]], goals) for i in frontier_rows),
                      key=lambda r: r.order)
    scoped = scoped_rows
    answer = dict(
        version=index.name,
        scoped=len(scoped),
        exact=exact,
        feasible=len(rows),
        blocked=blocked,
        unknown=unknown,
        frontierSize=len(frontier),
        options=[],
        points=[],
        relaxations=[],
    )
    if not frontier:
        return answer
    # One representative per distinct set of misses, in the order the full sort would visit them.
    order = np.lexsort((rank, *vectors.T[::-1], penalty, count))
    _, first = np.unique(signature[order], return_index=True)
    representatives = [order[i] for i in sorted(first) if count[order[i]]]
    offered = set()
    for i in representatives:
        row = _option(pids[i], index.decision_values[pids[i]], goals)
        signature_key = tuple(row.losses)
        if not signature_key or signature_key in offered:
            continue
        adjusted, edits = changes(row, goals)
        if not adjusted:
            adjusted["price"] = Goal(op="min", target=0)
            edits["price"] = adjusted["price"]
        offered.add(signature_key)
        matches = int(np.logical_and.reduce(
            [_passes(cols, k, g, scoped_rows) for k, g in adjusted.items()] or [np.ones(len(scoped_rows), bool)]
        ).sum())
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
