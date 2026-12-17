"""Split page text into overlapping chunks for retrieval.

Chunks never cross a page boundary, so every chunk cites exactly one page.
"""
import re
import unicodedata
from dataclasses import dataclass

from extract import PageText

# After whitespace is collapsed, a sentence ends at . ! or ? followed by a space.
# "6.1 percent" is safe (no space after the dot). "Dr. Smith" is a known false break.
_SENTENCE_END = re.compile(r"[.!?] ")
# Control characters that aren't whitespace (tab, newline, CR, form feed and
# vertical tab are left for the whitespace step). NUL (\x00) matters most:
# PostgreSQL refuses to store it in a text column.
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0e-\x1f\x7f]")
# A word split by a hyphen at the end of a line: "infor-\nmation".
_LINE_END_HYPHEN = re.compile(r"(\w)-\n\s*(\w)")


def clean_text(text: str) -> str:
    """Normalise PDF text before chunking.

    1. NFKC: ligatures and look-alikes become plain letters ("ﬁ" -> "fi",
       non-breaking space -> space), so search matches what people type.
    2. Drop control characters.
    3. Re-join words hyphenated across a line break.
    4. Collapse all whitespace: PDF line breaks come from layout, not meaning,
       and table cells (one per line) come back together as rows.
    """
    text = unicodedata.normalize("NFKC", text)
    text = _CONTROL_CHARS.sub("", text)
    text = _LINE_END_HYPHEN.sub(r"\1\2", text)
    return " ".join(text.split())


@dataclass
class Chunk:
    doc_id: str
    page_number: int
    chunk_index: int  # position in the whole document, from 0
    text: str


def chunk_pages(
    pages: list[PageText], doc_id: str, chunk_size: int = 800, overlap: int = 100
) -> list[Chunk]:
    """Chunk each page separately and number the chunks across the document."""
    check_chunk_sizes(chunk_size, overlap)
    chunks: list[Chunk] = []
    for page in pages:
        for piece in chunk_text(page.text, chunk_size, overlap):
            chunks.append(Chunk(doc_id, page.page_number, len(chunks), piece))
    return chunks


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> list[str]:
    """Split text into chunks of at most chunk_size characters.

    A chunk ends after the last full sentence that fits (or the last whole word
    if no sentence ends in the second half of the window). The next chunk starts
    up to `overlap` characters earlier, so a fact cut at a boundary still
    appears whole in one of the two chunks.
    """
    check_chunk_sizes(chunk_size, overlap)
    text = clean_text(text)

    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            end = _find_end(text, start, end)
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end == len(text):
            break
        start = _find_next_start(text, start, end, overlap)
    return chunks


def check_chunk_sizes(chunk_size: int, overlap: int) -> None:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive.")
    if not 0 <= overlap < chunk_size:
        raise ValueError("overlap must be >= 0 and smaller than chunk_size.")


def _find_end(text: str, start: int, end: int) -> int:
    """Move a chunk's end back from `end` to a sentence or word boundary."""
    # Only search the second half of the window so chunks don't come out tiny.
    earliest = start + (end - start) // 2
    sentence_ends = list(_SENTENCE_END.finditer(text, earliest, end))
    if sentence_ends:
        return sentence_ends[-1].end()
    last_space = text.rfind(" ", earliest, end)
    if last_space != -1:
        return last_space + 1
    return end  # one huge "word" (e.g. a URL): cut it hard


def _find_next_start(text: str, start: int, end: int, overlap: int) -> int:
    """Start the next chunk within `overlap` characters before `end`.

    Prefer the start of a sentence, else the start of a word.
    """
    earliest = max(end - overlap, start + 1)  # always move forward
    # The -2 lets a sentence that starts exactly at `earliest` be found; stopping
    # at end - 1 skips the sentence break that ended this chunk (that would
    # leave no overlap at all).
    sentence = _SENTENCE_END.search(text, max(earliest - 2, start), end - 1)
    if sentence:
        return sentence.end()
    space = text.find(" ", earliest - 1, end)
    return space + 1 if space != -1 else earliest
