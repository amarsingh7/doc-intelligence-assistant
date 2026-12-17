import pytest

from chunker import chunk_pages, chunk_text, clean_text
from extract import PageText

# ~55-char sentences: "Fact 7 is that hive 7 produced 21 kilograms of honey."
LONG_TEXT = " ".join(
    f"Fact {i} is that hive {i} produced {i * 3} kilograms of honey." for i in range(40)
)


@pytest.mark.parametrize(
    "raw, cleaned",
    [
        ("ﬁnd the ﬂow", "find the flow"),  # ligatures, non-breaking space
        ("bad\x00byte", "badbyte"),  # NUL: PostgreSQL can't store it in text
        ("infor-\nmation, well-known", "information, well-known"),  # only line-end hyphens join
        ("a\x0cb\r\nc", "a b c"),  # form feed and CRLF are whitespace
    ],
)
def test_clean_text_fixes_pdf_quirks(raw, cleaned):
    assert clean_text(raw) == cleaned


def test_empty_text_gives_no_chunks():
    assert chunk_text("") == []
    assert chunk_text("   \n\t  ") == []


def test_short_text_is_one_chunk_with_whitespace_collapsed():
    assert chunk_text("Bees like   flowers.\nThey make honey.") == [
        "Bees like flowers. They make honey."
    ]


def test_chunks_fit_size_and_do_not_cut_sentences():
    chunks = chunk_text(LONG_TEXT, chunk_size=200, overlap=60)
    assert len(chunks) > 1
    for c in chunks:
        assert len(c) <= 200
        assert c.startswith("Fact") and c.endswith(".")


def test_consecutive_chunks_overlap():
    chunks = chunk_text(LONG_TEXT, chunk_size=200, overlap=60)
    for prev, nxt in zip(chunks, chunks[1:]):
        first_sentence = nxt.split(". ")[0]
        assert first_sentence in prev


def test_zero_overlap_loses_and_repeats_nothing():
    chunks = chunk_text(LONG_TEXT, chunk_size=200, overlap=0)
    assert " ".join(chunks) == LONG_TEXT


def test_text_without_spaces_is_hard_split():
    chunks = chunk_text("a" * 2500, chunk_size=800, overlap=100)
    assert [len(c) for c in chunks] == [800, 800, 800, 400]


@pytest.mark.parametrize("size, overlap", [(0, 0), (100, 100), (100, -1)])
def test_bad_sizes_are_rejected(size, overlap):
    with pytest.raises(ValueError):
        chunk_text("Some text.", chunk_size=size, overlap=overlap)


def test_metadata_and_chunks_stay_within_a_page():
    pages = [
        PageText(page_number=1, text="Apples are red. " * 30),
        PageText(page_number=3, text="Bananas are yellow. " * 30),  # page 2 was empty
    ]
    chunks = chunk_pages(pages, doc_id="doc-1", chunk_size=200, overlap=40)

    assert {c.doc_id for c in chunks} == {"doc-1"}
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert {c.page_number for c in chunks} == {1, 3}
    for c in chunks:
        assert ("Bananas" in c.text) == (c.page_number == 3)
        assert ("Apples" in c.text) == (c.page_number == 1)
