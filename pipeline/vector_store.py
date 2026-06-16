import os
import sqlite3
import json
import logging
from pathlib import Path
from typing import Dict, Any, List, Tuple
import numpy as np
import faiss
from rank_bm25 import BM25Okapi

from core import config
from core.security import check_permissions, verify_tenant_access
from pipeline.embeddings import EmbeddingGenerator

logger = logging.getLogger("vector_store")

class LegalVectorStore:
    def __init__(self):
        self.db_path = config.DB_PATH
        self.index_path = config.FAISS_INDEX_PATH
        self.embedding_gen = EmbeddingGenerator()
        
        self._init_db()
        self._load_faiss_index()

    def _init_db(self):
        """
        Initializes the SQLite database tables for parents and children metadata.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Table for parent chunks (the legal context/clauses)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS parent_chunks (
                id TEXT PRIMARY KEY,
                text TEXT,
                connection_id TEXT,
                permissions TEXT,
                doc_name TEXT,
                contract_id TEXT,
                section_heading TEXT,
                section_number TEXT,
                page_num INTEGER,
                jurisdiction TEXT,
                version TEXT,
                clause_type TEXT,
                token_count INTEGER,
                updated_at TEXT
            )
        """)
        
        # Table for child chunks (the vector search targets)
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS child_chunks (
                id TEXT PRIMARY KEY,
                parent_id TEXT,
                text TEXT,
                connection_id TEXT,
                permissions TEXT,
                doc_name TEXT,
                contract_id TEXT,
                section_heading TEXT,
                section_number TEXT,
                page_num INTEGER,
                jurisdiction TEXT,
                version TEXT,
                clause_type TEXT,
                token_count INTEGER,
                faiss_id INTEGER,
                FOREIGN KEY (parent_id) REFERENCES parent_chunks (id)
            )
        """)
        
        conn.commit()
        conn.close()

    def _load_faiss_index(self):
        """
        Loads the FAISS index from disk or initializes a new one.
        """
        dim = self.embedding_gen.get_embedding_dimension()
        
        if os.path.exists(self.index_path):
            try:
                self.index = faiss.read_index(str(self.index_path))
                logger.info(f"Loaded existing FAISS index from {self.index_path}. Total vectors: {self.index.ntotal}")
                return
            except Exception as e:
                logger.error(f"Error reading FAISS index: {e}. Recreating.")
                
        # Cosine similarity is computed via Inner Product (IP) on normalized vectors
        self.index = faiss.IndexFlatIP(dim)
        logger.info(f"Initialized new FAISS IndexFlatIP index with dimension {dim}")

    def _save_faiss_index(self):
        """
        Saves the FAISS index to disk.
        """
        faiss.write_index(self.index, str(self.index_path))
        logger.info(f"Saved FAISS index to {self.index_path}. Total vectors: {self.index.ntotal}")

    def add_chunks(self, parent_chunks: List[Dict[str, Any]], child_chunks: List[Dict[str, Any]]):
        """
        Adds parent and child chunks to storage. Generates embeddings for children,
        adds them to FAISS, and writes metadata/texts to SQLite.
        """
        if not child_chunks:
            return

        # 1. Embed child chunks
        child_texts = [c["text"] for c in child_chunks]
        embeddings = self.embedding_gen.embed_documents(child_texts)
        
        # Normalize embeddings for cosine similarity (Inner Product)
        embeddings_norm = []
        for emb in embeddings:
            arr = np.array(emb).astype('float32')
            norm = np.linalg.norm(arr)
            if norm > 0:
                arr = arr / norm
            embeddings_norm.append(arr)
            
        embeddings_arr = np.vstack(embeddings_norm)
        
        # 2. Add to FAISS and track the FAISS row indices
        start_faiss_id = self.index.ntotal
        self.index.add(embeddings_arr)
        self._save_faiss_index()
        
        # 3. Add to SQLite
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Insert parent chunks
        for parent in parent_chunks:
            cursor.execute("""
                INSERT OR REPLACE INTO parent_chunks (
                    id, text, connection_id, permissions, doc_name, contract_id,
                    section_heading, section_number, page_num, jurisdiction,
                    version, clause_type, token_count, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                parent["id"], parent["text"], parent["connection_id"],
                json.dumps(parent["permissions"]), parent["doc_name"], parent["contract_id"],
                parent["section_heading"], parent["section_number"], parent["page_num"],
                parent["jurisdiction"], parent["version"], parent["clause_type"],
                parent["token_count"], parent["updated_at"]
            ))
            
        # Insert child chunks
        for idx, child in enumerate(child_chunks):
            faiss_id = start_faiss_id + idx
            cursor.execute("""
                INSERT OR REPLACE INTO child_chunks (
                    id, parent_id, text, connection_id, permissions, doc_name, contract_id,
                    section_heading, section_number, page_num, jurisdiction,
                    version, clause_type, token_count, faiss_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                child["id"], child["parent_id"], child["text"], child["connection_id"],
                json.dumps(child["permissions"]), child["doc_name"], child["contract_id"],
                child["section_heading"], child["section_number"], child["page_num"],
                child["jurisdiction"], child["version"], child["clause_type"],
                child["token_count"], faiss_id
            ))
            
        conn.commit()
        conn.close()
        logger.info(f"Successfully added {len(parent_chunks)} parent clauses and {len(child_chunks)} child vectors to database.")

    def search(
        self, 
        query: str, 
        connection_id: str, 
        user_roles: List[str], 
        top_k: int = 10
    ) -> List[Dict[str, Any]]:
        """
        Executes hybrid search (FAISS Vector + BM25 Keyword) with strict tenant and permission filtering,
        fuses results via Reciprocal Rank Fusion (RRF), and maps hits to parent clauses.
        """
        # 1. Fetch authorized chunks from SQLite for security pre-check/filtering
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        # Retrieve all child chunks under this connection_id
        cursor.execute("SELECT * FROM child_chunks WHERE connection_id = ?", (connection_id,))
        all_tenant_chunks = [dict(row) for row in cursor.fetchall()]
        conn.close()
        
        if not all_tenant_chunks:
            logger.info(f"No documents found for tenant/connection_id: {connection_id}")
            return []
            
        # Filter by permission
        authorized_chunks = []
        for chunk in all_tenant_chunks:
            perms = json.loads(chunk["permissions"])
            if check_permissions(user_roles, perms):
                authorized_chunks.append(chunk)
                
        if not authorized_chunks:
            logger.info(f"User roles {user_roles} have no permissions for any documents in tenant: {connection_id}")
            return []
            
        authorized_ids = {c["id"] for c in authorized_chunks}
        authorized_faiss_id_map = {c["faiss_id"]: c for c in authorized_chunks}
        
        # 2. Semantic vector search (retrieve up to 100 hits to allow room for post-filtering)
        query_emb = self.embedding_gen.embed_query(query)
        # Normalize
        q_arr = np.array(query_emb).astype('float32')
        q_norm = np.linalg.norm(q_arr)
        if q_norm > 0:
            q_arr = q_arr / q_norm
            
        q_arr = np.expand_dims(q_arr, axis=0)
        
        search_k = min(100, self.index.ntotal)
        semantic_results = []
        if search_k > 0:
            distances, indices = self.index.search(q_arr, search_k)
            
            rank = 1
            for dist, idx in zip(distances[0], indices[0]):
                if idx == -1:
                    continue
                if idx in authorized_faiss_id_map:
                    chunk = authorized_faiss_id_map[idx]
                    semantic_results.append({
                        "chunk": chunk,
                        "score": float(dist),
                        "rank": rank
                    })
                    rank += 1
                    if len(semantic_results) >= 20:
                        break
                        
        # 3. Keyword Search (BM25) on authorized chunks only
        bm25_results = []
        corpus_texts = [c["text"] for c in authorized_chunks]
        tokenized_corpus = [t.lower().split() for t in corpus_texts]
        
        bm25 = BM25Okapi(tokenized_corpus)
        tokenized_query = query.lower().split()
        scores = bm25.get_scores(tokenized_query)
        
        # Sort and take top 20
        top_indices = np.argsort(scores)[::-1][:20]
        rank = 1
        for idx in top_indices:
            if scores[idx] > 0:  # Only matching terms
                bm25_results.append({
                    "chunk": authorized_chunks[idx],
                    "score": float(scores[idx]),
                    "rank": rank
                })
                rank += 1
                
        # 4. Reciprocal Rank Fusion (RRF)
        # Combine both rankings. Standard k=60
        rrf_scores = {}
        k = 60
        
        # Process semantic
        for item in semantic_results:
            chunk_id = item["chunk"]["id"]
            rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + (1.0 / (k + item["rank"]))
            
        # Process BM25
        for item in bm25_results:
            chunk_id = item["chunk"]["id"]
            rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + (1.0 / (k + item["rank"]))
            
        # Sort by RRF score descending
        sorted_rrf = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
        top_rrf_ids = [item[0] for item in sorted_rrf[:40]]
        
        # Re-fetch metadata for top RRF child chunks
        child_lookup = {c["id"]: c for c in authorized_chunks}
        top_children_with_rrf = []
        for cid in top_rrf_ids:
            chunk = child_lookup[cid]
            top_children_with_rrf.append({
                "chunk": chunk,
                "rrf_score": rrf_scores[cid]
            })
            
        return top_children_with_rrf

    def get_parent_chunk(self, parent_id: str) -> Dict[str, Any]:
        """
        Fetches the complete parent chunk text and metadata by parent_id from SQLite.
        """
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM parent_chunks WHERE id = ?", (parent_id,))
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else {}

    def get_all_contracts(self, connection_id: str) -> List[Dict[str, Any]]:
        """
        Lists all distinct contracts ingested for a given connection_id.
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT contract_id, doc_name, version, jurisdiction 
            FROM parent_chunks 
            WHERE connection_id = ?
        """, (connection_id,))
        rows = cursor.fetchall()
        conn.close()
        
        return [
            {
                "contract_id": r[0],
                "doc_name": r[1],
                "version": r[2],
                "jurisdiction": r[3]
            } for r in rows
        ]
