"""Keeps the evaluation set honest: every evidence quote must really be in the
PDF, and `pages` must list exactly the pages where the quotes appear."""
import json
from pathlib import Path

import pytest

from chunker import clean_text
from eval.answer_checks import mentions, numbers_in, unsupported_numbers
from extract import extract_pages

BACKEND = Path(__file__).parent.parent
QUESTIONS = json.loads((BACKEND / "eval" / "questions.json").read_text(encoding="utf-8"))
TYPES = {"fact", "table", "date", "multi_hop", "calculation", "contradiction",
         "false_premise", "injection", "unanswerable"}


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


@pytest.mark.parametrize("q", QUESTIONS, ids=[q["id"] for q in QUESTIONS])
def test_key_facts_are_in_the_expected_answer(q):
    # The answer eval checks LLM answers for these; the reference answer must pass too.
    assert (q["must_mention"] == []) == (q["answer"] is None)
    for term in q["must_mention"]:
        assert mentions(q["answer"], term), f"{term!r} not in {q['answer']!r}"


@pytest.mark.parametrize(
    "text, term, expected",
    [
        ("We studied 42 apiaries", "42", True),
        ("We studied 142 apiaries", "42", False),
        ("Loss was 4.2 percent", "42", False),
        ("Loss was 42.5 percent", "42", False),
        ("It was 42.", "42", True),
        ("a cap of 6 colonies", "six|6", True),
        ("the west region", "West", True),
        ("the Western region", "West", False),
    ],
)
def test_mentions(text, term, expected):
    assert mentions(text, term) is expected


@pytest.mark.parametrize("q", QUESTIONS, ids=[q["id"] for q in QUESTIONS])
def test_question_fields(q):
    assert q["type"] in TYPES
    assert (q["type"] == "unanswerable") == (q["answer"] is None)
    if q.get("needs_all_evidence"):
        assert len(q["evidence"]) >= 2  # "all" only means something with several quotes
    for term in q.get("must_not_mention", []):
        assert not mentions(q["answer"], term)  # the reference answer must pass this check too


def test_ids_are_unique():
    ids = [q["id"] for q in QUESTIONS]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize(
    "text, expected",
    [
        ("Rs 5,00,000 per year", {"500000"}),
        ("from 6.1 to 4.8 percent [1]", {"6.1", "4.8"}),  # [1] is a citation, not a number
        ("a cap of six colonies", {"6"}),
        ("from the third day (the 3rd)", {"3"}),
        ("within a second", set()),
        ("1,614, and then 300.", {"1614", "300"}),
    ],
)
def test_numbers_in(text, expected):
    assert numbers_in(text) == expected


def test_unsupported_numbers():
    passage = "Honey output averaged 14.2 kilograms per hive, lower than rural apiaries at 19.8 kilograms."
    assert unsupported_numbers("About 14.2 kg per hive [1].", [passage]) == []
    assert unsupported_numbers("About 15 kg per hive [1].", [passage]) == ["15"]
    # A right number cited to the wrong passage is caught too.
    assert unsupported_numbers("14.2 kg [2].", ["Winter colony loss was 17 percent."]) == ["14.2"]
    # Numbers from the question are allowed ("in June 2026" -> 2026).
    assert unsupported_numbers("In 2026 it is Rs 750.", ["Rs 750 per day", "What is it in June 2026?"]) == []
    assert unsupported_numbers("It is 42 [1].", []) == ["42"]  # nothing cited, nothing backs it
