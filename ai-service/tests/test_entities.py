from services.search.entities import Entities, identifier


def test_same_identifier_keeps_variants_and_excludes_ineligible_sellers():
    base = dict(brand="Dell", category="laptop", name="Dell laptop")
    rows = {pid: dict(base, price=price, specs={"gtin": "4006381333931", "storage": storage})
            for pid, price, storage in [("a", 20, "1TB"), ("b", 10, "1024GB"), ("c", 30, "512GB")]}
    rows["d"] = dict(base, specs={}, price=15)
    rows["e"] = dict(base, specs={"gtin": "4006381333930"}, price=15)
    entities = Entities(rows)
    assert entities.collapse(list(rows)) == ["a", "c", "d", "e"]
    assert [r["price"] for r in entities.offers("a", rows, set(rows))] == [10, 20]
    assert not entities.offers("a", rows, {"a", "c"})
    assert identifier(rows["e"]) is None


def test_part_number_needs_brand_and_variant():
    rows = {i: {"brand": brand, "price": i, "specs": {"mpn": "X12", "color": color}}
            for i, (brand, color) in enumerate([("HP","red"), ("hp","red"), ("HP","black"), ("Dell","red")])}
    assert Entities(rows).collapse(list(rows)) == [0, 2, 3]


def test_cross_seller_fuzzy_matching_requires_matching_variant_and_model():
    def listing(title, seller, ram="16GB"):
        return dict(name=title, brand="Dell", price=42, category="laptop",
                    specs=dict(seller=seller, ram=ram, storage="1TB"))
    rows = {
        "a": listing("Dell XPS AX123 Laptop", "Shop 1"),
        "b": listing("Dell Laptop XPS AX123", "Shop 2"),
        "c": listing("Dell XPS AX123 Laptp", "Shop 3"),
        "d": listing("Dell XPS AX123 Laptop", "Shop 4", "8GB"),
        "e": listing("Dell XPS AX124 Laptop", "Shop 5"),
        "f": listing("Dell XPS AX123 Laptop Pro", "Shop 6"),
    }
    grouped = Entities(rows)
    assert set(grouped.siblings) == {"a", "b", "c"}
    assert grouped.evidence["a"] == "similar_title_and_model"


def test_preference_is_bounded_and_opt_in():
    from services.search.recommendations import prefer
    rows = {1: dict(price=99, rating=4, brand="B"), 2: dict(price=50, rating=5, brand="A"),
            3: dict(price=1, rating=5, brand="A")}
    scores = {1: .91, 2: .90, 3: .50}
    seed = dict(price=100, brand="A")
    assert prefer(rows, [1, 2, 3], seed, scores, "similarity") == [1, 2, 3]
    for mode in ("rating", "brand", "price"):
        assert prefer(rows, [1, 2, 3], seed, scores, mode) == [2, 1, 3]
