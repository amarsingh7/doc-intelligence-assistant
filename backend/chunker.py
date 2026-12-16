"""Split page text into overlapping chunks for retrieval.

Chunks never cross a page boundary, so every chunk cites exactly one page.
"""
import re
from dataclasses import dataclass

from extract import PageText

# After whitespace is collapsed, a sentence ends at . ! or ? followed by a space.
# "6.1 percent" is safe (no space after the dot). "Dr. Smith" is a known false break.
_SENTENCE_END = re.compile(r"[.!?] ")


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
    _check_sizes(chunk_size, overlap)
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
    _check_sizes(chunk_size, overlap)
    # PDF text has line breaks mid-sentence and one table cell per line: flatten it.
    text = " ".join(text.split())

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


def _check_sizes(chunk_size: int, overlap: int) -> None:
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
