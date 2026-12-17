"""How eval/evaluate_answers.py decides an answer contains a key fact."""
import re


def mentions(text: str, term: str) -> bool:
    """True if `text` contains one of the |-separated spellings in `term`,
    as a whole word or number: "42" matches "42 apiaries" but not "142" or "4.2"."""
    return any(
        re.search(rf"(?<![\w.]){re.escape(spelling)}(?![\w]|\.\d)", text, re.IGNORECASE)
        for spelling in term.split("|")
    )
