"""Build an upload from two historical INR sources. No network or database writes."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlparse

from services.catalog.parser_service import parse_catalog
from services.search.ranking import digest, normalize

SOURCE = "https://github.com/krrishrana962-DATA/Smartprix-Laptop-Dataset---Data-Cleaning/tree/bfa9afa57316a4cd1ca191252312c4c48c74cd7d"
CHECKSUM = "e0158ec28cf19abf7879c81a8a974ea3c3d876a04594aee2a60d1aed47116619"


def laptops(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != CHECKSUM:
        raise ValueError("Expected Cleaned.csv from " + SOURCE)
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for r in csv.DictReader(stream):
            name = " ".join(r["product_name"].split())
            if not name or not r["price"].isdigit() or int(r["price"]) <= 0:
                continue
            specs = {
                "source": "Smartprix",
                "ram": r["ram_memory"],
                "storage": r["internal_memory"],
                "weight": r["weight"].replace("\u2009", " "),
                "resolution": r["resolution"],
                "screen": r["screen_size"],
                "spec_score": r["spec_score"],
                "battery": r["battery"],
                "os": r["os"],
                "warranty": r["warranty"],
            }
            specs = {k: v for k, v in specs.items() if v}
            stable = [
                name,
                specs.get("ram"),
                specs.get("storage"),
                r["graphics_card"],
                r["processor_speed"],
                r["resolution"],
            ]
            yield dict(
                id="smartprix:" + digest(stable)[:24],
                name=name,
                brand=name.split()[0],
                category="laptop",
                price=int(r["price"]),
                rating=r["user_rating"],
                specs=specs,
            )


def marketplace(mixed, smartprix):
    rows, _ = parse_catalog(mixed.name, mixed.read_bytes())
    for p in rows:
        specs = p["specs"]
        specs["source"] = "Flipkart"
        features = specs.get("key features", "")
        for name, pattern in [("battery", r"\b\d+\s*mAh\b"), ("storage", r"\b\d+\s*[GT]B(?=\s*ROM)")]:
            if m := re.search(pattern, features, re.I):
                specs.setdefault(name, m[0])
        for key in ("image url", "product link"):
            url = urlparse(specs.get(key, ""))
            if url.scheme != "https" or url.hostname not in (
                "www.flipkart.com",
                "rukminim2.flixcart.com",
                "rukminim1.flixcart.com",
            ):
                specs.pop(key, None)
    combined = {p["id"]: p for p in rows}
    for p in laptops(smartprix):
        if p["id"] not in combined or p["price"] < combined[p["id"]]["price"]:
            combined[p["id"]] = p
    data = json.dumps(list(combined.values()), ensure_ascii=False).encode()
    valid, _ = parse_catalog("market.json", data)
    return [normalize(p) for p in valid]


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("mixed", "smartprix", "target"):
        cli.add_argument(key, type=Path)
    args = cli.parse_args()
    rows = marketplace(args.mixed, args.smartprix)
    for p in rows:
        p.pop("product_id", None)
    with args.target.open("x", encoding="utf-8") as f:
        json.dump(rows, f, ensure_ascii=False)
    print(f"{len(rows)} priced offers, {sum('image url' in p['specs'] for p in rows)} image references")
