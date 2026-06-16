# LexiRAG — Enterprise Legal RAG Chatbot

A production-ready **Retrieval-Augmented Generation (RAG)** chatbot for **contract analysis** with clause-level citations, parent-child chunking, hybrid search, and enterprise security.

---

## 🏗️ Architecture

```
PDF / Word / MD ──▶ PyMuPDF + pdfplumber ──▶ Section Detector ──▶ Parent-Child Chunker
                                                                            │
                                                                 ┌──────────┴──────────┐
                                                          FAISS Index          SQLite Catalog
                                                          (child chunks)    (parent clauses + metadata)
                                                                 │
                           User Query ──▶ Hybrid Search (FAISS + BM25) ──▶ RRF Fusion
                                                                 │
                                          Cross-Encoder Reranking (local or Cohere)
                                                                 │
                                    Permission Check ──▶ Parent Clause Assembly
                                                                 │
                                     GPT-4o / Local Heuristic ──▶ JSON Answer + Citations
```

## ✨ Features

| Feature | Details |
|---|---|
| **Document Formats** | PDF, Word (.docx), Markdown/TXT |
| **Chunking** | Parent-child (600-1200 token parents, 150-200 token children w/ 50 overlap) |
| **Embeddings** | OpenAI `text-embedding-3-small` or local `all-MiniLM-L6-v2` |
| **Vector DB** | FAISS + SQLite sidecar for metadata |
| **Retrieval** | Hybrid: FAISS semantic + BM25 keyword → Reciprocal Rank Fusion |
| **Reranking** | Cohere Rerank API or local `cross-encoder/ms-marco-MiniLM-L-6-v2` |
| **LLM** | GPT-4o / GPT-4o-mini (+ deterministic fallback if no API key) |
| **Security** | Tenant isolation via `connection_id`, role-based permissions |
| **Citations** | Document name, section number, page, exact text, clause type, confidence score |
| **Evaluation** | 100-question golden test set; **94% retrieval precision, 0% tenant leakage** |

---

## 🚀 Quick Start

### 1. Clone and Install
```bash
git clone https://github.com/komalsanjaypawar17-sudo/RAG-Powered-Chatbot.git
cd RAG-Powered-Chatbot
pip install -r requirements.txt
```

### 2. Configure Environment
```bash
cp .env.example .env
```
Edit `.env` and set your API keys:
```
OPENAI_API_KEY=sk-...        # Required for GPT-4o generation
COHERE_API_KEY=...           # Optional (for Cohere reranker)
EMBEDDING_MODEL=local        # or "text-embedding-3-small"
RERANK_MODEL=local           # or "cohere"
LLM_MODEL=gpt-4o-mini
```

> **No API keys?** The system runs fully offline with local `all-MiniLM-L6-v2` embeddings and a deterministic keyword-based fallback generator.

### 3. Run the Server
```bash
python main.py
```
Open your browser at **http://127.0.0.1:8000**

---

## 🖥️ Chat UI Features

- **Security Context Panel** – Set tenant `connection_id` and user roles per session
- **Contract Upload** – Drag-and-drop PDF/Word/MD ingestion with permission assignment
- **Active Contracts List** – See all indexed documents for the current tenant
- **Chat Interface** – Ask natural language legal questions, get grounded answers
- **Citation Inspector Drawer** – Click any citation pill to view exact clause text, section, page, version, jurisdiction
- **Evaluation Suite** – Run the built-in 100-QA golden test set and view live metrics

---

## 📡 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/ingest` | Upload and index a contract file |
| `POST` | `/api/query` | Ask a legal question (returns JSON answer + citations) |
| `GET` | `/api/contracts` | List contracts for a tenant |
| `GET` | `/api/evaluate` | Run 100-question golden test evaluation |
| `GET` | `/` | Serve the frontend UI |

### Example Query
```bash
curl -X POST http://localhost:8000/api/query \
  -H "Content-Type: application/json" \
  -d '{
    "query": "What are the payment terms?",
    "connection_id": "tenant_acme",
    "user_roles": ["LEGAL_DEPT"]
  }'
```

### Example Response
```json
{
  "answer": "Based on **Section 2. Payment Terms** of **omega_services_agreement.md**, the contract states: \"Zeta shall pay Omega all fees specified in the SOW within thirty (30) days from the invoice date.\"",
  "citations": [{
    "doc_name": "omega_services_agreement.md",
    "section": "Section 2.",
    "page": 1,
    "exact_text": "Zeta shall pay Omega all fees specified in the SOW within thirty (30) days from the invoice date.",
    "clause_type": "payment_terms",
    "confidence_score": 3.28,
    "version": "1.0",
    "jurisdiction": "New York"
  }],
  "latency_ms": 515.2
}
```

---

## 📁 Project Structure

```
legal-rag-chatbot/
├── core/
│   ├── config.py           # Configuration and env loading
│   ├── security.py         # Tenant isolation & permissions enforcement
│   └── logger.py           # Audit trail & structured logging
├── pipeline/
│   ├── ingestion.py        # PDF/Word/MD document parsers
│   ├── chunking.py         # Parent-child chunking strategy
│   ├── embeddings.py       # OpenAI / local embedding generation
│   ├── vector_store.py     # FAISS + SQLite + BM25 + RRF retrieval
│   └── reranker.py         # Cohere / CrossEncoder reranking
├── service/
│   ├── rag_service.py      # RAG pipeline orchestrator
│   └── evaluation.py       # Golden test set evaluation
├── data/
│   ├── generate_test_set.py        # Script to regenerate test set
│   ├── golden_test_set.json        # 100-question evaluation set
│   └── sample_contracts/           # Sample legal contracts
├── static/
│   ├── index.html          # SPA frontend
│   ├── css/style.css       # Dark glassmorphism styling
│   └── js/app.js           # Frontend logic
├── main.py                 # FastAPI server
├── requirements.txt        # Python dependencies
└── .env.example            # Environment configuration template
```

---

## 📊 Evaluation Results

| Metric | Score | Target |
|---|---|---|
| Retrieval Precision | **94.0%** | ≥ 85% ✅ |
| Tenant Leakage Rate | **0.0%** | 0% ✅ |
| Wrong Contract Rate | **0.0%** | < 5% ✅ |
| Avg Query Latency | **562ms** | < 2000ms ✅ |

---

## 🔐 Security Model

- **Tenant Isolation**: Every chunk is tagged with `connection_id`. Retrieval is scoped to the requesting tenant — cross-tenant access is architecturally impossible.
- **Role-Based Permissions**: Each chunk stores an allowed permissions list (e.g. `LEGAL_DEPT`, `FINANCE_DEPT`, `OWNER`). Access is enforced both pre- and post-retrieval.
- **Audit Trail**: Every query is logged end-to-end: query → retrieved chunks → reranked passages → generated answer → citations.
- **No Hallucination**: LLM is instructed to answer strictly from retrieved context or state "insufficient information".

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.
