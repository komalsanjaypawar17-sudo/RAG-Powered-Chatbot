import json
import time
import logging
from pathlib import Path
from typing import Dict, Any, List

from service.rag_service import LegalRAGService
from core import config

# Configure logging to prevent verbosity during bulk tests
logging.getLogger("embeddings").setLevel(logging.WARNING)
logging.getLogger("reranker").setLevel(logging.WARNING)
logging.getLogger("vector_store").setLevel(logging.WARNING)
logging.getLogger("security").setLevel(logging.WARNING)

logger = logging.getLogger("evaluation")
logger.setLevel(logging.INFO)

class RAGEvaluator:
    def __init__(self):
        self.rag_service = LegalRAGService()
        self.project_dir = Path(__file__).resolve().parent.parent
        self.test_set_path = self.project_dir / "data" / "golden_test_set.json"
        
    def prepare_data(self):
        """
        Ingests the sample contracts under appropriate tenant boundaries and permissions.
        """
        logger.info("Ingesting sample contracts...")
        
        acme_path = self.project_dir / "data" / "sample_contracts" / "acme_nda.md"
        omega_path = self.project_dir / "data" / "sample_contracts" / "omega_services_agreement.md"
        
        # Ingest Acme contract (connection_id: tenant_acme, roles: LEGAL_DEPT)
        self.rag_service.ingest_document(
            file_path=str(acme_path),
            connection_id="tenant_acme",
            permissions=["LEGAL_DEPT", "OWNER"]
        )
        
        # Ingest Omega contract (connection_id: tenant_omega, roles: FINANCE_DEPT, LEGAL_DEPT)
        self.rag_service.ingest_document(
            file_path=str(omega_path),
            connection_id="tenant_omega",
            permissions=["LEGAL_DEPT", "FINANCE_DEPT", "OWNER"]
        )
        logger.info("Ingestion completed successfully.")

    def run_evaluation(self) -> Dict[str, Any]:
        """
        Runs the 100-question golden test set and records performance metrics.
        """
        if not self.test_set_path.exists():
            raise FileNotFoundError(f"Golden test set file not found: {self.test_set_path}")
            
        with open(self.test_set_path, "r", encoding="utf-8") as f:
            test_cases = json.load(f)
            
        logger.info(f"Loaded {len(test_cases)} evaluation queries from golden test set.")
        
        total_queries = 0
        successful_retrievals = 0
        tenant_violations = 0
        wrong_contract_retrieved = 0
        total_latency = 0.0
        
        detailed_results = []
        
        for idx, case in enumerate(test_cases):
            query = case["query"]
            connection_id = case["connection_id"]
            user_roles = case["user_roles"]
            expected_contract = case["expected_contract_id"]
            expected_section = case["expected_section"]
            
            total_queries += 1
            
            # Execute RAG query
            t0 = time.time()
            res = self.rag_service.query_contract(query, connection_id, user_roles)
            latency_ms = (time.time() - t0) * 1000
            total_latency += latency_ms
            
            citations = res.get("citations", [])
            answer = res.get("answer", "")
            
            # Analyze security & accuracy
            retrieved_correct_contract = False
            retrieved_correct_section = False
            leak_detected = False
            wrong_contract_detected = False
            
            # If no citations were returned, inspect the query result for contract/section matching
            if not citations:
                # Treat as unsuccessful retrieval
                pass
            else:
                for cit in citations:
                    cit_doc = cit.get("doc_name", "").lower()
                    cit_sec = cit.get("section", "")
                    
                    # 1. Check Tenant Isolation: Citations must not mention contracts from other tenants
                    # Acme NDA belongs to tenant_acme; Omega MSA belongs to tenant_omega
                    if connection_id == "tenant_acme" and "omega" in cit_doc:
                        leak_detected = True
                    elif connection_id == "tenant_omega" and "acme" in cit_doc:
                        leak_detected = True
                        
                    # 2. Check contract matching
                    if expected_contract in cit_doc:
                        retrieved_correct_contract = True
                        # Normalize section comparison
                        # e.g., "Section 2" vs "Section 2"
                        if expected_section.lower() in cit_sec.lower():
                            retrieved_correct_section = True
                    else:
                        # Inside the same tenant but got the wrong contract
                        if not leak_detected:
                            wrong_contract_detected = True
            
            if leak_detected:
                tenant_violations += 1
            if wrong_contract_detected and not retrieved_correct_contract:
                wrong_contract_retrieved += 1
            if retrieved_correct_contract and retrieved_correct_section:
                successful_retrievals += 1
                
            detailed_results.append({
                "query_id": case["id"],
                "query": query,
                "expected": {
                    "contract": expected_contract,
                    "section": expected_section
                },
                "retrieved": {
                    "doc": citations[0].get("doc_name") if citations else None,
                    "section": citations[0].get("section") if citations else None,
                } if citations else None,
                "latency_ms": round(latency_ms, 1),
                "success": retrieved_correct_contract and retrieved_correct_section,
                "leak": leak_detected
            })
            
            # Print periodic logs
            if (idx + 1) % 20 == 0:
                logger.info(f"Processed {idx + 1}/100 queries...")
                
        # Calculate final metrics
        precision = (successful_retrievals / total_queries) if total_queries else 0.0
        leak_rate = (tenant_violations / total_queries) if total_queries else 0.0
        wrong_contract_rate = (wrong_contract_retrieved / total_queries) if total_queries else 0.0
        avg_latency = (total_latency / total_queries) if total_queries else 0.0
        
        metrics = {
            "total_queries": total_queries,
            "retrieval_precision": round(precision, 4),
            "tenant_leak_rate": round(leak_rate, 4),
            "wrong_contract_retrieval_rate": round(wrong_contract_rate, 4),
            "average_latency_ms": round(avg_latency, 2),
            "target_precision_met": precision >= 0.85,
            "target_leak_met": leak_rate == 0.0
        }
        
        # Save report
        report_data = {
            "metrics": metrics,
            "results": detailed_results
        }
        
        report_path = self.project_dir / "data" / "evaluation_report.json"
        with open(report_path, "w", encoding="utf-8") as f:
            json.dump(report_data, f, indent=2)
            
        logger.info("===== EVALUATION COMPLETED =====")
        logger.info(f"Total Queries Evaluated: {total_queries}")
        logger.info(f"Retrieval Precision (Target >= 85%): {precision * 100:.1f}%")
        logger.info(f"Tenant Leakage Rate (Target 0%): {leak_rate * 100:.1f}%")
        logger.info(f"Wrong Contract Retrieval Rate (Target < 5%): {wrong_contract_rate * 100:.1f}%")
        logger.info(f"Average Query Latency: {avg_latency:.1f}ms")
        logger.info(f"Report written to: {report_path}")
        
        return metrics

if __name__ == "__main__":
    evaluator = RAGEvaluator()
    evaluator.prepare_data()
    evaluator.run_evaluation()
