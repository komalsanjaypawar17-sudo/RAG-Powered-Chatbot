import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file
load_dotenv()

# Base paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"

# Create directories if they do not exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
STATIC_DIR.mkdir(parents=True, exist_ok=True)
(STATIC_DIR / "css").mkdir(parents=True, exist_ok=True)
(STATIC_DIR / "js").mkdir(parents=True, exist_ok=True)
(DATA_DIR / "sample_contracts").mkdir(parents=True, exist_ok=True)

# Configuration values
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
COHERE_API_KEY = os.getenv("COHERE_API_KEY", "")

DB_PATH = BASE_DIR / os.getenv("DB_PATH", "data/legal_rag.db")
FAISS_INDEX_PATH = BASE_DIR / os.getenv("FAISS_INDEX_PATH", "data/faiss_index")

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "local")
RERANK_MODEL = os.getenv("RERANK_MODEL", "local")
LLM_MODEL = os.getenv("LLM_MODEL", "gpt-4o-mini")

# Database configuration helper
os.environ["TOKENIZERS_PARALLELISM"] = "false"
