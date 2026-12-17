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

    with doc:
        return read_pages(doc, source=str(pdf_path))


def read_pages(doc: pymupdf.Document, source: str) -> list[PageText]:
    """Text of each page that has any. `source` names the PDF in log messages.

    Split out of extract_pages so the API can use it on a PDF opened from
    uploaded bytes, without saving it to disk first.
    """
    pages = []
    for i, page in enumerate(doc, start=1):
        text = page.get_text()
        if not text.strip():
            logger.warning(f"Page {i} in {source} is empty.")
            continue
        pages.append(PageText(page_number=i, text=text))

    if not pages:
        logger.warning(f"No pages extracted from {source}.")
    return pages

if __name__ == "__main__":
    import sys
    logging.basicConfig(level= logging.INFO)
    for p in extract_pages(Path(sys.argv[1])):
        print(p.page_number, len(p.text))