import logging
from pathlib import Path

import pytest

from extract import extract_pages

SAMPLES = Path(__file__).parent.parent / "samples"


def test_clean_pdf_returns_every_page_in_order():
    pages = extract_pages(SAMPLES / "01_clean_paper.pdf")
    assert [p.page_number for p in pages] == [1, 2, 3, 4]
    assert "42" in pages[0].text  # number of apiaries, see samples/README.md


def test_scanned_pdf_returns_nothing_and_warns(caplog):
    with caplog.at_level(logging.WARNING):
        pages = extract_pages(SAMPLES / "03_scanned_contract.pdf")
    assert pages == []
    assert "No pages extracted" in caplog.text


def test_missing_file_raises():
    with pytest.raises(FileNotFoundError):
        extract_pages(SAMPLES / "does_not_exist.pdf")


def test_non_pdf_raises_value_error():
    with pytest.raises(ValueError):
        extract_pages(SAMPLES / "README.md")
