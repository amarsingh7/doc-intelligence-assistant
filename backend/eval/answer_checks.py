"""How eval/evaluate_answers.py checks an answer: key facts, and numbers backed by sources."""
import re

_CITATION = re.compile(r"\[[\d,\s]+\]")
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")
_NUMBER_WORDS = {
    "one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
    "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
    "first": "1", "third": "3", "fourth": "4", "fifth": "5", "sixth": "6",  # not "second": also a unit of time
}
_NUMBER_WORD = re.compile(r"\b(" + "|".join(_NUMBER_WORDS) + r")\b", re.IGNORECASE)


def mentions(text: str, term: str) -> bool:
    """True if `text` contains one of the |-separated spellings in `term`,
    as a whole word or number: "42" matches "42 apiaries" but not "142" or "4.2"."""
    return any(
        re.search(rf"(?<![\w.]){re.escape(spelling)}(?![\w]|\.\d)", text, re.IGNORECASE)
        for spelling in term.split("|")
    )


def evidence_found(question: dict, texts: list[str]) -> bool:
    """Do these passages hold the question's evidence? Any one quote is enough, unless
    the answer needs them all (needs_all_evidence: e.g. both sides of a contradiction)."""
    in_texts = [any(quote in t for t in texts) for quote in question["evidence"]]
    return all(in_texts) if question.get("needs_all_evidence") else any(in_texts)


def numbers_in(text: str) -> set[str]:
    """The numbers in `text`, written the same way whatever the source wrote:
    "Rs 5,00,000" -> "500000", "six" -> "6", "3rd" -> "3". Citation markers like
    [2] are not numbers of the answer, so they are skipped."""
    text = _CITATION.sub(" ", text)
    found = {m.group().replace(",", "") for m in _NUMBER.finditer(text)}
    found |= {_NUMBER_WORDS[w.lower()] for w in _NUMBER_WORD.findall(text)}
    return found


def unsupported_numbers(answer: str, sources: list[str]) -> list[str]:
    """Numbers in the answer that none of the sources contain.

    The faithfulness check: an answer is "number-faithful" when every number it
    states appears in a passage it cites (or in the question). It catches made-up
    numbers and numbers cited to the wrong passage. It can't judge words, and
    flags numbers the model calculated (e.g. a total), which then need a look."""
    known = set().union(*(numbers_in(s) for s in sources)) if sources else set()
    return sorted(numbers_in(answer) - known, key=lambda n: float(n))
