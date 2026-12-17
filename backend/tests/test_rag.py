import pytest

from rag import (
    NOT_FOUND, Passage, build_prompt, cited_numbers, is_not_found, resolve_section_citations,
)

PASSAGES = [
    Passage("paper.pdf", 1, "We studied 42 rooftop apiaries."),
    Passage("paper.pdf", 3, "Yield rose by 23 percent."),
]


def test_prompt_numbers_passages_with_file_and_page():
    prompt = build_prompt("How many apiaries?", PASSAGES)

    assert "[1] (paper.pdf, page 1)\nWe studied 42 rooftop apiaries." in prompt
    assert "[2] (paper.pdf, page 3)\nYield rose by 23 percent." in prompt
    assert NOT_FOUND in prompt


def test_question_comes_after_the_passages():
    prompt = build_prompt("How many apiaries?", PASSAGES)

    assert prompt.index("Yield rose") < prompt.index("Question: How many apiaries?")
    assert prompt.endswith("Answer:")


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("42 apiaries [1].", [1]),
        ("Yield rose [2], from 42 sites [1].", [2, 1]),  # first-use order
        ("Both [1, 2].", [1, 2]),
        ("Both [1,2] and again [2].", [1, 2]),  # no duplicates
        ("Made up [7].", []),  # only 2 passages: [7] cites nothing
        ("Zero [0].", []),
        ("No citation at all.", []),
        ("A year [2024] is not a passage.", []),
    ],
)
def test_cited_numbers(answer, expected):
    assert cited_numbers(answer, passage_count=2) == expected


@pytest.mark.parametrize(
    "answer, expected",
    [
        (NOT_FOUND, True),
        ("I could not find this in the document", True),  # no full stop
        ('"I could not find this in the document."', True),
        ("i could not find this in the document. The passages cover yield.", True),
        ("The study had 42 apiaries [1].", False),
    ],
)
def test_is_not_found(answer, expected):
    assert is_not_found(answer) is expected


HANDBOOK = [
    "Tarang Labs Employee Handbook v3.2 - page 2. 4.2 Flights Flights are booked in economy class.",
    "4.3 Hotels The travel desk books hotels within the following nightly limits. City category: "
    "Other Indian cities; Limit per night: Rs 4,000. Growth %: 18.6; Headcount: 34.",
    "3.2 Sick leave From the third consecutive day of sickness, a certificate is needed. 27.6 percent.",
]


@pytest.mark.parametrize(
    "answer, expected",
    [
        ("The limit is Rs 4,000. [4.3]", "The limit is Rs 4,000. [2]"),  # heading "4.3 Hotels"
        ("From the third day. [3.2]", "From the third day. [3]"),  # not the footer "v3.2"
        ("Economy class [4.2], hotels [4.3].", "Economy class [1], hotels [2]."),
        ("Already fine [2].", "Already fine [2]."),
        ("No such section [9.9].", "No such section [9.9]."),  # left as is, then dropped
        ("A value, not a heading [18.6].", "A value, not a heading [18.6]."),  # "18.6;"
        ("A percentage [27.6].", "A percentage [27.6]."),  # "27.6 percent": lower case
    ],
)
def test_section_numbers_cited_as_passages_are_resolved(answer, expected):
    assert resolve_section_citations(answer, HANDBOOK) == expected


def test_a_section_heading_in_two_passages_is_not_guessed():
    passages = ["4.3 Hotels Part one.", "4.3 Hotels Part two, repeated heading."]

    assert resolve_section_citations("Limit [4.3].", passages) == "Limit [4.3]."
    assert cited_numbers("Limit [4.3].", passage_count=2) == []
