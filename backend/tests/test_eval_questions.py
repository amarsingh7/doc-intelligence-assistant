"""Keeps the evaluation set honest: every evidence quote must really be in the
PDF, and `pages` must list exactly the pages where the quotes appear."""
import json
from pathlib import Path

import pytest

from chunker import clean_text
from extract import extract_pages

BACKEND = Path(__file__).parent.parent
QUESTIONS = json.loads((BACKEND / "eval" / "questions.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("q", QUESTIONS, ids=[q["id"] for q in QUESTIONS])
def test_evidence_is_on_the_listed_pages(q):
    pages = extract_pages(BACKEND / "samples" / q["document"])
    found_on = {
        p.page_number
        for p in pages
        for quote in q["evidence"]
        if quote in clean_text(p.text)
    }
    assert sorted(found_on) == q["pages"]
    for quote in q["evidence"]:
        assert any(quote in clean_text(p.text) for p in pages), f"not found: {quote!r}"
    # Unanswerable questions have no answer and no evidence.
    assert (q["answer"] is None) == (q["evidence"] == [])


def test_ids_are_unique():
    ids = [q["id"] for q in QUESTIONS]
    assert len(ids) == len(set(ids))
