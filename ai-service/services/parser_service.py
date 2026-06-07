import pandas as pd
import json
import os
import io
import uuid
from config import DATASET_DIR, CATALOG_PATH

#Pandas CSV/JSON data ingestion
# It reads either a CSV or JSON file, normalizes column names, cleans data, 
# adds missing fields, and saves the processed product catalog as a JSON file in the datasets directory.
# It also calculates and returns statistics about the ingestion, such as the number of products processed and any invalid rows removed.

def parse_and_save_catalog(filename: str, file_contents: bytes) -> dict:
    if filename.endswith('.csv'):
        df = pd.read_csv(io.BytesIO(file_contents))
    else:
        df = pd.read_json(io.BytesIO(file_contents))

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
        'battery': 'battery life', 'battery_life': 'battery life',
        'memory': 'ram'
    }
    df.rename(columns=column_mapping, inplace=True)

    expected_details = ['name', 'brand', 'category', 'price', 'description', 'rating']
    expected_specs = ['battery life', 'weight', 'ram', 'storage']

    # Add missing columns with None to avoid KeyErrors
    for col in expected_details + expected_specs:
        if col not in df.columns:
            df[col] = None

    initial_count = len(df)

    # Validation: Remove products that don't have the minimum required information.
    df = df.dropna(subset=['name', 'price'])
    valid_count = len(df)
    invalid_rows = initial_count - valid_count

    products = []
    
    for _, row in df.iterrows(): #index not needed so _
        # Clean price if it came in as string (e.g., "$99.99" or "₹45,000")
        raw_price = row['price']

        try:
            if isinstance(raw_price, str):
                cleaned_price = float(''.join(c for c in str(raw_price) if c.isdigit() or c == '.'))
            else:
                cleaned_price = float(raw_price)
        except (ValueError, TypeError):
            cleaned_price = 0.0

        try:
            cleaned_rating = float(row['rating']) if pd.notna(row['rating']) else 4.0
        except (ValueError, TypeError):
            cleaned_rating = 4.0

        product = {
            "id": str(uuid.uuid4()),
            "name": str(row['name']),
            "brand": str(row['brand']) if pd.notna(row['brand']) else "Generic",
            "category": str(row['category']) if pd.notna(row['category']) else "Uncategorized",
            "price": cleaned_price,
            "description": str(row['description']) if pd.notna(row['description']) else "",
            "rating": cleaned_rating,
            "specs": {}
        }
        
        # Populate specs
        for spec in expected_specs:
            if pd.notna(row[spec]):
                product["specs"][spec] = str(row[spec])
                
        # Also grab any other columns not in details/specs
        for col in df.columns:
            if col not in expected_details and col not in expected_specs and pd.notna(row[col]):
                product["specs"][col] = str(row[col])

        products.append(product)

    # Storage
    os.makedirs(DATASET_DIR, exist_ok=True)
    
    with open(CATALOG_PATH, "w", encoding="utf-8") as f:
        json.dump(products, f, indent=2, ensure_ascii=False)  # save in json format.
        # ensure ascii=false means it allows to keeep non english chars like emoji ,ruppess sign

    return {
        "status": "success",
        "count": valid_count,
        "invalid_rows": invalid_rows
    }
