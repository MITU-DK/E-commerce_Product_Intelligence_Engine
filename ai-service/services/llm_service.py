import json
from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL

# Takes a raw natural language query from the user and uses the Groq LLM
# to extract a structured filter object, using it 
# for hybrid search (semantic + metadata filtering).

# Initialize Groq client once as a singleton
_client = Groq(api_key=GROQ_API_KEY, timeout=20, max_retries=0) if GROQ_API_KEY else None

# This is the prompt that instructs the LLM on what to do.
# It is a "few-shot" prompt: we show it example inputs/outputs so it understands the task.
SYSTEM_PROMPT = """
You are a product filter extraction engine for an e-commerce search platform.

Your job is to analyze a user's natural language product search query and extract structured filter criteria as a JSON object.

ALWAYS return a valid JSON object with EXACTLY these keys:
{
  "category": string or null,
  "brand": string or null,
  "min_price": number or null,
  "max_price": number or null,
  "min_rating": number or null,
  "ram": string or null,
  "storage": string or null,
  "weight": string or null,
  "battery": string or null
}

RULES:
- Set a field to null if the query does NOT mention it.
- Normalize category names: "laptop" for any laptop, "phone" for any mobile/smartphone, "headphone" for any audio product.
- For prices, extract the numeric value. "₹50k" means 50000. "50,000" means 50000.
- "under X" or "below X" sets max_price. "above X" or "over X" sets min_price.
- "highly rated" or "good rating" sets min_rating to 4.0. "top rated" sets min_rating to 4.5.
- "lightweight" sets weight to "light". "heavy" sets weight to "heavy".
- "good battery" or "long battery" sets battery to "good".
- For RAM, normalize to GB format: "16 gigs" -> "16GB", "8 gig ram" -> "8GB".
- For storage, normalize: "512 gig storage" -> "512GB", "1TB" stays "1TB".
- Return ONLY the JSON object. No explanation, no markdown, no code fences.

EXAMPLES:

Input: "show me laptops under 50000 with 16GB RAM"
Output: {"category": "laptop", "brand": null, "min_price": null, "max_price": 50000, "min_rating": null, "ram": "16GB", "storage": null, "weight": null, "battery": null}

Input: "Apple phones above 4.5 rating"
Output: {"category": "phone", "brand": "Apple", "min_price": null, "max_price": null, "min_rating": 4.5, "ram": null, "storage": null, "weight": null, "battery": null}

Input: "lightweight laptop with good battery under ₹45k"
Output: {"category": "laptop", "brand": null, "min_price": null, "max_price": 45000, "min_rating": null, "ram": null, "storage": null, "weight": "light", "battery": "good"}

Input: "gaming laptops"
Output: {"category": "laptop", "brand": null, "min_price": null, "max_price": null, "min_rating": null, "ram": null, "storage": null, "weight": null, "battery": null}
""".strip()


def parse_query_with_llm(query: str) -> dict:
    """
    Send the user's raw query to the Groq LLM and get back a structured
    filter dict. If the API key is missing or the call fails, returns an
    empty filter dict so local rules and hybrid retrieval can still run.
    """
    empty_filters = {
        "category": None, "brand": None,
        "min_price": None, "max_price": None,
        "min_rating": None, "ram": None,
        "storage": None, "weight": None,
        "battery": None,
    }

    if not _client:
        # No API key set — return empty filters (pure semantic search fallback)
        return empty_filters

    try:
        response = _client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": query},
            ],
            temperature=0,        # 0 = deterministic, no creative variation
            max_tokens=300,       # Filter JSON is small, no need for more
            response_format={"type": "json_object"},  # Force JSON output mode
        )

        raw = response.choices[0].message.content.strip()
        parsed = json.loads(raw)

        # Merge with empty_filters to guarantee all keys exist even if LLM omits some
        return {**empty_filters, **parsed}

    except Exception as e:
        print(f"[llm_service] ERROR parsing query with LLM: {type(e).__name__}")
        return empty_filters


# ─────────────────────────────────────────────────────────
# Phase 7 - Recommendation Explanation
# ─────────────────────────────────────────────────────────

EXPLANATION_SYSTEM_PROMPT = """
You are an expert e-commerce shopping assistant that helps users understand why recommended products fit their needs.
Your task is to write a helpful, personalized 1-2 sentence explanation explaining the logic behind recommending a product based on the user's query and product specifications.

CRITICAL RULES:
- Explain the BENEFIT and RELEVANCE of the product to the user's query. (e.g. explain how the specs meet their goals, such as multitasking, gaming, or saving money under budget).
- NEVER just copy-paste or list specs as a summary (e.g., do not write "HP laptop with 8GB RAM, 512GB SSD at ₹49,850"). Instead, weave them into a meaningful, natural sentence.
- NEVER repeat the query back to the user or write tautologies (e.g., "HP i5 laptop under 60000 is this").
- Highlight key tradeoffs or compromises honestly if the product is an alternative (e.g., if it has an i3 processor instead of i5, explain how it is a budget-friendly compromise).
- Keep explanations engaging, natural, and under 100 words.
- Return ONLY a valid JSON object mapping each product's "id" to its explanation string. No markdown, no code fences, no extra text.

EXAMPLE:
User query: "lightweight laptop with good battery"
Input products: [{"id": "p1", "name": "MacBook Air M2", "price": 99900, "specs": {"battery": "18 hrs", "weight": "1.24 kg"}}]
Output: {"p1": "At just 1.24kg, this MacBook Air is incredibly portable, and its 18-hour battery ensures you can work all day on the go without needing a charger."}

User query: "hp i5 laptop under 60000"
Input products: [{"id": "p2", "name": "HP 15s Intel i5", "price": 49850, "specs": {"ram": "8GB", "storage": "512GB"}}]
Output: {"p2": "This model packs a capable i5 processor for smooth multitasking while keeping you well under budget with a savings of over ₹10,000."}
""".strip()


