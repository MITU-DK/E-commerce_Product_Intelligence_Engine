import os
from dotenv import load_dotenv, dotenv_values

# Load .env from the ai-service directory (same folder as this file)
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

# Base Directories
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) #parent directory of the parent folder i.e. the root directory of the project
DATASET_DIR = os.path.join(BASE_DIR, "datasets") #dataset directory path
CATALOG_PATH = os.path.join(DATASET_DIR, "current_catalog.json") #catalog file path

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

def local_catalog_url():
    settings = os.path.join(BASE_DIR, "ai-service", ".local", "catalog.env")
    password = dotenv_values(settings).get("POSTGRES_PASSWORD")
    if not password:
        return ""
    return f"postgresql://catalog:{password}@127.0.0.1:5438/catalog"


CATALOG_MODE = os.getenv("CATALOG_MODE", "postgres")
if CATALOG_MODE not in {"file", "postgres"}:
    raise ValueError("Use postgres or file for CATALOG_MODE")
CATALOG_DATABASE_URL = "" if CATALOG_MODE == "file" else (os.getenv("CATALOG_DATABASE_URL") or local_catalog_url())
