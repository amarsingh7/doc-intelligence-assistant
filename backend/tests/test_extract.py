import logging
from pathlib import Path

import pymupdf
import pytest

from chunker import clean_text
from extract import extract_pages

SAMPLES = Path(__file__).parent.parent / "samples"
TABLES = SAMPLES / "02_two_column_table.pdf"  # page 2: two tables


def _page(name: str, number: int) -> str:
    return clean_text(next(p.text for p in extract_pages(SAMPLES / name) if p.page_number == number))


def test_table_rows_keep_their_column_names():
    text = _page("02_two_column_table.pdf", 2)

    assert "Region: Total; Q2 Revenue: 1465; Q3 Revenue: 1614; Growth %: 10.2; Headcount: 118." in text
    assert "Plan: Pro; Customers: 610; Avg price (Rs/month): 799." in text
    assert "Region: West; Q2 Revenue: 455; Q3 Revenue: 447; Growth %: -1.8;" in text  # sign and decimal kept
    assert "Pro 610 799" not in text  # the old flattened row


def test_text_around_a_table_is_kept_once_in_order():
    text = _page("02_two_column_table.pdf", 2)

    for sentence in ["The table below shows revenue", "the West region was the only one to shrink", "Product mix"]:
        assert text.count(sentence) == 1
    assert text.count("Plan: Pro;") == 1  # each table written once
    assert (text.index("The table below") < text.index("Region: North;")
            < text.index("only one to shrink") < text.index("Plan: Basic;"))


def test_handbook_table_values_with_commas():
    text = _page("04_employee_handbook.pdf", 2)

    assert ("City category: Metro; Examples: Mumbai, Delhi, Bengaluru; Limit per night: Rs 6,000."
            in text)


def test_pages_without_tables_are_unchanged():
    # Only pages with a table are rewritten: same text as plain extraction.
    with pymupdf.open(SAMPLES / "01_clean_paper.pdf") as pdf:
        plain = [page.get_text() for page in pdf]
    assert [p.text for p in extract_pages(SAMPLES / "01_clean_paper.pdf")] == plain
    with pymupdf.open(TABLES) as pdf:
        page_1 = pdf[0].get_text()  # the two-column page, no table
    assert extract_pages(TABLES)[0].text == page_1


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
