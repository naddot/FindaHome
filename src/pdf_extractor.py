import os
import hashlib
import requests
import pdfplumber
from pathlib import Path
from typing import Tuple, Optional

from config import TEMP_DIR, USER_AGENT, REQUEST_TIMEOUT


def download_pdf(pdf_url: str, output_filename: str) -> Optional[Path]:
    """Download PDF from URL to temporary local storage."""
    if not pdf_url:
        return None

    try:
        headers = {"User-Agent": USER_AGENT}
        r = requests.get(pdf_url, headers=headers, timeout=REQUEST_TIMEOUT)
        if r.status_code != 200:
            print(f"[PDF Extractor] Failed to download PDF from {pdf_url}, status: {r.status_code}")
            return None

        file_path = TEMP_DIR / output_filename
        with open(file_path, "wb") as f:
            f.write(r.content)

        print(f"[PDF Extractor] Downloaded PDF ({len(r.content):,} bytes) to {file_path.name}")
        return file_path
    except Exception as e:
        print(f"[PDF Extractor] Error downloading PDF {pdf_url}: {e}")
        return None


def extract_pdf_content(pdf_path: Path) -> Tuple[str, str]:
    """
    Extract text across the full PDF and calculate SHA256 raw text hash.
    Prioritizes pages containing key HR terms: 'Market Value', 'Valuation', 'Energy Performance', 'EPC'.
    Returns Tuple[extracted_text, raw_text_hash].
    """
    if not pdf_path or not pdf_path.exists():
        return ("", "")

    all_page_texts = []
    relevant_page_texts = []

    keywords = ["market value", "valuation", "single survey", "energy performance", "epc", "category"]

    try:
        with pdfplumber.open(pdf_path) as pdf:
            total_pages = len(pdf.pages)
            print(f"[PDF Extractor] Scanning all {total_pages} pages of {pdf_path.name}")

            for i, page in enumerate(pdf.pages):
                text = page.extract_text() or ""
                all_page_texts.append(text)

                text_lower = text.lower()
                if any(kw in text_lower for kw in keywords):
                    relevant_page_texts.append(f"--- PAGE {i + 1} ---\n{text}")

        full_raw_text = "\n\n".join(all_page_texts)
        raw_text_hash = hashlib.sha256(full_raw_text.encode("utf-8")).hexdigest()

        # If relevant pages found, use them; otherwise use first 6 pages as backup
        if relevant_page_texts:
            extracted_text = "\n\n".join(relevant_page_texts)
        else:
            extracted_text = "\n\n".join([f"--- PAGE {i+1} ---\n{t}" for i, t in enumerate(all_page_texts[:6])])

        return (extracted_text, raw_text_hash)

    except Exception as e:
        print(f"[PDF Extractor] Error extracting text from {pdf_path}: {e}")
        return ("", "")
    finally:
        # Cleanup temp file after reading
        try:
            if pdf_path.exists():
                os.remove(pdf_path)
        except Exception:
            pass
