"""Optional live check. Sends only two fictional products, never reads a catalog."""
import contextlib
import io
import sys

from services.infra import llm_service as llm


def main():
    if not llm._client:
        sys.exit("No Groq credential configured")
    llm._client = llm._client.with_options(timeout=20, max_retries=0)
    import groq
    try:
        models = llm._client.models.list()
    except groq.APIStatusError as exc:
        sys.exit(f"Groq rejected the model check (HTTP {exc.status_code})")
    except groq.APIConnectionError:
        sys.exit("Could not connect to Groq")
    if not any(m.id == llm.GROQ_MODEL for m in models.data):
        sys.exit("Configured Groq model unavailable")
    query = "HP laptops under 50000"
    products = [dict(name=name, brand="HP", category="laptop", product_id=str(i),
                     price=price, rating=4, specs={"ram": ram})
                for i, (name, price, ram) in enumerate([("HP Sample A", 30000, "8GB"),
                                                        ("HP Sample B", 45000, "16GB")])]
    # Keep provider error messages and account details out of the test report.
    with contextlib.redirect_stdout(io.StringIO()):
        parsed = llm.parse_query_with_llm(query)
        if parsed.get("max_price") != 50000 or str(parsed.get("brand")).lower() != "hp":
            sys.exit("Live parsing failed or returned unexpected filters")
        explanations = llm.generate_bulk_explanations(query, products)
        comparison = llm.generate_comparison_summary(products)
    names = {p["name"] for p in products}
    checks = {"filters": True,
              "explanations": all(isinstance(explanations.get(str(i)), str) and
                                  explanations[str(i)].strip() for i in range(2)),
              "comparison": all(comparison.get(k) in names for k in ("best_value", "best_performance"))
                            and bool(comparison.get("verdict"))}
    print(checks)
    if not all(checks.values()):
        sys.exit(1)


if __name__ == "__main__":
    main()
