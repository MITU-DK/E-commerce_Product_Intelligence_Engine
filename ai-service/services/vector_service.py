import json
import os
import uuid
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct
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
        points.append(
            PointStruct(
                id=str(uuid.uuid4()),
                vector=vectors[i].tolist(),
                payload={
                    "product_id": product["id"],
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


def search_products(query: str, top_k: int = 5) -> list:
    """
    Semantic Search.
    1. Embed the user's natural language query, using the same model used at index time.
    2. Run a cosine similarity search in Qdrant.
    3. Return the top_k results as a list of product Dicts with scores.
    """
    # Embed the query into a vector — same model as used during ingestion
    query_vector = embedding_model.encode(query).tolist()

    # Run the similarity search against the Qdrant collection
    search_results = qdrant.query_points(
        collection_name=COLLECTION_NAME,
        query=query_vector,   # The Qdrant parameter was renamed from 'query_vector' to 'query'
        limit=top_k,          # how many results to return
        with_payload=True,    # include the product metadata in results
    ).points

    # Shape each result into a clean product dict the frontend understands
    products = []
    for hit in search_results:
        product = hit.payload  # the metadata stored at embed time
        product["score"] = round(hit.score, 4)  # cosine similarity score (0-1), Keep 4 digits after the decimal point
        products.append(product)

    return products
