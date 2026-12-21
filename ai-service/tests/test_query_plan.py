import pytest
from services.search.query_plan import constraints, interpret
from services.search.ranking import matches

ITEM = dict(brand="Dell", category="laptop", price=50000, rating=4.1,
            specs={"ram": "16 GB DDR5", "storage": "1 TB SSD"})


@pytest.mark.parametrize("query,expected", [
    ("laptpo between ₹40,000 and ₹50,000", True),
    ("laptop 40–50k", True), ("laptop 0.4-0.49 lakh", False),
    ("at least 8 gigabytes RAM with 1024GB SSD", True),
    ("under 16 GB RAM", False), ("above 512GB storage", True),
    ("at least 16GB RAM under 55k and 4+ stars", True),
    ("under 4 stars", False), ("rating above 4", True),
    ("laptop except HP and Dell", False), ("not HP or Asus", True),
    ("under 60k up to 50k", True), ("under 50k up to 50k", False),
    ("at least 8 hours battery", True),
])
def test_eligibility(query, expected):
    assert matches(ITEM, constraints(query)) is expected


def test_preference_and_exclusion_do_not_leak_into_hard_filters():
    plan = interpret("lapotp excluding HP, preferably Lenovo with 32GB RAM, under 60k",
                     {"brand": "HP", "ram": "32GB", "min_price": 99999})
    assert plan["filters"] == {"category": "laptop", "excluded_brands": ["HP"],
                               "max_price": 60000, "max_price_exclusive": True}
    assert plan["preferences"] == ["lenovo with 32gb ram"]
    assert "hp" not in plan["retrieval_query"]
    assert matches(ITEM, plan["filters"])


@pytest.mark.parametrize("text", ["above 50k up to 50k", "HP except HP", "6 stars",
                                  "between 70k and 20k", "at least 32GB RAM with 8GB RAM"])
def test_inconsistent_constraints(text):
    with pytest.raises(ValueError):
        constraints(text)


def test_units_and_ambiguity():
    row = dict(ITEM, specs={"ram": "16384 MiB", "storage": "512GB",
                           "weight": "1.5 kg", "battery": "5000mAh"})
    assert matches(row, constraints("under 1600 grams with 16GiB RAM and 0.5TB SSD"))
    assert not matches(row, constraints("under 1500g"))
    assert matches(row, constraints("at least 5 Ah"))
    assert not matches(row, constraints("over 5000 mAh"))
    assert "max_price" not in constraints("under 1.6 kg")
    assert interpret("samsugn smarphone A52")["retrieval_query"] == "samsung smartphone a52"
    for text in ("8 or 16GB RAM", "phones or laptops"):
        with pytest.raises(ValueError):
            constraints(text)


def test_mobile_generation_is_not_weight():
    assert constraints("5G phones under 15000") == {"category": "phone", "max_price": 15000, "max_price_exclusive": True}
    assert constraints("earbuds under 5g")["max_weight"] == 5


def test_range_units_are_not_price_or_exact_capacity():
    assert constraints("8–16 GB RAM") == {"min_ram": 8, "max_ram": 16}
    assert constraints("between 512GB and 1TB storage") == {"min_storage": 512, "max_storage": 1024}
    assert constraints("16GB RAM and 512GB SSD") == {"ram": "16GB", "storage": "512GB"}
    with pytest.raises(ValueError):
        constraints("32GB to 8GB RAM")


@pytest.mark.parametrize("query, expected", [
    ("1 1/2 hp pool pump", {}), ("7.5 hp vfd", {}), ("hp laptop", {"brand": "HP", "category": "laptop"}),
    ("laptop under 500 hp", {"brand": "HP", "category": "laptop", "max_price": 500, "max_price_exclusive": True}),
    ("nike air max 90", {}), ("phone max 20000", {"category": "phone", "max_price": 20000}),
    ("budget max 500", {"max_price": 500}),
    ("20 lb aquarium sand", {}), ("laptop 2 kg", {"category": "laptop", "max_weight": 2000}),
])
def test_other_departments_do_not_look_like_electronics_filters(query, expected):
    assert constraints(query) == expected


@pytest.mark.parametrize("query", ["samsung galaxy phone case", "charger for hp laptop", "micro sd card 32gb",
                                   "4tb external hard drive ps4", "apple watch band"])
def test_accessories_do_not_inherit_device_filters(query):
    assert constraints(query) == {}


def test_accessories_keep_price_limits_and_bundles_stay_devices():
    assert constraints("iphone case under 500") == {"max_price": 500, "max_price_exclusive": True}
    assert constraints("dell laptop with charger") == {"brand": "Dell", "category": "laptop"}


def test_spelling_leaves_established_catalog_words_alone():
    counts = {"sneakers": 40, "speakers": 900, "speakrs": 2}
    plan = interpret("sneakers", frequency=lambda word: counts.get(word, 0))
    assert plan["corrections"] == {} and plan["retrieval_query"] == "sneakers"
    assert interpret("speakrs", frequency=lambda word: counts.get(word, 0))["corrections"] == {"speakrs": "speakers"}
