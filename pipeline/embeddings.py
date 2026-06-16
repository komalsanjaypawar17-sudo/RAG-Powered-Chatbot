import logging
from typing import List
from core import config

logger = logging.getLogger("embeddings")

class EmbeddingGenerator:
    _local_model = None

    def __init__(self):
        self.model_type = config.EMBEDDING_MODEL
        self.api_key = config.OPENAI_API_KEY
        
        # Determine fallback to local if OpenAI is requested but key is missing
        if self.model_type != "local" and not self.api_key:
            logger.warning("OPENAI_API_KEY not found! Falling back to local SentenceTransformers.")
            self.model_type = "local"
            
        if self.model_type == "local":
            self._load_local_model()
            
    def _load_local_model(self):
        if EmbeddingGenerator._local_model is None:
            logger.info("Loading local embedding model: sentence-transformers/all-MiniLM-L6-v2...")
            from sentence_transformers import SentenceTransformer
            EmbeddingGenerator._local_model = SentenceTransformer("all-MiniLM-L6-v2")
            logger.info("Local embedding model loaded successfully.")

    def get_embedding_dimension(self) -> int:
        if self.model_type == "local":
            return 384  # Dimension of all-MiniLM-L6-v2
        else:
            return 1536  # Dimension of text-embedding-3-small

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """
        Embeds a list of text strings.
        """
        if not texts:
            return []
            
        if self.model_type == "local":
            embeddings = EmbeddingGenerator._local_model.encode(texts)
            # Convert numpy array to list of floats
            return [emb.tolist() for emb in embeddings]
        else:
            from openai import OpenAI
            client = OpenAI(api_key=self.api_key)
            try:
                response = client.embeddings.create(
                    input=texts,
                    model=config.EMBEDDING_MODEL if config.EMBEDDING_MODEL != "local" else "text-embedding-3-small"
                )
                return [data.embedding for data in response.data]
            except Exception as e:
                logger.error(f"OpenAI embedding failed: {e}. Falling back to local embedding.")
                self.model_type = "local"
                self._load_local_model()
                return self.embed_documents(texts)

    def embed_query(self, text: str) -> List[float]:
        """
        Embeds a single query string.
        """
        embeddings = self.embed_documents([text])
        return embeddings[0] if embeddings else []
