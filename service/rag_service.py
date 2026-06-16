import time
import json
import re
import logging
from pathlib import Path
from typing import Dict, Any, List, Tuple

from core import config
from core.security import filter_authorized_chunks, check_permissions
from core.logger import log_audit_trail
from pipeline.ingestion import DocumentParser
from pipeline.chunking import ChunkingStrategy
from pipeline.vector_store import LegalVectorStore
from pipeline.reranker import LegalReranker

logger = logging.getLogger("rag_service")

class LegalRAGService:
    def __init__(self):
        self.vector_store = LegalVectorStore()
        self.reranker = LegalReranker()

    def ingest_document(self, file_path: str, connection_id: str, permissions: List[str] = None) -> Dict[str, Any]:
        """
        Parses, chunks, embeds, and stores a document in the vector store and metadata catalog.
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {file_path}")
            
        suffix = path.suffix.lower()
        logger.info(f"Ingesting document: {file_path} for connection_id: {connection_id}")
        
        # 1. Parse document
        if suffix == ".pdf":
            paragraphs, metadata = DocumentParser.parse_pdf(path)
        elif suffix in [".docx", ".doc"]:
            paragraphs, metadata = DocumentParser.parse_docx(path)
        elif suffix in [".md", ".markdown", ".txt"]:
            paragraphs, metadata = DocumentParser.parse_markdown(path)
        else:
            raise ValueError(f"Unsupported document format: {suffix}")
            
        # 2. Chunking
        chunker = ChunkingStrategy(connection_id=connection_id, permissions=permissions)
        parent_chunks, child_chunks = chunker.create_parent_child_chunks(paragraphs, metadata)
        
        # 3. Add to vector store and SQLite
        self.vector_store.add_chunks(parent_chunks, child_chunks)
        
        return {
            "doc_name": metadata["doc_name"],
            "contract_id": metadata["contract_id"],
            "parent_clauses_count": len(parent_chunks),
            "child_chunks_count": len(child_chunks),
            "metadata": metadata
        }

    def query_contract(
        self, 
        query: str, 
        connection_id: str, 
        user_roles: List[str]
    ) -> Dict[str, Any]:
        """
        Full RAG pipeline:
        1. Retrieval: Hybrid Search (FAISS + BM25)
        2. Fusion: Reciprocal Rank Fusion
        3. Reranking: Cross-Encoder or Cohere Rerank
        4. Security Enforcement: Post-retrieval authorization checking
        5. Context Aggregation: Resolve to parent clauses
        6. Generation: Grounded LLM answering with clause citations
        7. Audit Tracing: Lineage recording
        """
        start_time = time.time()
        logger.info(f"Received query: '{query}' for tenant: {connection_id} with roles: {user_roles}")
        
        # 1 & 2. Retrieval & Fusion
        fused_child_results = self.vector_store.search(query, connection_id, user_roles, top_k=20)
        
        if not fused_child_results:
            logger.info("No relevant chunks found in search.")
            response = self._empty_response("No relevant contract sections were found matching your query or permissions.")
            latency = (time.time() - start_time) * 1000
            log_audit_trail(query, connection_id, user_roles, [], [], [], response["answer"], [], latency)
            return response
            
        # 3. Reranking
        reranked_child_results = self.reranker.rerank(query, fused_child_results, top_n=10)
        
        # 4 & 5. Resolve parent chunks and apply final security enforcement
        parent_chunks_map = {}
        child_lineage = []
        
        for item in reranked_child_results:
            child = item["chunk"]
            parent_id = child["parent_id"]
            
            # Re-fetch full parent chunk to get complete legal clause text
            parent = self.vector_store.get_parent_chunk(parent_id)
            if not parent:
                continue
                
            # Double check permissions directly on parent (Defense-in-depth)
            parent_perms = json.loads(parent["permissions"])
            if not check_permissions(user_roles, parent_perms):
                logger.warning(f"Security Warning: Access denied to parent clause {parent_id} for roles {user_roles}")
                continue
                
            parent_id = parent["id"]
            if parent_id not in parent_chunks_map:
                parent_chunks_map[parent_id] = {
                    "id": parent["id"],
                    "text": parent["text"],
                    "doc_name": parent["doc_name"],
                    "section_heading": parent["section_heading"],
                    "section_number": parent["section_number"],
                    "page_num": parent["page_num"],
                    "clause_type": parent["clause_type"],
                    "version": parent["version"],
                    "jurisdiction": parent["jurisdiction"],
                    "confidence_score": item.get("rerank_score", 0.0)  # Use rerank score as confidence
                }
            else:
                # Keep the higher score if multiple child chunks point to same parent
                parent_chunks_map[parent_id]["confidence_score"] = max(
                    parent_chunks_map[parent_id]["confidence_score"],
                    item.get("rerank_score", 0.0)
                )
                
            child_lineage.append(child)
            
        parent_contexts = list(parent_chunks_map.values())
        
        if not parent_contexts:
            response = self._empty_response("No authorized contract sections found.")
            latency = (time.time() - start_time) * 1000
            log_audit_trail(query, connection_id, user_roles, [], [], [], response["answer"], [], latency)
            return response
            
        # 6. Prompt Assembly & Generation
        answer_json = self._generate_grounded_answer(query, parent_contexts)
        
        # 7. Audit Logging
        latency_ms = (time.time() - start_time) * 1000
        
        # Extract metadata from child search results for logging
        retrieved_child_metadata = [r["chunk"] for r in fused_child_results]
        fused_child_metadata = [r["chunk"] for r in fused_child_results]
        for idx, item in enumerate(fused_child_results):
            fused_child_metadata[idx]["rrf_score"] = item["rrf_score"]
            
        log_audit_trail(
            query=query,
            connection_id=connection_id,
            user_roles=user_roles,
            retrieved_child_chunks=retrieved_child_metadata,
            fused_chunks=fused_child_metadata,
            reranked_chunks=[r["chunk"] for r in reranked_child_results],
            generated_answer=answer_json.get("answer", ""),
            citations=answer_json.get("citations", []),
            latency_ms=latency_ms
        )
        
        # Append latency metadata
        answer_json["latency_ms"] = round(latency_ms, 1)
        return answer_json

    def _generate_grounded_answer(self, query: str, contexts: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Invokes LLM to generate an answer grounded ONLY in the retrieved parent clauses.
        Supports fallback mock generator if OPENAI_API_KEY is not defined.
        """
        # Formulate context text
        context_str = ""
        for idx, c in enumerate(contexts):
            context_str += f"--- CONTEXT BLOCK {idx+1} ---\n"
            context_str += f"Document: {c['doc_name']} | Version: {c['version']} | Jurisdiction: {c['jurisdiction']}\n"
            context_str += f"Section: {c['section_number']} ({c['section_heading']}) | Page: {c['page_num']} | Clause Type: {c['clause_type']}\n"
            context_str += f"Text:\n{c['text']}\n\n"
            
        system_prompt = (
            "You are a senior corporate attorney specializing in contract interpretation.\n"
            "Your task is to answer the user's question based strictly on the provided contract context block(s).\n"
            "Adhere to these absolute requirements:\n"
            "1. Grounding: Answer the question using ONLY facts directly stated in the context. DO NOT extrapolate, make assumptions, or bring in outside legal knowledge.\n"
            "2. Insufficiency: If the provided contexts do not contain the answer, you MUST state: \"I am sorry, but the provided contracts do not contain sufficient information to answer this question.\"\n"
            "3. Format: You must output a JSON object with two keys: 'answer' (a clean markdown string answering the question) and 'citations' (an array of source citations).\n"
            "4. Citations: For each key statement in your answer, you MUST provide a citation in the citations array. Each citation object must contain:\n"
            "   - 'doc_name': Name of the document.\n"
            "   - 'section': Section number (e.g. 'Section 3.2').\n"
            "   - 'page': Page number as integer.\n"
            "   - 'exact_text': Exact sentence or short passage (1-3 sentences) copied verbatim from the context block that supports the statement.\n"
            "   - 'clause_type': Clause category (e.g. 'payment_terms', 'termination', 'indemnification', etc.).\n"
            "   - 'confidence_score': Float representation of match confidence.\n"
            "Do not output any text other than the JSON object."
        )
        
        # If API key is missing, run our high-fidelity heuristic RAG fallback
        if not config.OPENAI_API_KEY:
            logger.info("OPENAI_API_KEY is empty. Executing deterministic fallback heuristic generator.")
            return self._heuristic_fallback_generation(query, contexts)
            
        from openai import OpenAI
        client = OpenAI(api_key=config.OPENAI_API_KEY)
        
        try:
            response = client.chat.completions.create(
                model=config.LLM_MODEL,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Question: {query}\n\nContext Blocks:\n{context_str}"}
                ],
                temperature=0.2
            )
            raw_content = response.choices[0].message.content
            return json.loads(raw_content)
        except Exception as e:
            logger.error(f"OpenAI LLM completion failed: {e}. Falling back to heuristic generator.")
            return self._heuristic_fallback_generation(query, contexts)

    def _heuristic_fallback_generation(self, query: str, contexts: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        A deterministic, high-fidelity local keyword and sentence extraction fallback
        that simulates RAG when no LLM API key is present.
        Balances lexical keyword overlap with search retrieval ranking weight.
        """
        query_words = set(query.lower().replace("?", "").replace(",", "").split())
        stop_words = {"what", "is", "the", "are", "of", "in", "to", "for", "on", "with", "a", "an", "this", "that", "how", "does", "any", "which", "where"}
        query_keywords = query_words - stop_words
        
        best_sentence = ""
        best_context = None
        highest_score = -1.0
        
        for rank_idx, c in enumerate(contexts):
            # Give higher priority to higher-ranked retrieved chunks
            # Rank 0 -> 1.5, Rank 1 -> 1.1, Rank >= 2 -> 0.8
            rank_weight = 1.5 if rank_idx == 0 else (1.1 if rank_idx == 1 else 0.8)
            
            # Split section text into sentences
            sentences = re.split(r'(?<=[.!?])\s+', c["text"])
            for sentence in sentences:
                sentence_clean = sentence.lower().strip()
                if not sentence_clean:
                    continue
                    
                # Score sentence based on keyword matches
                matches = sum(1 for kw in query_keywords if kw in sentence_clean)
                score = matches * rank_weight
                
                if score > highest_score:
                    highest_score = score
                    best_sentence = sentence.strip()
                    best_context = c
                    
        if highest_score > 0 and best_context:
            answer = (
                f"Based on **{best_context['section_heading']}** of **{best_context['doc_name']}**, "
                f"the contract states: \"{best_sentence}\""
            )
            citations = [{
                "doc_name": best_context["doc_name"],
                "section": best_context["section_number"],
                "page": best_context["page_num"],
                "exact_text": best_sentence,
                "clause_type": best_context["clause_type"],
                "confidence_score": round(best_context.get("confidence_score", 0.8), 2),
                "version": best_context["version"],
                "jurisdiction": best_context["jurisdiction"]
            }]
        else:
            # Fallback to outputting the highest scored parent section
            best_c = contexts[0]
            answer = f"The query matches the section **{best_c['section_heading']}** in **{best_c['doc_name']}**: \n\n{best_c['text'][:250]}..."
            citations = [{
                "doc_name": best_c["doc_name"],
                "section": best_c["section_number"],
                "page": best_c["page_num"],
                "exact_text": best_c["text"][:150].strip() + "...",
                "clause_type": best_c["clause_type"],
                "confidence_score": round(best_c.get("confidence_score", 0.5), 2),
                "version": best_c["version"],
                "jurisdiction": best_c["jurisdiction"]
            }]
            
        return {
            "answer": answer,
            "citations": citations
        }

    def _empty_response(self, message: str) -> Dict[str, Any]:
        return {
            "answer": f"**No Results Found**: {message}",
            "citations": [],
            "latency_ms": 0.0
        }
