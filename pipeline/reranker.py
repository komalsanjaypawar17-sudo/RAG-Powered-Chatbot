import logging
from typing import Dict, Any, List, Tuple
from core import config

logger = logging.getLogger("reranker")

class LegalReranker:
    _local_model = None

    def __init__(self):
        self.model_type = config.RERANK_MODEL
        self.cohere_key = config.COHERE_API_KEY
        
        # Fallback to local if Cohere is selected but key is missing
        if self.model_type == "cohere" and not self.cohere_key:
            logger.warning("COHERE_API_KEY not found! Falling back to local CrossEncoder reranker.")
            self.model_type = "local"
            
        if self.model_type == "local":
            self._load_local_model()

    def _load_local_model(self):
        if LegalReranker._local_model is None:
            logger.info("Loading local cross-encoder reranker: cross-encoder/ms-marco-MiniLM-L-6-v2...")
            from sentence_transformers import CrossEncoder
            LegalReranker._local_model = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
            logger.info("Local reranker model loaded successfully.")

    def rerank(
        self, 
        query: str, 
        child_with_rrf_list: List[Dict[str, Any]], 
        top_n: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Reranks top results using local cross-encoder or Cohere Rerank API.
        Returns a sorted list of chunks with rerank_score key.
        """
        if not child_with_rrf_list:
            return []
            
        # Standardize inputs
        documents = [item["chunk"]["text"] for item in child_with_rrf_list]
        
        # Limit reranking input to top 25 to control latency
        candidates_to_rerank = child_with_rrf_list[:25]
        docs_to_rerank = [item["chunk"]["text"] for item in candidates_to_rerank]
        
        logger.info(f"Reranking {len(candidates_to_rerank)} candidates using {self.model_type} model...")
        
        if self.model_type == "cohere":
            try:
                import cohere
                co = cohere.Client(self.cohere_key)
                response = co.rerank(
                    model="rerank-english-v3.0",
                    query=query,
                    documents=docs_to_rerank,
                    top_n=top_n
                )
                
                reranked_results = []
                for result in response.results:
                    idx = result.index
                    score = float(result.relevance_score)
                    candidate = candidates_to_rerank[idx]
                    # Update score
                    candidate["rerank_score"] = score
                    reranked_results.append(candidate)
                return reranked_results
            except Exception as e:
                logger.error(f"Cohere Rerank failed: {e}. Falling back to local CrossEncoder.")
                self.model_type = "local"
                self._load_local_model()
                return self.rerank(query, child_with_rrf_list, top_n)
                
        else:  # Local model
            # Format pairs: [query, doc]
            pairs = [[query, doc] for doc in docs_to_rerank]
            scores = LegalReranker._local_model.predict(pairs)
            
            # Match scores back to candidates
            for idx, score in enumerate(scores):
                candidates_to_rerank[idx]["rerank_score"] = float(score)
                
            # Sort by rerank_score descending
            sorted_candidates = sorted(
                candidates_to_rerank, 
                key=lambda x: x.get("rerank_score", -99.0), 
                reverse=True
            )
            return sorted_candidates[:top_n]
class_name = "LegalReranker"
