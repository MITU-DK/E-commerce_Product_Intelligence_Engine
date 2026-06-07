import os
from dotenv import load_dotenv

# Load .env from the ai-service directory (same folder as this file)
load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), ".env"))

# Base Directories
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) #parent directory of the parent folder i.e. the root directory of the project
DATASET_DIR = os.path.join(BASE_DIR, "datasets") #dataset directory path
CATALOG_PATH = os.path.join(DATASET_DIR, "current_catalog.json") #catalog file path

# Vector DB Settings
QDRANT_HOST = "localhost" 
QDRANT_PORT = 6333
COLLECTION_NAME = "products"

# Model Settings
EMBEDDING_MODEL_NAME = "all-MiniLM-L6-v2"
VECTOR_SIZE = 384

# Groq LLM Settings
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
