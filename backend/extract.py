from dataclasses import dataclass
from pathlib import Path
import pymupdf
import logging

logger= logging.getLogger(__name__)

PDF_HEADER = b"%PDF-"  # every PDF file starts with these 5 bytes

@dataclass
class PageText:
    page_number: int
    text: str

def extract_pages(pdf_path: Path) -> list[PageText]:
    pdf_path= Path(pdf_path)
    if not pdf_path.exists():
        raise FileNotFoundError(f"File {pdf_path} does not exist.")

    # Without this check pymupdf happily opens .txt/.md/images too,
    # and callers would get odd results.
    with open(pdf_path, "rb") as f:
        if f.read(len(PDF_HEADER)) != PDF_HEADER:
            raise ValueError(f"File {pdf_path} is not a PDF.")
    try:
        doc = pymupdf.open(pdf_path)
    except pymupdf.FileDataError as e:  # has the header but is corrupted
        raise ValueError(f"File {pdf_path} is not a readable PDF.") from e

    pages = []
    with doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text()
            if not text.strip():
                logger.warning(f"Page {i} in {pdf_path} is empty.")
                continue
            pages.append(PageText(page_number=i, text=text))
    
    if not pages:
        logger.warning(f"No pages extracted from {pdf_path}.")
    return pages

if __name__ == "__main__":
    import sys
    logging.basicConfig(level= logging.INFO)
    for p in extract_pages(Path(sys.argv[1])):
        print(p.page_number, len(p.text))