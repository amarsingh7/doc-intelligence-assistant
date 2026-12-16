"""Week 1 CLI: PDF -> pages -> chunks -> chunks.json.

Usage: python ingest.py samples/01_clean_paper.pdf --chunk-size 800 --overlap 100
"""
import argparse
import json
import logging
from dataclasses import asdict
from pathlib import Path

from chunker import chunk_pages
from extract import extract_pages

logger = logging.getLogger(__name__)


def ingest(pdf_path: Path, chunk_size: int, overlap: int) -> dict:
    pages = extract_pages(pdf_path)
    doc_id = pdf_path.stem  # placeholder until Week 2 gives documents a database id
    chunks = chunk_pages(pages, doc_id, chunk_size, overlap)
    if not chunks:
        logger.warning("No extractable text in %s (scanned PDF?). 0 chunks.", pdf_path)
    return {
        "doc_id": doc_id,
        "source": str(pdf_path),
        "chunk_size": chunk_size,
        "overlap": overlap,
        "pages_with_text": len(pages),
        "chunks": [asdict(c) for c in chunks],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Split a PDF into chunks and write them as JSON.")
    parser.add_argument("pdf", type=Path)
    parser.add_argument("--chunk-size", type=int, default=800)
    parser.add_argument("--overlap", type=int, default=100)
    parser.add_argument("--out", type=Path, default=Path("chunks.json"))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    try:
        result = ingest(args.pdf, args.chunk_size, args.overlap)
    except (FileNotFoundError, ValueError) as e:
        parser.error(str(e))  # prints usage + message, exits with code 2

    args.out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info(
        "Wrote %d chunks from %d pages to %s",
        len(result["chunks"]), result["pages_with_text"], args.out,
    )


if __name__ == "__main__":
    main()
