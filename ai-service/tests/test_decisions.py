from types import SimpleNamespace
import random
import pytest
from pydantic import ValidationError

from services.search.eligibility import Columns
from services.search.decisions import DecisionColumns, Goal, Scenario, decide, from_filters, values
from services.search.query_plan import interpret
from services.search.ranking import normalize


def catalog(*rows):
    products = {}
    for i, (price, ram, weight, panel) in enumerate(rows):
        row = normalize(
            dict(
                id=str(i),
                name=f"Device {i}",
                price=price,
                brand="Brand",
                category="Laptop",
                specs=dict(ram=f"{ram}GB", weight=weight, display=panel),
            )
        )
        products[row["product_id"]] = row
    decision_values = {k: values(v) for k, v in products.items()}
    return SimpleNamespace(
        name="v1",
        products=products,
        columns=Columns(list(products), products),
        categories={"Laptop": list(products.values())},
        decision_values=decision_values,
        decision_columns=DecisionColumns(list(products), decision_values),
    )


def test_filters_and_units():
    filters = interpret("laptop under 50000 weighing less than 1.3kg with OLED and 16GB RAM")["filters"]
    s = Scenario(**from_filters(filters))
    assert (s.goals["price"].target, s.goals["weight"].target) == (50000, 1300)
    assert all(g.locked for g in s.goals.values())
    index = catalog(
        (49000, 16, "1.3kg", "OLED"), (49999, 16, "1299g", "OLED"), (50000, 16, "1kg", "OLED")
    )
    result = decide(index, s)
    assert result["exact"] == result["feasible"] == 1
    assert result["relaxations"] == []
    assert result["options"][0]["values"]["price"] == 49999


def test_multiple_edits_replay_and_unknowns():
    index = catalog((100, 8, "1kg", "OLED"), (100, 16, None, "OLED"), (100, 16, "2kg", ""))
    s = Scenario(
        category="laptop",
        goals=dict(
            price=Goal(op="lt", target=100),
            ram=Goal(op="min", target=16, locked=True),
            weight=Goal(op="max", target=1500),
            display=Goal(op="eq", target="OLED"),
        ),
    )
    result = decide(index, s)
    assert result["unknown"] == dict(display=1, weight=1)
    assert result["feasible"] == 1
    (move,) = result["relaxations"]
    assert set(move["edits"]) == {"price", "weight", "display"}
    s.goals = {k: v for k, v in (s.goals | move["edits"]).items() if v}
    assert decide(index, s)["exact"] == move["matches"] == 1
    s.fixed = {"brand": "Another"}
    assert not decide(index, s)["options"]


def test_priority_reversal():
    index = catalog((110, 16, "1kg", "OLED"), (100, 16, "1100g", "OLED"))
    s = Scenario(
        category="laptop",
        goals=dict(
            price=Goal(op="max", target=100, priority=3), weight=Goal(op="max", target=1000, priority=5)
        ),
    )
    top, other = decide(index, s)["options"]
    assert top["values"]["price"] == 110 and other["priceDelta"] == -10
    move = other["switch"]
    s.goals[move["key"]].priority = move["priority"]
    assert decide(index, s)["options"][0]["id"] == other["id"]


def test_skyline_matches_pairwise_oracle_including_ties():
    rng = random.Random(12)
    for _ in range(20):
        index = catalog(*[(rng.randrange(1, 7), rng.randrange(1, 7), "1kg", "OLED") for _ in range(36)])
        s = Scenario(
            category="laptop", goals=dict(price=Goal(op="max", target=4), ram=Goal(op="min", target=4))
        )
        rows = index.decision_values
        expected = {
            k
            for k, v in rows.items()
            if not any(
                w["price"] <= v["price"]
                and w["ram"] >= v["ram"]
                and (w["price"], w["ram"]) != (v["price"], v["ram"])
                for w in rows.values()
            )
        }
        assert {p["id"] for p in decide(index, s)["points"]} == expected


def test_duration_is_not_capacity():
    a, b = [values(dict(price=1, specs=dict(battery=b))) for b in ("12.5 hours", "4500mAh")]
    assert a["runtime"] == 12.5 and a["battery"] is None
    assert b["runtime"] is None and b["battery"] == 4500


@pytest.mark.parametrize(
    "bad",
    [
        dict(price=dict(op="min", target="5")),
        dict(weight=dict(op="lt", target=-2)),
        dict(display=dict(op="eq", target="unknown")),
        dict(rating=dict(op="min", target=7)),
    ],
)
def test_reject_invalid_goals(bad):
    with pytest.raises(ValidationError):
        Scenario(category="laptop", goals=bad)
