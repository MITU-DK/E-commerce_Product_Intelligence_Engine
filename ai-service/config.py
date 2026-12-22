import os
from dotenv import load_dotenv

# Load .env from the ai-service directory (same folder as this file)
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

# Vector DB Settings
QDRANT_HOST = os.getenv("QDRANT_HOST", "localhost")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", "6333"))
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "products")

# Model Settings
# A name or a local folder. Changing either model changes scores, and a new encoder rebuilds the vector index.
# gte-small fine-tuned on shopping queries (tools/kaggle/embedders.py), pinned to the evaluated weights.
TUNED_ENCODER = "Mitu-kumar/facet-gte-small-esci"
TUNED_REVISION = "fad51d3e7aa27895c2acf2a52d905c397fee8d76"
EMBEDDING_MODEL_NAME = os.getenv("EMBEDDING_MODEL", TUNED_ENCODER)
RERANKER_MODEL_NAME = os.getenv("RERANKER_MODEL", "cross-encoder/ms-marco-MiniLM-L-6-v2")
VECTOR_SIZE = 384

# Groq LLM Settings
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")

CATALOG_DATABASE_URL = os.getenv("CATALOG_DATABASE_URL", "")
