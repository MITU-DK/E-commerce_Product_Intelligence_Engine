import json
import io
import math
import re

import pandas as pd

from services.catalog_store import postgres_catalog, stage_catalog
from services.ranking import catalog_metadata, identity
from config import CATALOG_PATH


def text_field(value):
    return str(value).strip() if pd.notna(value) else ""


def parse_catalog(filename: str, file_contents: bytes):
    if filename.lower().endswith('.csv'):
        df = pd.read_csv(io.BytesIO(file_contents), dtype=str, keep_default_na=False)
    else:
        rows = json.loads(file_contents)
        if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
            raise ValueError("Expected a JSON array of product objects")
        df = pd.DataFrame(rows, dtype=object)

    # Normalize column names for consistent mapping
    df.columns = df.columns.str.lower().str.strip()

    # Maps common column variations to standard names
    column_mapping = {
        'product name': 'name', 'product_name': 'name', 'title': 'name',
        'manufacturer': 'brand', 'brand name': 'brand',
        'type': 'category', 'product category': 'category',
        'cost': 'price', 'amount': 'price',
        'desc': 'description', 'details': 'description',
        'stars': 'rating', 'review': 'rating',
        'battery life': 'battery', 'battery_life': 'battery',
        'memory': 'ram'
    }
    df = df.rename(columns=column_mapping)

    if df.columns.duplicated().any():
        raise ValueError("Multiple columns map to the same product field")
    expected_details = ['name', 'brand', 'category', 'price', 'description', 'rating']
    expected_specs = ['battery', 'weight', 'ram', 'storage']

    # Add missing columns with None to avoid KeyErrors
    for col in expected_details + expected_specs:
        if col not in df.columns:
            df[col] = None

    initial_count = len(df)

    # Validation: Remove products that don't have the minimum required information.
    df = df.dropna(subset=['name', 'price'])

    products = []
    seen = {}
    duplicates = 0

    for _, row in df.iterrows():
        # Clean price if it came in as string (e.g., "$99.99" or "₹45,000")
        raw_price = row['price']

        if any(not pd.api.types.is_scalar(row[field]) for field in expected_details + expected_specs):
            continue
        if not isinstance(row["name"], str) or not row["name"].strip():
            continue
        try:
            cleaned_price = float(re.sub(r"^(?:₹|\$|INR|Rs\.?)\s*", "", str(raw_price).strip(), flags=re.I).replace(",", ""))
            if not math.isfinite(cleaned_price) or cleaned_price < 0:
                continue
        except (ValueError, TypeError):
            continue
        try:
            cleaned_rating = float(row["rating"])
            if not 0 <= cleaned_rating <= 5:
                cleaned_rating = None
        except (ValueError, TypeError):
            cleaned_rating = None

        name = row["name"].strip()
        brand, category = catalog_metadata(name, text_field(row["brand"]), text_field(row["category"]))

        product = {
            "name": name,
            "brand": brand,
            "category": category,
            "price": cleaned_price,
            "description": text_field(row["description"]),
            "rating": cleaned_rating,
            "specs": dict(row["specs"]) if isinstance(row.get("specs"), dict) else {}
        }

        # Populate specs
        for spec in expected_specs:
            if pd.api.types.is_scalar(row[spec]) and pd.notna(row[spec]) and str(row[spec]).strip():
                product["specs"][spec] = str(row[spec])

        for col in df.columns:
            if col in expected_details + expected_specs + ["specs"]:
                continue
            value = row[col]
            if col == "reviews" and isinstance(value, list):
                product["specs"][col] = [v for v in value if isinstance(v, str)]
                continue
            if pd.api.types.is_scalar(value) and pd.notna(value) and str(value).strip():
                if col in ("id", "sku", "product_id"):
                    product[col] = str(value).strip()
                else:
                    product["specs"][col] = str(value)

        key = identity(product)
        product["id"] = key
        if key in seen:
            if seen[key] != product:
                raise ValueError("Conflicting entries share a product ID")
            duplicates += 1
            continue
        seen[key] = product
        products.append(product)

    if not products:
        raise ValueError("No valid products with a name and non-negative price")
    return products, {"count": len(products), "duplicates": duplicates,
                      "invalid_rows": initial_count - len(products) - duplicates}


def parse_and_save_catalog(filename: str, file_contents: bytes) -> dict:
    products, report = parse_catalog(filename,file_contents)
    store = postgres_catalog()
    return {
        "status": "success",
        "revision": store.stage(products) if store else stage_catalog(CATALOG_PATH, products),
        **report,
    }
