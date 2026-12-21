"""Optional Groq assistant. Every function falls back to local behavior when the key is missing or a call fails."""
import json
import logging

from groq import Groq

from config import GROQ_API_KEY, GROQ_MODEL
from services.infra import search_metrics
from services.infra.llm_prompts import COMPARISON_PROMPT, EXPLANATION_PROMPT, FILTER_PROMPT
from services.search.ranking import digest

log = logging.getLogger(__name__)

_client = Groq(api_key=GROQ_API_KEY, timeout=20, max_retries=0) if GROQ_API_KEY else None

FILTER_KEYS = ("category", "brand", "min_price", "max_price", "min_rating", "ram", "storage", "weight", "battery")


def _complete_json(system, user, temperature, max_tokens):
    """Ask for one JSON object, reusing a recent identical answer so a repeated search costs no model call.

    Only successful answers are cached. Raises on transport or decoding failure; callers choose the fallback.
    """
    key = "llm:v1:" + digest([GROQ_MODEL, system, user, temperature, max_tokens])
    cached = search_metrics.read(key)
    if isinstance(cached, dict):
        return cached
    response = _client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=temperature,
        max_tokens=max_tokens,
        response_format={"type": "json_object"},
    )
    result = json.loads(response.choices[0].message.content.strip())
    if isinstance(result, dict):
        search_metrics.save(key, result)
    return result


def parse_query_with_llm(query: str) -> dict:
    """Extract structured filters from a raw query, or return all-null filters so local rules still run."""
    empty = dict.fromkeys(FILTER_KEYS)
    if not _client:
        return empty
    try:
        return {**empty, **_complete_json(FILTER_PROMPT, query, temperature=0, max_tokens=300)}
    except Exception as exc:
        log.warning("Query parsing with the LLM failed (%s)", type(exc).__name__)
        return empty


def generate_bulk_explanations(query: str, products: list) -> dict:
    """Map product_id to a short explanation in one call. Every product gets an entry, empty on failure."""
    fallback = {p.get("product_id", p.get("name", str(i))): "" for i, p in enumerate(products)}
    if not _client or not products:
        return fallback
    summaries = [{"id": p.get("product_id", p.get("name")), "name": p.get("name", ""),
                  "category": p.get("category", ""), "price": p.get("price", ""),
                  "description": p.get("description", ""), "specs": p.get("specs", {})} for p in products]
    message = f'User query: "{query}"\n\nProducts:\n{json.dumps(summaries, indent=2)}'
    try:
        explanations = _complete_json(EXPLANATION_PROMPT, message, temperature=0.4, max_tokens=800)
        return {**fallback, **explanations}
    except Exception as exc:
        log.warning("Generating explanations failed (%s)", type(exc).__name__)
        return fallback


def _catalog_verdict(products):
    prices = [p["price"] for p in products]
    lowest = min(prices)
    if lowest == max(prices):
        return f"All selected products cost ₹{lowest:,.2f}."
    cheapest = ", ".join(p["name"] for p in products if p["price"] == lowest)
    return (f"Lowest price · {cheapest} at ₹{lowest:,.2f}. "
            f"The price difference from the most expensive option is ₹{max(prices) - lowest:,.2f}.")


def generate_comparison_summary(products: list) -> dict:
    """Compare two or three products. Without the LLM, summarize the price gap from catalog data."""
    fallback = {"source": "catalog", "best_value": "", "best_performance": "", "verdict": _catalog_verdict(products)}
    if not _client:
        return fallback
    summaries = [{"name": p.get("name", ""), "price": p.get("price", ""), "rating": p.get("rating", ""),
                  "specs": p.get("specs", {}), "description": p.get("description", "")} for p in products]
    try:
        result = _complete_json(COMPARISON_PROMPT, f"Compare these products:\n{json.dumps(summaries, indent=2)}",
                                temperature=0.3, max_tokens=400)
        names = {p["name"] for p in products}
        if not isinstance(result, dict) or not isinstance(result.get("verdict"), str) or not result["verdict"].strip():
            return fallback
        return {"source": "groq", "verdict": result["verdict"],
                **{key: result[key] if result.get(key) in names else "" for key in ("best_value", "best_performance")}}
    except Exception as exc:
        log.warning("Generating the comparison summary failed (%s)", type(exc).__name__)
        return fallback
