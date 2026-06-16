import logging
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List

# Setup default logger
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler()
    ]
)

# Custom audit logger
audit_logger = logging.getLogger("audit_trail")

def log_audit_trail(
    query: str,
    connection_id: str,
    user_roles: List[str],
    retrieved_child_chunks: List[Dict[str, Any]],
    fused_chunks: List[Dict[str, Any]],
    reranked_chunks: List[Dict[str, Any]],
    generated_answer: str,
    citations: List[Dict[str, Any]],
    latency_ms: float
):
    """
    Records an end-to-end audit trace of a single query request for enterprise security and lineage verification.
    """
    trace = {
        "timestamp": datetime.utcnow().isoformat(),
        "query": query,
        "tenant_id": connection_id,
        "user_roles": user_roles,
        "retrieved_child_chunks_count": len(retrieved_child_chunks),
        "fused_chunks_count": len(fused_chunks),
        "reranked_chunks_count": len(reranked_chunks),
        "fused_lineage": [
            {
                "id": c.get("id"),
                "doc_name": c.get("doc_name"),
                "section": c.get("section_number"),
                "rrf_score": c.get("rrf_score", 0.0)
            } for c in fused_chunks[:10]
        ],
        "reranked_lineage": [
            {
                "id": c.get("id"),
                "doc_name": c.get("doc_name"),
                "section": c.get("section_number"),
                "score": c.get("rerank_score", 0.0)
            } for c in reranked_chunks
        ],
        "citations": citations,
        "latency_ms": latency_ms
    }
    
    # Log to audit trail in JSON format
    audit_logger.info(f"AUDIT_TRACE: {json.dumps(trace)}")
    
    # Save to a local audit log file
    audit_log_path = Path(__file__).resolve().parent.parent / "data" / "audit_trail.log"
    try:
        with open(audit_log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(trace) + "\n")
    except Exception as e:
        logging.getLogger("logger").error(f"Failed to write audit trail to file: {e}")
