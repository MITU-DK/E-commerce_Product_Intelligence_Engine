import json
from services.vector_service import search_products

# Test 1: Laptops under 50000
filters_1 = {"category": "laptop", "max_price": 50000}
print("Test 1: Laptops under 50000")
results_1 = search_products("lightweight laptops", filters=filters_1, top_k=2)
for r in results_1:
    print(f" - {r['name']} | {r['category']} | ₹{r['price']} | Score: {r['score']}")

# Test 2: Apple Phones
filters_2 = {"category": "phone", "brand": "Apple"}
print("\nTest 2: Apple Phones")
results_2 = search_products("smartphones", filters=filters_2, top_k=2)
for r in results_2:
    print(f" - {r['name']} | {r['category']} | {r['brand']} | Score: {r['score']}")
