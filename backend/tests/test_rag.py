import pytest

from rag import NOT_FOUND, Passage, build_prompt, cited_numbers, is_not_found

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
