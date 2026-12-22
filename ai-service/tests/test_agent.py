"""The assistant's guarantees, checked with a scripted model so no network or weights are needed."""
import json
from types import SimpleNamespace

import pytest

from services.agent import assistant
from services.agent.grounding import Evidence
from services.agent.limits import stated
from services.search.decisions import DecisionColumns, values
from services.search.eligibility import Columns

ROWS = {
    pid: dict(product_id=pid, id=pid, name=name, brand=brand, category="laptop", price=price, rating=4.4,
              description="", specs={"ram": "16GB", "weight": weight})
    for pid, name, brand, price, weight in [
        ("a", "Lenovo Slim", "Lenovo", 57990.0, "1.28kg"),
        ("b", "HP Pavilion", "HP", 49000.0, "1.7kg"),
        ("c", "Dell Vostro", "Dell", 64000.0, "1.2kg"),
    ]
}


class Index:
    name = "v1"
    products = ROWS
    columns = Columns(list(ROWS), ROWS)
    decision_values = {pid: values(row) for pid, row in ROWS.items()}
    decision_columns = DecisionColumns(list(ROWS), decision_values)
    lexical = SimpleNamespace(frequency=lambda word: 0)
    entities = SimpleNamespace(offers=lambda *args: [], evidence={})
    all_ids = set(ROWS)


def search(index, query, filters, top_k):
    mask = index.columns.mask(filters)
    return [row for row, keep in zip(index.products.values(), mask) if keep][:top_k]


def call(name, **arguments):
    return {"content": "", "tool_calls": [
        {"id": name, "type": "function", "function": {"name": name, "arguments": json.dumps(arguments)}}]}


def script(*turns):
    remaining = list(turns)

    def complete(messages, tools, tool_choice):
        complete.seen.append(messages)
        turn = remaining.pop(0)
        return turn if isinstance(turn, dict) else {"content": turn, "tool_calls": []}

    complete.seen = []
    return complete


def ask(complete, *texts, shown=()):
    messages = [{"role": "user", "content": text} for text in texts]
    return assistant.reply(Index, search, complete, messages, shown)


def names(answer):
    return [product["name"] for product in answer["products"]]


def test_the_model_cannot_loosen_a_stated_limit():
    model = script(call("search_products", query="laptop", max_price=200000, brand="HP"), "The Lenovo Slim fits.")
    answer = ask(model, "laptop under 60k, avoid HP")
    assert names(answer) == ["Lenovo Slim"]
    assert answer["limits"]["max_price"] == 60000 and answer["limits"]["excluded_brands"] == ["HP"]
    assert "brand" not in answer["limits"]


def test_the_model_may_tighten_a_limit_but_not_loosen_it():
    model = script(call("search_products", query="laptop", max_price=50000), "The HP Pavilion is ₹49,000.")
    answer = ask(model, "laptop under 60k")
    assert names(answer) == ["HP Pavilion"] and answer["limits"]["max_price"] == 50000


def test_a_mentioned_brand_can_be_excluded_by_the_model():
    model = script(call("search_products", query="laptop", exclude_brands=["Dell"]), "Here are some laptops.")
    answer = ask(model, "laptops, my brother says Dell is bad so skip it")
    assert names(answer) == ["Lenovo Slim", "HP Pavilion"]


def test_units_are_not_mistaken_for_prices():
    evidence = Evidence()
    evidence.read("6,000 mAh battery")
    assert evidence.unsupported("A 6000 mAh battery.") == []
    assert stated(["phones under 60000", "anything cheaper than 25000?"])["max_price"] == 25000


def test_a_later_statement_replaces_an_earlier_one():
    assert stated(["laptop under 60k, not HP", "actually up to 70k is fine"]) == {
        "category": "laptop", "max_price": 70000, "excluded_brands": ["HP"]}
    assert stated(["laptop not HP", "show me HP laptops"]) == {"category": "laptop", "brand": "HP"}
    assert stated(["laptop with 16GB RAM under 60k", "phone instead"]) == {
        "category": "phone", "max_price": 60000, "max_price_exclusive": True}
    assert stated(["under 40000", "at least 50000"]) == {"min_price": 50000}


def test_invented_figures_are_rejected_then_replaced_by_catalog_facts():
    model = script(call("search_products", query="laptop"), "The Lenovo Slim is ₹42,000.", "It costs ₹41,000.")
    answer = ask(model, "laptop under 60k")
    assert answer["source"] == "search" and answer["reason"] == "unsupported_figures"
    assert "₹57,990" in answer["reply"] and "42,000" not in answer["reply"]


