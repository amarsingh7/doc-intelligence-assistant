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
        text = _page_text(page)
        if not text.strip():
            logger.warning(f"Page {i} in {source} is empty.")
            continue
        pages.append(PageText(page_number=i, text=text))

    if not pages:
        logger.warning(f"No pages extracted from {source}.")
    return pages


def _page_text(page: pymupdf.Page) -> str:
    """The page's text, with each table rewritten as one line per row: "Header: value; ...".

    Plain extraction reads a table cell by cell, so a row comes out as
    "Pro 610 799", far from its column names. In Week 7, search ranked that row
    last for "How many customers are on the Pro plan?", and the model couldn't
    tell which number was the Q3 total.
    """
    # The table finder looks for ruling lines, and it's slow (about 1.2 s per
    # page on this laptop): skip pages that have no drawn lines at all, which
    # cost nothing extra. Tables without lines aren't found.
    tables = page.find_tables().tables if page.get_drawings() else []
    if not tables:
        return page.get_text()

    areas = [pymupdf.Rect(t.bbox) for t in tables]
    parts, written = [], set()
    # Text blocks in the same order as page.get_text(); the table's blocks are
    # replaced by its rows, where its first block was.
    for x0, y0, x1, y1, text, *_ in page.get_text("blocks"):
        middle = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
        table = next((n for n, area in enumerate(areas) if middle in area), None)
        if table is None:
            parts.append(text)
        elif table not in written:
            parts.append(_table_rows(page, tables[table]))
            written.add(table)
    return "\n".join(parts)


def _table_rows(page: pymupdf.Page, table) -> str:
    """One line per row, each value after its column name:
    "Plan: Pro; Customers: 610; Avg price (Rs/month): 799."

    Each cell is read by its area with normal text extraction: the table
    finder's own cell text loses spaces and moves punctuation (18.6 -> "186\\n.").
    """
    rows = [[" ".join(page.get_textbox(cell).split()) if cell else "" for cell in row.cells]
            for row in table.rows]
    header, *body = rows
    return "\n".join(
        "; ".join(f"{name}: {value}" if name else value
                  for name, value in zip(header, row) if value) + "."
        for row in body
    )

if __name__ == "__main__":
    import sys
    logging.basicConfig(level= logging.INFO)
    for p in extract_pages(Path(sys.argv[1])):
        print(p.page_number, len(p.text))