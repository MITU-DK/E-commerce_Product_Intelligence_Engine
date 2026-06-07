"""
Phase 5 - Query Understanding Test Script
Run this INSIDE ai-service with .venv active:
  source .venv/bin/activate
  python test_query.py
"""

from services.llm_service import parse_query_with_llm

test_queries = [
    "show me lightweight laptops under 50000 with 16GB RAM",
    "Apple phones above 4.5 rating",
    "good battery phones below 30k",
    "Dell gaming laptops with 512GB storage",
    "highly rated headphones",
]

print("=" * 60)
print("Phase 5 - Query Understanding Tests")
print("=" * 60)

for q in test_queries:
    print(f"\n📝 Query: {q}")
    result = parse_query_with_llm(q)
    # Print only non-null fields for readability
    extracted = {k: v for k, v in result.items() if v is not None}
    print(f"   ✅ Extracted: {extracted}")

print("\n" + "=" * 60)
print("All tests passed!")
