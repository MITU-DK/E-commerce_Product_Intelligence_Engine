"""Combine the three Flipkart exports into an upload file without changing the active catalog."""
import argparse
import csv
import json
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SOURCES = {"laptops": "laptop", "mobile_data": "phone", "earphones": "headphone"}


def combine(folder):
    products = {}
    total = 0
    for file, category in SOURCES.items():
        with (folder / f"flipkart_{file}.csv").open(encoding="utf-8-sig", newline="") as stream:
            for line, row in enumerate(csv.DictReader(stream), 2):
                total += 1
                url = row.pop("Product URL", None) or row.get("Product Link")
                pid = parse_qs(urlsplit(url or "").query).get("pid", [""])[0]
                if not pid:
                    raise ValueError(f"Missing product ID in {file} line {line}")
                key = "flipkart:" + pid
                # These exports use sortable YYYY-MM-DD HH:MM:SS timestamps.
                if key not in products or row["Timestamp"] >= products[key]["Timestamp"]:
                    products[key] = dict(row, id=key, category=category, **{"Product Link": url})
    return total, list(products.values())


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("folder", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    count, rows = combine(args.folder)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(rows, out, ensure_ascii=False)
    print(f"{count} observations, {len(rows)} unique product IDs")
