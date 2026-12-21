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
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
VECTOR_SIZE = 384

# Groq LLM Settings
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")

CATALOG_DATABASE_URL = os.getenv("CATALOG_DATABASE_URL", "")
