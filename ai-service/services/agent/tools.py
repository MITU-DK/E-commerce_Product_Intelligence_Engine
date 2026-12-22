"""The three things the assistant can do. All are read-only and answer from one pinned catalog snapshot."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from services.agent.limits import enforce
from services.search.cards import card
from services.search.decisions import decide, from_filters
from services.search.query_units import capacity, measurement

SHOWN = 5
SPECS = ("ram", "storage", "weight", "display", "battery", "processor", "color", "seller")


class Search(BaseModel):
    """Search the catalog. Limits the shopper stated are applied by the server whatever you pass."""

    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=200, description="What to look for, in plain words.")
    category: Literal["laptop", "phone", "headphone"] | None = None
    brand: str | None = Field(None, max_length=40, description="Only if the shopper requires this brand.")
    brands: list[str] | None = Field(None, max_length=6, description="Any of these brands, if the shopper allows several.")
    exclude_brands: list[str] | None = Field(None, max_length=10, description="Brands the shopper does not want.")
    min_price: float | None = Field(None, ge=0, le=1e12, description="Rupees.")
    max_price: float | None = Field(None, ge=0, le=1e12, description="Rupees.")
    min_rating: float | None = Field(None, ge=0, le=5)
    min_ram_gb: float | None = Field(None, ge=0, le=4096)
    min_storage_gb: float | None = Field(None, ge=0, le=1_000_000)
    max_weight_kg: float | None = Field(None, ge=0, le=1000)


class Tradeoffs(BaseModel):
    """When too little matches, find which single change to the shopper's limits opens up more products."""

    model_config = ConfigDict(extra="forbid")
    category: Literal["laptop", "phone", "headphone"] | None = None


class Details(BaseModel):
    """Full catalog facts for products already returned by another tool."""

    model_config = ConfigDict(extra="forbid")
    ids: list[str] = Field(min_length=1, max_length=4)


TOOLS = {"search_products": Search, "explore_tradeoffs": Tradeoffs, "product_details": Details}


def schemas():
    def schema(name, model):
        parameters = model.model_json_schema()
        return {"type": "function", "function": {"name": name, "description": parameters.pop("description"),
                                                 "parameters": parameters}}
    return [schema(name, model) for name, model in TOOLS.items()]


def summary(product):
    specs = product.get("specs") or {}
    return {"id": product["product_id"], "name": product["name"], "brand": product.get("brand"),
            "category": product.get("category"), "price_inr": product.get("price"),
            "rating": product.get("rating"), **{key: specs[key] for key in SPECS if specs.get(key)}}


class Session:
    """Tool state for one reply: the snapshot, the stated limits and what has been looked up."""

    def __init__(self, index, search, limits, evidence):
        self.index, self.search, self.stated, self.evidence = index, search, limits, evidence
        self.applied, self.model = dict(limits), None
        self.products, self.seen, self.tradeoffs, self.searched = [], {}, None, False
        self.closest = False  # Cards that miss a limit, shown because nothing meets them all.

    def run(self, name, arguments):
        return getattr(self, name)(TOOLS[name](**arguments))

    def show(self, product):
        self.seen[product["product_id"]] = product
        price = product.get("price")
        self.evidence.add(price)
        self.evidence.add(product.get("rating"), "star")
        for text in (product["name"], product.get("description", ""), *map(str, product.get("specs", {}).values())):
            self.evidence.read(text)
        return summary(product)

    def filters(self, wanted):
        keys = ("category", "brand", "brands", "min_price", "max_price", "min_rating")
        chosen = {key: getattr(wanted, key) for key in keys if getattr(wanted, key)}
        chosen.update({key: value for key, value in (("min_ram", wanted.min_ram_gb), ("min_storage", wanted.min_storage_gb))
                       if value})
        if wanted.exclude_brands:
            chosen["excluded_brands"] = wanted.exclude_brands
        if wanted.max_weight_kg:
            chosen["max_weight"] = wanted.max_weight_kg * 1000
        return enforce(chosen, self.stated)

    def search_products(self, wanted):
        filters = self.filters(wanted)
        found = self.search(self.index, wanted.query, filters, SHOWN)
        self.applied, self.searched, self.closest = filters, True, False
        self.products = [card(self.index, self.index.products[row["product_id"]]) for row in found]
        matching = int(self.index.columns.mask(filters).sum())
        return {"applied_limits": filters, "products_meeting_limits": matching,
                "top_results": [self.show(product) for product in self.products]}

    def explore_tradeoffs(self, wanted):
        filters = dict(self.applied)
        if wanted.category:
            filters.setdefault("category", wanted.category)
        scenario = from_filters(filters)
        if scenario is None:
            return {"error": "Needs a category and at least one numeric or display limit."}
        for goal in scenario["goals"].values():
            goal.locked = False
        result = decide(self.index, _scenario(scenario))
        options = []
        for option in result["options"][:4]:
            product = self.index.products[option["id"]]
            misses = [{"limit": key, "required": goal.target, "actual": option["values"][key]}
                      for key, goal in scenario["goals"].items() if key in option["edits"]]
            options.append({**self.show(product), "misses": misses})
            for miss in misses:
                self._note(miss["limit"], miss["required"], miss["actual"])
        changes = []
        for relaxation in result["relaxations"][:5]:
            change = {key: None if goal is None else goal.target for key, goal in relaxation["edits"].items()}
            for key, value in change.items():
                self._note(key, scenario["goals"][key].target if key in scenario["goals"] else None, value)
            changes.append({"change_to": change, "matches": relaxation["matches"], "example": relaxation["example"]})
        self.tradeoffs = {"exact_matches": result["exact"], "closest_products": options, "single_changes": changes}
        if not self.products and options:
            self.closest = result["exact"] == 0
            self.products = [card(self.index, self.index.products[o["id"]]) for o in options]
        return self.tradeoffs

    def _note(self, key, required, actual):
        unit = {"weight": "g", "ram": "gb", "storage": "gb", "rating": "star", "battery": "mah", "runtime": "hour"}.get(key)
        if key == "price" or unit:
            self.evidence.add(required, unit)
            self.evidence.add(actual, unit)

    def product_details(self, wanted):
        rows = []
        for pid in wanted.ids:
            if pid not in self.index.products:
                rows.append({"id": pid, "error": "No such product."})
                continue
            product = self.index.products[pid]
            rows.append({**self.show(product), "description": str(product.get("description", ""))[:400],
                         "specs": product.get("specs", {})})
        return {"products": rows}


def _scenario(data):
    from services.search.decisions import Scenario
    for key, goal in data["goals"].items():
        if key != "display":
            goal.target = float(goal.target)
    return Scenario(**data)
