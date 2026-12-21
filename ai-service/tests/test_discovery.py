from types import SimpleNamespace
import json
import pytest

from services.search.eligibility import Columns
from services.search.discovery import Selection, Suggestions, refine, translate
from services.search.query_plan import interpret
from services.search.reviews import summarize
from services.search.vision import decode

ROWS = {
    i: dict(
        name=brand + " Studio",
        brand=brand,
        category="laptop",
        price=price,
        specs={"ram": ram},
        rating=rating,
    )
    for i, (brand, price, ram, rating) in enumerate(
        [("Dell", 45000, "16 GB DDR4", 4.2), ("HP", 35000, "8GB", None), ("Asus", 50000, "16GB", 4.6)]
    )
}
INDEX = SimpleNamespace(products=ROWS, columns=Columns(list(ROWS), ROWS))


def test_facets_keep_text_limits_and_count_other_brands():
    base = interpret("laptop under 50000")["filters"]
    filters, facets, count = refine(INDEX, base, Selection(brand="Dell", max_price=60000))
    assert facets["brand"] == {"HP": 1, "Dell": 1} and count == 1
    assert filters["max_price"] == 50000 and filters["max_price_exclusive"]
    assert refine(INDEX, base, Selection(ram="16GB", min_rating=4))[2] == 1
    assert refine(INDEX, base, Selection(brand="Asus"))[2] == 0


def test_autocomplete_and_language():
    terms = Suggestions(ROWS)
    assert terms.complete("DELL")[0] == "Dell"
    assert "laptop" in terms.complete("laptpo")
    assert terms.complete("") == []
    for query in ["५०००० से कम लैपटॉप दिखाओ", "laptop 50 hazar se kam dikhao"]:
        filters = interpret(translate(query))["filters"]
        assert (
            filters["category"] == "laptop"
            and filters["max_price"] == 50000
            and filters["max_price_exclusive"]
        )


def test_review_evidence_and_invalid_photo():
    summary = summarize(["Great screen but weak battery", "Battery is not good.", "unknown"])
    assert summary["Battery"]["negative"] == 2
    assert summary["Display"]["positive"] == 1
    with pytest.raises(ValueError):
        decode(b"no pixels")


def test_learned_pipeline_rejects_leakage_and_ungraded_rows(tmp_path, monkeypatch):
    from tools.train_ranker import train
    from services.search import learned
    from tools.judgments import export_pool

    ids = ["a", "b", "c", "d"]
    index = SimpleNamespace(
        products={pid: dict(name=pid + " laptop", price=i + 1) for i, pid in enumerate(ids)},
        docs=dict.fromkeys(ids, "laptop"),
        name="fixture",
    )
    for folder, queries in [("train", ["a laptop", "b laptop", "c laptop"]), ("test", ["d laptop"])]:
        export_pool(tmp_path / folder, index, {q: {"keyword": ids} for q in queries})
    args = (tmp_path / "train", tmp_path / "test", tmp_path / "model.txt")
    with pytest.raises(ValueError, match="grade"):
        train(*args)
    for path in tmp_path.glob("*/ratings.json"):
        data = json.loads(path.read_text())
        for case in data["data"]:
            for p in case["candidates"]:
                p["grade"] = 3 if p["name"] == case["query"] else 0
        path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="overlap"):
        train(args[0], args[0], args[-1])
    assert train(*args)["validation_groups"] == 1
    monkeypatch.setenv("RANK_MODEL", str(args[-1]))
    assert sorted(learned.rank("d laptop", ids, index.products)[0]) == ids
