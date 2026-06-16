import re
import os
from pathlib import Path
from typing import Dict, Any, List, Tuple
import fitz  # PyMuPDF
import pdfplumber
import docx

class DocumentParser:
    @staticmethod
    def parse_pdf(file_path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Parses a PDF file page by page.
        Returns:
            - A list of paragraph/text dicts, each with keys:
              'text', 'page_num', 'font_size', 'is_bold', 'is_heading'
            - A dictionary containing document metadata
        """
        paragraphs = []
        
        # 1. Open with PyMuPDF to extract text spans and layout formatting
        doc = fitz.open(str(file_path))
        
        # We also open with pdfplumber for table extraction
        pdf_plumber_obj = pdfplumber.open(str(file_path))
        
        # Track tables per page
        tables_by_page = {}
        for idx, page in enumerate(pdf_plumber_obj.pages):
            page_tables = page.extract_tables()
            if page_tables:
                tables_by_page[idx + 1] = page_tables
                
        # Parse page-by-page using PyMuPDF
        for page_idx in range(len(doc)):
            page_num = page_idx + 1
            page = doc[page_idx]
            
            # Extract structured dict including block, line, span hierarchy
            text_instances = page.get_text("dict")
            
            # Traverse blocks
            for block in text_instances.get("blocks", []):
                # Only check text blocks (type 0)
                if block.get("type") == 0:
                    block_text_parts = []
                    max_font_size = 0.0
                    is_bold = False
                    
                    for line in block.get("lines", []):
                        for span in line.get("spans", []):
                            span_text = span.get("text", "")
                            if not span_text.strip():
                                continue
                            
                            block_text_parts.append(span_text)
                            
                            font_size = span.get("size", 0.0)
                            if font_size > max_font_size:
                                max_font_size = font_size
                            
                            # Bold checks (flags 2^4 = 16 or font name containing "bold" case insensitive)
                            font_flags = span.get("flags", 0)
                            font_name = span.get("font", "").lower()
                            if (font_flags & 16) or ("bold" in font_name) or ("black" in font_name):
                                is_bold = True
                                
                    block_text = " ".join(block_text_parts).strip()
                    if block_text:
                        paragraphs.append({
                            "text": block_text,
                            "page_num": page_num,
                            "font_size": round(max_font_size, 1),
                            "is_bold": is_bold,
                            "is_heading": False  # Handled by chunker section detector
                        })
            
            # Inject tables for this page if any exist
            if page_num in tables_by_page:
                for table in tables_by_page[page_num]:
                    markdown_table = DocumentParser._table_to_markdown(table)
                    if markdown_table.strip():
                        paragraphs.append({
                            "text": f"\n[Table on Page {page_num}]\n{markdown_table}\n",
                            "page_num": page_num,
                            "font_size": 10.0,
                            "is_bold": False,
                            "is_heading": False
                        })
                        
        doc.close()
        pdf_plumber_obj.close()
        
        # 3. Extract Document-level Metadata from first 2 pages
        metadata = DocumentParser._extract_metadata(paragraphs[:30], file_path.name)
        return paragraphs, metadata

    @staticmethod
    def parse_docx(file_path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Parses a Microsoft Word (.docx) contract.
        """
        paragraphs = []
        doc = docx.Document(str(file_path))
        
        # Extract paragraphs with standard text styles
        for p in doc.paragraphs:
            text = p.text.strip()
            if not text:
                continue
                
            # Examine runs for bolding and font size if available
            is_bold = any(run.bold for run in p.runs)
            style_name = p.style.name.lower()
            is_heading_style = "heading" in style_name
            
            paragraphs.append({
                "text": text,
                "page_num": 1,  # Word documents are not strictly paginated in raw xml
                "font_size": 14.0 if is_heading_style else 11.0,
                "is_bold": is_bold or is_heading_style,
                "is_heading": is_heading_style
            })
            
        # Extract tables from DOCX
        for t in doc.tables:
            table_data = []
            for row in t.rows:
                row_cells = [cell.text.strip() for cell in row.cells]
                table_data.append(row_cells)
            
            markdown_table = DocumentParser._table_to_markdown(table_data)
            if markdown_table.strip():
                paragraphs.append({
                    "text": f"\n[Table]\n{markdown_table}\n",
                    "page_num": 1,
                    "font_size": 10.0,
                    "is_bold": False,
                    "is_heading": False
                })
                
        metadata = DocumentParser._extract_metadata(paragraphs[:30], file_path.name)
        return paragraphs, metadata

    @staticmethod
    def parse_markdown(file_path: Path) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        """
        Parses a Markdown (.md) contract.
        """
        paragraphs = []
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
            
        lines = content.split("\n")
        for line in lines:
            line_text = line.strip()
            if not line_text:
                continue
                
            # Check for header indicator
            is_heading = line_text.startswith("#")
            clean_text = line_text.lstrip("# ").strip()
            
            paragraphs.append({
                "text": clean_text,
                "page_num": 1,
                "font_size": 16.0 if is_heading else 11.0,
                "is_bold": is_heading,
                "is_heading": is_heading
            })
            
        metadata = DocumentParser._extract_metadata(paragraphs[:30], file_path.name)
        return paragraphs, metadata

    @staticmethod
    def _table_to_markdown(table_data: List[List[str]]) -> str:
        """
        Converts a list of rows representing a table into a Markdown table string.
        """
        if not table_data or not table_data[0]:
            return ""
            
        # Clean none cells
        cleaned_table = []
        for row in table_data:
            cleaned_row = [str(cell or "").replace("\n", " ").strip() for cell in row]
            cleaned_table.append(cleaned_row)
            
        cols = len(cleaned_table[0])
        header = "| " + " | ".join(cleaned_table[0]) + " |"
        divider = "| " + " | ".join(["---"] * cols) + " |"
        
        rows = []
        for row in cleaned_table[1:]:
            # Pad or truncate row to fit header length
            row = (row + [""] * cols)[:cols]
            rows.append("| " + " | ".join(row) + " |")
            
        return "\n".join([header, divider] + rows)

    @staticmethod
    def _extract_metadata(early_paragraphs: List[Dict[str, Any]], doc_name: str) -> Dict[str, Any]:
        """
        Heuristic-based extraction of contract properties: Parties, dates, jurisdiction, version.
        """
        full_intro = " ".join([p["text"] for p in early_paragraphs])
        
        # 1. Clean document name to extract id
        contract_id = re.sub(r"\.[^.]+$", "", doc_name).lower().replace(" ", "_")
        
        # 2. Heuristics for Date
        effective_date = "Unknown"
        date_match = re.search(
            r"(effective as of|dated|entered into on|agreement dated|made on)\s+([A-Za-z]+ \d+,? \d{4}|\d{1,2} [A-Za-z]+ \d{4}|\d{4}-\d{2}-\d{2})", 
            full_intro, 
            re.IGNORECASE
        )
        if date_match:
            effective_date = date_match.group(2)
            
        # 3. Heuristics for Jurisdiction
        jurisdiction = "Unknown"
        jur_match = re.search(
            r"(governed by|governed in accordance with|laws of|jurisdiction of)\s+(the state of\s+)?([A-Z][a-z]+(\s+[A-Z][a-z]+)*)",
            full_intro,
            re.IGNORECASE
        )
        if jur_match:
            jurisdiction = jur_match.group(3).strip()
            
        # 4. Version
        version = "1.0"
        version_match = re.search(r"(version|v\.)\s*(\d+(\.\d+)?)", full_intro, re.IGNORECASE)
        if version_match:
            version = version_match.group(2)
            
        # 5. Parties
        parties = []
        # Look for "between [Party] and [Party]" or "among [Party], [Party]..."
        party_match = re.search(
            r"between\s+([\w\s,]+?)\s+(?:and|&)\s+([\w\s,]+?)(?:\.|,|\s+collectively)",
            full_intro,
            re.IGNORECASE
        )
        if party_match:
            p1 = party_match.group(1).strip()
            p2 = party_match.group(2).strip()
            # Clean up party descriptions (like "a Delaware corporation")
            p1_clean = re.split(r",\s*(a\s+|an\s+|the\s+|having|located)", p1)[0]
            p2_clean = re.split(r",\s*(a\s+|an\s+|the\s+|having|located)", p2)[0]
            parties = [p1_clean.strip(), p2_clean.strip()]
        else:
            parties = ["Unknown Party A", "Unknown Party B"]
            
        return {
            "doc_name": doc_name,
            "contract_id": contract_id,
            "parties": parties,
            "effective_date": effective_date,
            "jurisdiction": jurisdiction,
            "version": version
        }
