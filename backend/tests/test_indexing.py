"""
Splitting a Markdown Document into the chunks it is retrieved by.
"""

from collections.abc import Sequence

import pytest

from app.embeddings import EmbeddingFailed, FakeEmbeddingProvider
from app.indexing import MAX_CHUNK_CHARACTERS, chunk_markdown, embed


class UnevenProvider(FakeEmbeddingProvider):
    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = super().embed(texts)
        return [vector[: 4 + n] for n, vector in enumerate(vectors)]


def test_embeddings_of_any_dimension_are_accepted() -> None:
    markdown = "First paragraph.\n\n" + "word " * 500 + "\n\nLast paragraph."

    for dimensions in (8, 1536):
        index = embed(markdown, embedder=FakeEmbeddingProvider(dimensions))
        assert {len(vector) for vector in index.embeddings} == {dimensions}


def test_embeddings_of_different_sizes_are_refused() -> None:
    markdown = "word " * 1000 + "\n\n" + "other " * 1000

    with pytest.raises(EmbeddingFailed):
        embed(markdown, embedder=UnevenProvider(dimensions=16))


def test_short_markdown_is_one_chunk() -> None:
    assert chunk_markdown("# Holidays\n\nAsk your manager.\n") == [
        "# Holidays\n\nAsk your manager."
    ]


def test_long_markdown_splits_between_paragraphs_within_the_limit() -> None:
    paragraphs = [f"Paragraph {n}. " + "word " * 150 for n in range(10)]
    markdown = "\n\n".join(paragraphs)

    chunks = chunk_markdown(markdown)

    assert len(chunks) > 1
    assert all(len(chunk) <= MAX_CHUNK_CHARACTERS for chunk in chunks)
    # Every paragraph stays whole, in one chunk
    for paragraph in paragraphs:
        assert sum(paragraph.strip() in chunk for chunk in chunks) == 1
    assert _words(chunks) == markdown.split()


def test_a_paragraph_longer_than_the_limit_is_split_without_losing_text() -> None:
    markdown = "intro\n\n" + " ".join(f"w{n}" for n in range(2000))

    chunks = chunk_markdown(markdown)

    assert all(len(chunk) <= MAX_CHUNK_CHARACTERS for chunk in chunks)
    assert _words(chunks) == markdown.split()


def test_a_word_longer_than_the_limit_is_cut_to_fit() -> None:
    markdown = "x" * (MAX_CHUNK_CHARACTERS * 2 + 5)

    chunks = chunk_markdown(markdown)

    assert all(len(chunk) <= MAX_CHUNK_CHARACTERS for chunk in chunks)
    assert "".join(chunks) == markdown


def test_markdown_of_only_whitespace_has_no_chunks() -> None:
    assert chunk_markdown(" \n\n\t\n") == []


def _words(chunks: list[str]) -> list[str]:
    return [word for chunk in chunks for word in chunk.split()]
