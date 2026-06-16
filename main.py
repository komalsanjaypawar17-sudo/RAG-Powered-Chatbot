import os
import shutil
from typing import List, Optional
from pathlib import Path
from pydantic import BaseModel
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from core import config
from service.rag_service import LegalRAGService
from service.evaluation import RAGEvaluator

app = FastAPI(
    title="Enterprise Legal RAG Chatbot",
    description="Production-grade RAG chatbot with clause-level citations, parent-child chunking, and tenant isolation.",
    version="1.0.0"
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize global RAG service
rag_service = LegalRAGService()

# Request schemas
class QueryRequest(BaseModel):
    query: str
    connection_id: str
    user_roles: List[str]

# API Endpoints
@app.post("/api/ingest")
async def ingest_file(
    file: UploadFile = File(...),
    connection_id: str = Form(...),
    permissions: str = Form("OWNER,READ")
):
    """
    Ingests a contract file (PDF, DOCX, MD, TXT) under a specific connection_id.
    """
    temp_dir = Path("data/uploads")
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    file_path = temp_dir / file.filename
    try:
        # Save file locally
        with file_path.open("wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
            
        # Parse comma-separated permissions
        perm_list = [p.strip() for p in permissions.split(",") if p.strip()]
        
        # Ingest document
        result = rag_service.ingest_document(
            file_path=str(file_path),
            connection_id=connection_id,
            permissions=perm_list
        )
        return {"status": "success", "message": f"Successfully ingested {file.filename}", "details": result}
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Ingestion failed: {str(e)}")
    finally:
        # Keep clean, but leave uploads folder
        pass

@app.post("/api/query")
async def query_contract(request: QueryRequest):
    """
    Queries the RAG chatbot with a legal question, enforcing tenant boundaries and permissions.
    """
    try:
        response = rag_service.query_contract(
            query=request.query,
            connection_id=request.connection_id,
            user_roles=request.user_roles
        )
        return response
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Query processing failed: {str(e)}")

@app.get("/api/contracts")
async def list_contracts(connection_id: str):
    """
    Lists all ingested documents for a specific connection_id.
    """
    try:
        contracts = rag_service.vector_store.get_all_contracts(connection_id)
        return {"connection_id": connection_id, "contracts": contracts}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/evaluate")
async def run_evaluation():
    """
    Runs the 100-question golden test set and returns performance metrics.
    """
    try:
        evaluator = RAGEvaluator()
        evaluator.prepare_data()
        metrics = evaluator.run_evaluation()
        return metrics
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Evaluation failed: {str(e)}")

# Serve frontend HTML
@app.get("/")
async def read_index():
    index_path = Path(config.STATIC_DIR) / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend HTML file not found.")
    return FileResponse(index_path)

# Mount static folder
app.mount("/static", StaticFiles(directory=str(config.STATIC_DIR)), name="static")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
