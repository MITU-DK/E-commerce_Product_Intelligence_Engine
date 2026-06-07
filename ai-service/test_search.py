from services.vector_service import search_products

try:
    res = search_products("laptop", 5)
    print("SUCCESS:", res)
except Exception as e:
    print("ERROR:", str(e))
