"""Check the running Compose demo without publishing or changing catalog data."""

import json
import sys
from urllib.request import Request, urlopen

base = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080").rstrip("/")


def api(path, body=None):
    data = None if body is None else json.dumps(body).encode()
    request = Request(base + "/api/" + path, data, {"Content-Type": "application/json", "X-Facet": "1"})
    with urlopen(request, timeout=90) as response:
        return json.load(response)


def check_security_headers():
    with urlopen(Request(base + "/", headers={"X-Facet": "1"}), timeout=30) as response:
        headers = response.headers
    assert "frame-ancestors 'none'" in headers["Content-Security-Policy"], "Missing CSP"
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["X-Frame-Options"] == "DENY"
    with urlopen(Request(base + "/api/catalog/overview", headers={"X-Facet": "1"}), timeout=30) as response:
        assert "X-Powered-By" not in response.headers, "Gateway discloses its framework"
        assert len(response.headers["X-Request-Id"]) >= 8, "Gateway did not assign a request ID"
    with urlopen(base + "/ready", timeout=30) as response:
        assert json.load(response)["status"] == "ready", "A published catalog should report ready"


def main():
    check_security_headers()
    catalog = api("catalog/overview")
    assert catalog["demo"] and catalog["count"] == 18, "Run against a fresh Facet demo"
    assert len(api("catalog/overview?offset=12")["preview"]) == 6
    assert api("suggest?q=lap")["items"][0].lower().startswith("lap")
    assert api("search", {"query": "५०००० से कम लैपटॉप", "selection": {"ram": "16GB"}})["eligible"] == 3
    assert (
        api("search", {"query": "laptop 50 hazar se kam", "selection": {"brand": "HP"}})["eligible"] == 1
    )
    query = {"query": "Laptops under ₹50,000"}
    matches = api("search", query)
    locked = api("decisions", matches["scenario"])
    assert locked["exact"] == locked["feasible"] == 4
    assert locked["version"] == catalog["version"]
    blocked = api("search", {"query": "OLED laptop under 50000", "selection": {}})["scenario"]
    assert not api("decisions", blocked)["options"]
    blocked["goals"]["price"]["locked"] = False
    move = api("decisions", blocked)["relaxations"][0]
    blocked["goals"].update(move["edits"])
    assert api("decisions", blocked)["exact"] == move["matches"] == 1
    rows = matches["results"]
    assert matches["version"] == catalog["version"]
    assert len(rows) == 4 and all(p["price"] < 50000 and p["category"] == "laptop" for p in rows)
    assert api("search", query)["cache_hit"]
    trace = api("search/debug", dict(query, rerank=True))
    assert trace["eligible"] == 4 and len(trace["ranks"]["reranked"]) == 4
    learned = api("search/debug", dict(query, lambdamart=True))
    assert learned["lambdamart"] and len(learned["ranks"]["reranked"]) == 4
    assert api("compare", {"products": rows[:2]})["summary"]["verdict"]
    related = api(
        "recommendations", dict(query, product_id=rows[0]["product_id"], version=matches["version"])
    )
    assert related["results"]
    api("search/stats")
    with urlopen(base + "/debug", timeout=10) as page:
        assert b'id="root"' in page.read()
    print("Demo passed: browse, search, cache, rerank, compare, alternatives, analytics and SPA routing")


if __name__ == "__main__":
    main()