def generate_bulk_explanations(query: str, products: list) -> dict:
    """
    Send the user's query + all matched products to Groq in ONE call.
    Returns a dict mapping product_id -> ai_explanation string.
    Falls back to empty strings if the LLM call fails.
    """
    # Build the fallback: every product gets an empty explanation
    fallback = {p.get("product_id", p.get("name", str(i))): "" for i, p in enumerate(products)}
    # p is the product dictionary, i is its index).
    if not _client or not products:
        return fallback

    # Build a minimal product list to send to the LLM (avoid sending huge payloads)
    product_summaries = []
    for p in products:
        product_summaries.append({
            "id": p.get("product_id", p.get("name")),
            "name": p.get("name", ""),
            "category": p.get("category", ""),
            "price": p.get("price", ""),
            "description": p.get("description", ""),
            "specs": p.get("specs", {}),
        })

    user_message = f'User query: "{query}"\n\nProducts:\n{json.dumps(product_summaries, indent=2)}'

    try:
        response = _client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": EXPLANATION_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.4,   # Slightly creative, but still grounded
            max_tokens=800,
            response_format={"type": "json_object"},
        )

        raw = response.choices[0].message.content.strip()
        explanations = json.loads(raw)
        print(f"[llm_service] Generated {len(explanations)} explanations.")
        return {**fallback, **explanations}  # Merge: fallback ensures all ids are present

    except Exception as e:
        print(f"[llm_service] ERROR generating explanations: {type(e).__name__}")
        return fallback


# ─────────────────────────────────────────────────────────
# Phase 9 - AI Comparison Summary
# ─────────────────────────────────────────────────────────

COMPARISON_SYSTEM_PROMPT = """
You are an expert AI shopping assistant helping a user decide between products.

You will receive a list of products (with name, price, specs, rating).
Generate a concise comparison summary with:
1. "best_value": The product name that offers the best value for money.
2. "best_performance": The product name that offers the best performance/specs.
3. "verdict": A 2-3 sentence overall recommendation. Mention product names, key trade-offs, and who each product is best suited for.

Return ONLY a JSON object with exactly these keys: "best_value", "best_performance", "verdict".
No markdown, no code fences, just raw JSON.
""".strip()


def generate_comparison_summary(products: list) -> dict:
    """
    Phase 9: Given a list of 2-3 products, ask the LLM to generate
    a structured comparison verdict (best value, best performance, overall verdict).
    """
    prices = [p["price"] for p in products]
    lowest = min(prices)
    names = [p["name"] for p in products if p["price"] == lowest]
    verdict = (f"All selected products cost ₹{lowest:,.2f}." if lowest == max(prices)
               else f"Lowest price · {', '.join(names)} at ₹{lowest:,.2f}. "
                    f"The price difference from the most expensive option is ₹{max(prices)-lowest:,.2f}.")
    fallback = {"source": "catalog", "best_value": "", "best_performance": "", "verdict": verdict}
    if not _client:
        return fallback

    product_summaries = []
    for p in products:
        product_summaries.append({
            "name": p.get("name", ""),
            "price": p.get("price", ""),
            "rating": p.get("rating", ""),
            "specs": p.get("specs", {}),
            "description": p.get("description", ""),
        })

    user_message = f"Compare these products:\n{json.dumps(product_summaries, indent=2)}"

    try:
        response = _client.chat.completions.create(
            model=GROQ_MODEL,
            messages=[
                {"role": "system", "content": COMPARISON_SYSTEM_PROMPT},
                {"role": "user", "content": user_message},
            ],
            temperature=0.3,
            max_tokens=400,
            response_format={"type": "json_object"},
        )
        raw = response.choices[0].message.content.strip()
        result = json.loads(raw)
        names = {p["name"] for p in products}
        if not isinstance(result, dict) or not isinstance(result.get("verdict"), str) or not result["verdict"].strip():
            return fallback
        return {"source": "groq", "verdict": result["verdict"],
                **{key: result[key] if result.get(key) in names else ""
                   for key in ("best_value", "best_performance")}}

    except Exception as e:
        print(f"[llm_service] ERROR generating comparison summary: {type(e).__name__}")
        return fallback