def test_a_corrected_reply_is_kept():
    model = script(call("search_products", query="laptop"), "It weighs 900g.", "It weighs 1.28 kg, ₹57,990.")
    answer = ask(model, "light laptop under 60k")
    assert answer["source"] == "assistant" and "1.28 kg" in answer["reply"]
    assert [step["tool"] for step in answer["steps"]] == ["search_products", "check_figures"]


def test_differences_and_rounded_figures_count_as_known():
    evidence = Evidence()
    evidence.add(57990.0)
    evidence.add(60000.0)
    assert evidence.unsupported("About ₹58,000, which leaves ₹2,010. Under 60k.") == []
    assert evidence.unsupported("Just ₹45,000 with 32GB") == ["₹45,000", "32 gb"]


def test_nothing_matching_leads_to_tradeoffs():
    model = script(call("search_products", query="laptop"), call("explore_tradeoffs"),
                   "Nothing is under ₹50,000 and 1.3 kg. Raising the budget to ₹57,990 gets the Lenovo Slim.")
    answer = ask(model, "laptop under 50000 and under 1.3kg, not HP")
    assert answer["source"] == "assistant"
    assert answer["tradeoffs"]["exact_matches"] == 0
    assert any(change["change_to"].get("price") == 57990 for change in answer["tradeoffs"]["single_changes"])
    assert "HP Pavilion" not in names(answer)
    assert answer["closest"]


@pytest.mark.parametrize("model", [None, script()])
def test_without_a_working_model_search_still_answers(model):
    answer = ask(model, "laptop under 50000")
    assert answer["source"] == "search" and names(answer) == ["HP Pavilion"]


def test_the_fallback_explains_the_smallest_change():
    answer = ask(None, "laptop under 50000 and under 1.3kg, not HP")
    assert answer["reply"] == "Nothing meets every limit. A budget of ₹57,990 would give 1 match."


def test_bad_tool_calls_are_reported_back_to_the_model():
    model = script(call("delete_catalog"), call("search_products", max_price="cheap"),
                   call("search_products", query="laptop", brand=None), "Here are some laptops.")
    answer = ask(model, "a laptop")
    assert [step["ok"] for step in answer["steps"]] == [False, False, True]
    assert answer["source"] == "assistant" and len(answer["products"]) == 3


def test_follow_ups_see_what_is_on_screen():
    model = script("The Dell Vostro costs ₹6,010 more than the Lenovo Slim.")
    answer = ask(model, "compare them", shown=["a", "c", "missing"])
    assert names(answer) == ["Lenovo Slim", "Dell Vostro"] and answer["source"] == "assistant"
    assert "Dell Vostro" in model.seen[0][0]["content"]


@pytest.mark.parametrize("sentence, limits", [
    ("Up to ₹57990 is fine", {"max_price": 57990}),
    ("Weight up to 1700 g is fine", {"max_weight": 1700}),
    ("At least 8GB RAM is fine", {"min_ram": 8}),
    ("At least 256GB storage is fine", {"min_storage": 256}),
    ("Rating at least 4 is fine", {"min_rating": 4}),
    ("At least 4000 mAh battery is fine", {"min_battery": 4000}),
])
def test_suggested_changes_are_understood(sentence, limits):
    # The sentences the interface sends for a one-click change.
    assert stated([sentence]) == limits


def test_a_rate_limited_or_retired_model_hands_over_to_the_next(monkeypatch):
    import groq
    import httpx

    from services.agent import model

    asked = []

    def create(**kwargs):
        asked.append(kwargs["model"])
        if len(asked) < 3:
            kind = groq.RateLimitError if len(asked) == 1 else groq.NotFoundError
            response = httpx.Response(429, request=httpx.Request("POST", "http://groq.test"))
            raise kind("unavailable", response=response, body=None)
        message = SimpleNamespace(content="hello", tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(model, "GROQ_MODEL", "one")
    monkeypatch.setenv("GROQ_FALLBACK_MODELS", "two,three")
    assert model.completion(client)([], [], "auto") == {"content": "hello", "tool_calls": [], "model": "three"}
    assert asked == ["one", "two", "three"]


def test_cards_left_on_screen_obey_a_new_limit():
    model = script("Only the HP Pavilion is that cheap, at ₹49,000.")
    answer = ask(model, "laptop", "anything cheaper than 50000?", shown=["a", "b", "c"])
    assert names(answer) == ["HP Pavilion"]


def test_grouped_digits_are_read_as_one_price():
    evidence = Evidence()
    evidence.add(35990.0)
    assert evidence.unsupported("It costs ₹35\u202f990.") == []
