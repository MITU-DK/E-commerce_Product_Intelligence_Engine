import json
from groq import Groq
from config import GROQ_API_KEY, GROQ_MODEL

# Takes a raw natural language query from the user and uses the Groq LLM
# to extract a structured filter object, using it 
# for hybrid search (semantic + metadata filtering).

# Initialize Groq client once as a singleton
_client = Groq(api_key=GROQ_API_KEY) if GROQ_API_KEY else None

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
    empty filter dict so the pipeline degrades gracefully to pure semantic search.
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
        print("[llm_service] WARNING: No GROQ_API_KEY found. Skipping query parsing.")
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
        print(f"[llm_service] ERROR parsing query with LLM: {e}")
        return empty_filters
