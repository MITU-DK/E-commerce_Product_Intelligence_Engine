import os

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
