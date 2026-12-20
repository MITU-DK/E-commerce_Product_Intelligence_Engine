"""Manual smoke test against the configured services. Run with python test_search.py."""
from routers.search import SearchRequest, search


def main():
    result = search(SearchRequest(query="hp i5 laptop under 60000", top_k=3))
    print("Extracted filters", result["filters"])
    print(f"Found {result['count']} matches")
    for position, product in enumerate(result["results"], 1):
        print(position, product["name"], product["price"], product["ai_explanation"])


if __name__ == "__main__":
    main()
