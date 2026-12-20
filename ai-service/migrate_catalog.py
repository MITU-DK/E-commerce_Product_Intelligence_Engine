"""Backfill legacy metadata without overwriting a newer upload."""
from config import CATALOG_PATH, CATALOG_DATABASE_URL
from services.catalog_store import load_catalog, stage_catalog
from services.ranking import catalog_metadata, digest
from services.vector_service import process_and_upsert_embeddings


def migrate():
    if CATALOG_DATABASE_URL:
        raise ValueError("Use catalog_admin.py import-file for PostgreSQL.")
    products = load_catalog(CATALOG_PATH, None)
    original = digest(products)
    for product in products:
        product["brand"], product["category"] = catalog_metadata(
            product["name"], product.get("brand") or "", product.get("category") or ""
        )
    revision = stage_catalog(CATALOG_PATH, products, expected_revision=original)
    return process_and_upsert_embeddings(revision)


if __name__ == "__main__":
    print(migrate())
