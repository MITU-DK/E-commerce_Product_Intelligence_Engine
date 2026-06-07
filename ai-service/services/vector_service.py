import json
import os
import uuid
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct, Filter, FieldCondition, MatchValue, MatchText, Range
from config import CATALOG_PATH, QDRANT_HOST, QDRANT_PORT, COLLECTION_NAME, EMBEDDING_MODEL_NAME, VECTOR_SIZE

#indexing pipeline" of RAG

#SentenceTransformer and Qdrant database logic
# It reads the processed product catalog, generates vector embeddings for each product using the SentenceTransformer model, 
# and upserts these vectors along with their metadata into a specified collection in the Qdrant vector database.
# It ensures the collection exists and returns statistics about the number of vectors indexed and the target collection name.

# Load models and clients as singletons
embedding_model = SentenceTransformer(EMBEDDING_MODEL_NAME)
qdrant = QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT) #Connect Qdrant

def build_product_text(product: dict) -> str: # It constructs a single text string from product data that the embedding model can understand
    specs = product.get("specs", {})
    
    text = f"Product: {product.get('name', '')}\n"
    text += f"Brand: {product.get('brand', '')} | Category: {product.get('category', '')} | Price: {product.get('price', '')}\n"
    
    spec_parts = []
    if specs.get("battery life"):
        spec_parts.append(f"Battery: {specs['battery life']}")
    if specs.get("ram"):
        spec_parts.append(f"RAM: {specs['ram']}")
    if specs.get("storage"):
        spec_parts.append(f"Storage: {specs['storage']}")
    if specs.get("weight"):
        spec_parts.append(f"Weight: {specs['weight']}")

    if spec_parts:
        text += " | ".join(spec_parts) + "\n"
    
    if product.get("description"):
        text += f"Description: {product['description']}"
    
    return text.strip()

def process_and_upsert_embeddings():
    if not os.path.exists(CATALOG_PATH):
        raise ValueError("No catalog found. Please upload a catalog first via /ingest.")

    with open(CATALOG_PATH, "r", encoding="utf-8") as f:
        products = json.load(f)

    if not products:
        raise ValueError("Catalog is empty. Upload products first.")

    existing_collections = [c.name for c in qdrant.get_collections().collections]
    if COLLECTION_NAME not in existing_collections:
        qdrant.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )

    texts = [build_product_text(p) for p in products]
    vectors = embedding_model.encode(texts, show_progress_bar=False) #One vector per product.

    points = []
    for i, product in enumerate(products):  #index,product
        # Create a consistent UUID based on the original product ID or its name & brand
        # This prevents duplicates if the same product is uploaded twice
        original_id = product.get("specs", {}).get("id", product["name"] + product["brand"])
        consistent_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, str(original_id)))

        points.append(
            PointStruct(
                id=consistent_uuid,
                vector=vectors[i].tolist(),
                payload={
                    "product_id": consistent_uuid,
                    "name": product["name"],
                    "brand": product["brand"],
                    "category": product["category"],
                    "price": product["price"],
                    "description": product["description"],
                    "rating": product["rating"],
                    "specs": product["specs"],
                }
            )
        )

    qdrant.upsert(collection_name=COLLECTION_NAME, points=points)

    return {
        "status": "success",
        "indexed": len(points),
        "collection": COLLECTION_NAME,
    }


def search_products(query: str, filters: dict = None, top_k: int = 5) -> list:
    """
    Hybrid Search (Phase 6).
    1. Embed the user's natural language query.
    2. Build a Qdrant Filter object from the provided filters dict.
    3. Run a hybrid search (semantic + metadata filtering) in Qdrant.
    4. Return the top_k results.
    """
    # Embed the query into a vector
    query_vector = embedding_model.encode(query).tolist()

    # Build the Qdrant Filter based on the parsed metadata filters
    qdrant_filter = None
    if filters:
        must_conditions = []
        
        # Direct string matches
        if filters.get("category"):
            must_conditions.append(FieldCondition(key="category", match=MatchValue(value=filters["category"])))
        if filters.get("brand"):
            must_conditions.append(FieldCondition(key="brand", match=MatchValue(value=filters["brand"])))
            
        # Numeric ranges
        if filters.get("min_price") is not None or filters.get("max_price") is not None:
            price_range = Range()
            if filters.get("min_price") is not None:
                price_range.gte = filters["min_price"]
            if filters.get("max_price") is not None:
                price_range.lte = filters["max_price"]
            must_conditions.append(FieldCondition(key="price", range=price_range))
            
        if filters.get("min_rating") is not None:
            must_conditions.append(FieldCondition(key="rating", range=Range(gte=filters["min_rating"])))
            
        # Nested spec matches (using MatchText for partial matches if needed, but MatchValue is fine for normalized data)
        # We'll use MatchText to be slightly more forgiving
        if filters.get("ram"):
            must_conditions.append(FieldCondition(key="specs.ram", match=MatchText(text=filters["ram"])))
        if filters.get("storage"):
            must_conditions.append(FieldCondition(key="specs.storage", match=MatchText(text=filters["storage"])))
        if filters.get("weight"):
            must_conditions.append(FieldCondition(key="specs.weight", match=MatchText(text=filters["weight"])))
        if filters.get("battery"):
            must_conditions.append(FieldCondition(key="specs.battery life", match=MatchText(text=filters["battery"])))

        if must_conditions:
            qdrant_filter = Filter(must=must_conditions)

    # Run the similarity search against the Qdrant collection with the filter
    search_results = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,   
        query_filter=qdrant_filter,
        limit=top_k,          
        with_payload=True,    
    ).points

    # Fallback: If strict filtering yielded 0 results, retry with pure semantic search
    if len(search_results) == 0 and qdrant_filter is not None:
        print("[vector_service] Strict filter yielded 0 results. Falling back to pure semantic search.")
        search_results = qdrant.query_points(
            collection_name=COLLECTION_NAME,
            query=query_vector,   
            query_filter=None,  # Drop the restrictive filters
            limit=top_k,          
            with_payload=True,    
        ).points

    # Shape each result into a clean product dict the frontend understands
    products = []
    for hit in search_results:
        product = hit.payload
        product["score"] = round(hit.score, 4)  
        products.append(product)

    return products
