import re
import uuid
from datetime import datetime
from typing import Dict, Any, List, Tuple
import tiktoken

class ChunkingStrategy:
    def __init__(self, connection_id: str, permissions: List[str] = None):
        self.connection_id = connection_id
        self.permissions = permissions or ["OWNER", "READ"]
        self.tokenizer = tiktoken.get_encoding("cl100k_base")

    def detect_sections(self, paragraphs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Groups paragraphs into sections (Parent Chunks) based on font changes, headings, or numbering patterns.
        Each section has:
            - heading: The section name
            - text: Consolidated text of the section
            - page_num: Starting page number of this section
            - section_number: Detected section identifier (e.g. "Section 3.2", "Article 5")
        """
        if not paragraphs:
            return []

        # Find median font size for heuristic heading detection
        sizes = [p.get("font_size", 11.0) for p in paragraphs if p.get("font_size")]
        median_size = sorted(sizes)[len(sizes) // 2] if sizes else 11.0
        
        sections = []
        current_section_paragraphs = []
        current_heading = "Introduction"
        current_section_num = "Intro"
        start_page = 1
        
        # Regex to detect standard legal section/article prefixes:
        # e.g., "Section 1.1", "Article II", "Clause 4", "10. Miscellaneous"
        heading_prefix_pattern = re.compile(
            r"^(section|article|clause|schedule|exhibit|appendix|\d+(\.\d+)*)\b", 
            re.IGNORECASE
        )
        
        for p in paragraphs:
            text = p.get("text", "").strip()
            if not text:
                continue
                
            is_heading = p.get("is_heading", False)
            font_size = p.get("font_size", 11.0)
            is_bold = p.get("is_bold", False)
            
            # Heuristic check for PDF/text heading
            if not is_heading:
                # 1. Size exceeds median font size significantly
                size_check = font_size > (median_size + 1.5)
                # 2. Strong legal prefix + bold or short upper case
                prefix_check = bool(heading_prefix_pattern.match(text))
                short_upper = len(text.split()) < 12 and (text.isupper() or is_bold)
                
                if size_check or (prefix_check and (is_bold or short_upper)):
                    is_heading = True
            
            # If we hit a new heading and already have collected text, commit previous section
            if is_heading and current_section_paragraphs:
                sections.append(self._create_parent_record(
                    current_heading, 
                    current_section_num, 
                    current_section_paragraphs, 
                    start_page
                ))
                
                # Start new section
                current_heading = text
                # Try to extract the number portion, e.g. "Section 3.1" -> "3.1"
                current_section_num = self._extract_section_number(text)
                current_section_paragraphs = []
                start_page = p.get("page_num", 1)
            elif is_heading:
                # Initial heading before any text
                current_heading = text
                current_section_num = self._extract_section_number(text)
                start_page = p.get("page_num", 1)
            else:
                # Collect normal paragraph
                current_section_paragraphs.append(p)
                
        # Commit the final section
        if current_section_paragraphs or current_heading != "Introduction":
            sections.append(self._create_parent_record(
                current_heading, 
                current_section_num, 
                current_section_paragraphs, 
                start_page
            ))
            
        return sections

    def create_parent_child_chunks(
        self, 
        paragraphs: List[Dict[str, Any]], 
        metadata: Dict[str, Any]
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """
        Processes parsed paragraphs into a set of parent and child chunks.
        Returns:
            - parent_chunks list
            - child_chunks list
        """
        # Detect sections
        sections = self.detect_sections(paragraphs)
        
        parent_chunks = []
        child_chunks = []
        
        for idx, sec in enumerate(sections):
            parent_id = f"parent_{metadata['contract_id']}_{idx}_{uuid.uuid4().hex[:6]}"
            parent_text = sec["text"]
            
            # Token count
            parent_tokens = len(self.tokenizer.encode(parent_text))
            
            # Determine clause type based on heading keywords
            clause_type = self._classify_clause(sec["heading"])
            
            parent_meta = {
                "id": parent_id,
                "text": parent_text,
                "connection_id": self.connection_id,
                "object_type": "parent_chunk",
                "object_id": parent_id,
                "updated_at": datetime.utcnow().isoformat(),
                "permissions": self.permissions,
                "doc_name": metadata["doc_name"],
                "contract_id": metadata["contract_id"],
                "parties": metadata.get("parties", []),
                "section_heading": sec["heading"],
                "section_number": sec["section_number"],
                "page_num": sec["page_num"],
                "jurisdiction": metadata["jurisdiction"],
                "version": metadata["version"],
                "clause_type": clause_type,
                "token_count": parent_tokens
            }
            parent_chunks.append(parent_meta)
            
            # Split parent into overlapping child chunks
            children = self._split_to_child_chunks(parent_text, parent_id, parent_meta)
            child_chunks.extend(children)
            
        return parent_chunks, child_chunks

    def _create_parent_record(
        self, 
        heading: str, 
        section_num: str, 
        paragraphs: List[Dict[str, Any]], 
        start_page: int
    ) -> Dict[str, Any]:
        full_text = heading + "\n" + "\n".join([p["text"] for p in paragraphs])
        return {
            "heading": heading,
            "section_number": section_num,
            "text": full_text,
            "page_num": start_page
        }

    def _extract_section_number(self, heading: str) -> str:
        """
        Extracts section code like '3.2' or 'Article V' from heading.
        """
        # e.g., "Section 4.15(a) Indemnification" -> "Section 4.15(a)"
        match = re.search(r"^(section|article|clause|schedule|exhibit)\s+([^\s,;:]+)", heading, re.IGNORECASE)
        if match:
            return f"{match.group(1).capitalize()} {match.group(2)}"
        
        # Check digit outline patterns e.g., "12. Indemnity" -> "Section 12"
        match_digit = re.search(r"^(\d+(\.\d+)*)", heading)
        if match_digit:
            return f"Section {match_digit.group(1)}"
            
        return "General"

    def _classify_clause(self, heading: str) -> str:
        """
        Categorizes section headings into key legal clause types.
        """
        h_lower = heading.lower()
        if "indemnity" in h_lower or "indemnification" in h_lower:
            return "indemnification"
        elif "terminate" in h_lower or "termination" in h_lower:
            return "termination"
        elif "payment" in h_lower or "fee" in h_lower or "price" in h_lower or "compensation" in h_lower or "invoice" in h_lower:
            return "payment_terms"
        elif "renewal" in h_lower or "auto-renew" in h_lower:
            return "auto_renewal"
        elif "confidential" in h_lower or "non-disclosure" in h_lower or "nda" in h_lower:
            return "confidentiality"
        elif "liability" in h_lower or "limitation of liability" in h_lower:
            return "limitation_of_liability"
        elif "governing law" in h_lower or "jurisdiction" in h_lower or "dispute" in h_lower:
            return "governing_law"
        elif "warranty" in h_lower or "warranties" in h_lower:
            return "warranties"
        return "general"

    def _split_to_child_chunks(
        self, 
        parent_text: str, 
        parent_id: str, 
        parent_meta: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        """
        Token-based splitting of parent chunk text into child chunks of 150-200 tokens with 50 overlap.
        Includes context enrichment prefix (document name, parties, section heading) for retrieval optimization.
        """
        tokens = self.tokenizer.encode(parent_text)
        total_tokens = len(tokens)
        
        # Build context prefix
        parties_list = parent_meta.get("parties", [])
        parties_str = ", ".join(parties_list) if isinstance(parties_list, list) else str(parties_list)
        context_prefix = f"Contract: {parent_meta['doc_name']} (Parties: {parties_str}). Section: {parent_meta['section_heading']}.\n"
        
        child_chunks = []
        chunk_size = 175  # Target size
        overlap = 50
        
        if total_tokens <= chunk_size:
            # Parent is small, make it a single child chunk
            child_id = f"child_{parent_id}_0"
            child_chunks.append({
                "id": child_id,
                "parent_id": parent_id,
                "text": context_prefix + parent_text,
                "connection_id": parent_meta["connection_id"],
                "permissions": parent_meta["permissions"],
                "doc_name": parent_meta["doc_name"],
                "contract_id": parent_meta["contract_id"],
                "section_heading": parent_meta["section_heading"],
                "section_number": parent_meta["section_number"],
                "page_num": parent_meta["page_num"],
                "jurisdiction": parent_meta["jurisdiction"],
                "version": parent_meta["version"],
                "clause_type": parent_meta["clause_type"],
                "token_count": total_tokens
            })
            return child_chunks

        # Sliding window token chunking
        start_idx = 0
        idx = 0
        while start_idx < total_tokens:
            end_idx = min(start_idx + chunk_size, total_tokens)
            chunk_tokens = tokens[start_idx:end_idx]
            chunk_text = self.tokenizer.decode(chunk_tokens)
            
            child_id = f"child_{parent_id}_{idx}"
            child_chunks.append({
                "id": child_id,
                "parent_id": parent_id,
                "text": context_prefix + chunk_text,
                "connection_id": parent_meta["connection_id"],
                "permissions": parent_meta["permissions"],
                "doc_name": parent_meta["doc_name"],
                "contract_id": parent_meta["contract_id"],
                "section_heading": parent_meta["section_heading"],
                "section_number": parent_meta["section_number"],
                "page_num": parent_meta["page_num"],
                "jurisdiction": parent_meta["jurisdiction"],
                "version": parent_meta["version"],
                "clause_type": parent_meta["clause_type"],
                "token_count": len(chunk_tokens)
            })
            
            idx += 1
            start_idx += (chunk_size - overlap)
            
            # Break if remaining tokens are too small to be meaningful alone
            if total_tokens - start_idx < 25:
                break
                
        return child_chunks
