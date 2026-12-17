"""
Indexing Markdown Documents: the chunks of text, with their embeddings, that
Conversations retrieve from.

A Markdown Document's chunks always match its current Markdown. Its new
chunks are embedded before anything is locked, since a provider is a network
call, and are then written in the same transaction as the Markdown itself:
either both change or neither does. A Document records how its chunks were
made, the chunking and the embedding model, so one indexed another way, or
never indexed, is found and indexed again by `index_pending`. Deleting a Document deletes its chunks.
Uploaded Documents are not indexed yet.
"""

import logging
import re
import uuid
from dataclasses import dataclass, field

from sqlmodel import Session, col, delete, or_, select

from app.embeddings import EmbeddingFailed, EmbeddingProvider
from app.models import Document, DocumentChunk

logger = logging.getLogger(__name__)

# Change it whenever `chunk_markdown` changes, so every Document is chunked
# again by `index_pending`
CHUNKING = "paragraphs-2000"

# Small enough for any embedding model to take whole, large enough to keep a
# few paragraphs of context together
MAX_CHUNK_CHARACTERS = 2000


@dataclass(frozen=True)
class Index:
    """Markdown's chunks and their embeddings, ready to store with it."""

    # How the chunks were made, as `indexed_with` records it
    version: str
    chunks: list[str]
    embeddings: list[list[float]]


def embed(markdown: str, *, embedder: EmbeddingProvider) -> Index:
    """
    Chunk and embed Markdown, touching no database: call it with no
    transaction open. Raises `EmbeddingFailed` if the provider fails.
    """
    chunks = chunk_markdown(markdown)
    embeddings = embedder.embed(chunks) if chunks else []
    if len(embeddings) != len(chunks):
        raise EmbeddingFailed(
            f"Expected {len(chunks)} embeddings, got {len(embeddings)}"
        )
    # Any dimension will do, since models differ, but one Document's vectors
    # must share it: they are compared with one another
    if len({len(embedding) for embedding in embeddings}) > 1:
        raise EmbeddingFailed("The embeddings are not all the same size")
    return Index(version=version(embedder), chunks=chunks, embeddings=embeddings)


def store(session: Session, document: Document, index: Index) -> None:
    """
    Replace the Document's chunks with the index's, to be committed with the
    Markdown it was made from. The Document should be locked or new.
    """
    session.exec(
        delete(DocumentChunk).where(col(DocumentChunk.document_id) == document.id)
    )
    document.indexed_with = index.version
    session.add(document)
    # The Document row must exist before the chunks that refer to it
    session.flush()
    session.add_all(
        DocumentChunk(
            document_id=document.id,
            workspace_id=document.workspace_id,
            position=position,
            text=text,
            embedding=embedding,
        )
        for position, (text, embedding) in enumerate(
            zip(index.chunks, index.embeddings, strict=True)
        )
    )


@dataclass
class IndexingReport:
    """Which Documents `index_pending` indexed, and which it could not."""

    indexed: list[uuid.UUID] = field(default_factory=list)
    failed: list[uuid.UUID] = field(default_factory=list)


def index_pending(session: Session, *, embedder: EmbeddingProvider) -> IndexingReport:
    """
    Index every Markdown Document that is not indexed with the current
    chunking and the embedder's model: those published before Documents were
    indexed, and all of them after either changes. Each is committed on its own, so one the
    provider fails on keeps the chunks it had and the rest go ahead; running
    it again picks up where it left off.
    """
    pending = session.exec(
        select(Document.id)
        .where(
            col(Document.body).is_not(None),
            or_(
                col(Document.indexed_with).is_(None),
                col(Document.indexed_with) != version(embedder),
            ),
        )
        .order_by(col(Document.created_at), col(Document.id))
    ).all()
    report = IndexingReport()
    for document_id in pending:
        try:
            if _index_one(session, document_id, embedder=embedder):
                report.indexed.append(document_id)
        except EmbeddingFailed:
            logger.exception("Could not index Document %s", document_id)
            report.failed.append(document_id)
    session.rollback()
    return report


def _index_one(
    session: Session, document_id: uuid.UUID, *, embedder: EmbeddingProvider
) -> bool:
    """Index one Document if it still needs it, saying whether it did."""
    body = session.exec(
        select(Document.body).where(col(Document.id) == document_id)
    ).first()
    # Embedded with no transaction open, since the provider is a network call
    session.rollback()
    if body is None:
        return False
    index = embed(body, embedder=embedder)
    document = session.exec(
        select(Document).where(col(Document.id) == document_id).with_for_update()
    ).first()
    # Deleted or edited meanwhile; an edit indexes its own Markdown
    if document is None or document.body != body:
        session.rollback()
        return False
    store(session, document, index)
    session.commit()
    return True


def version(embedder: EmbeddingProvider) -> str:
    """
    How chunks are made now: the chunking, then the embedding model. Only the
    chunks of Documents indexed with it are retrieved; the others may be
    vectors of another space, or even another size.
    """
    return f"{CHUNKING}/{embedder.model}"


def chunk_markdown(markdown: str) -> list[str]:
    """
    The Markdown in chunks of at most `MAX_CHUNK_CHARACTERS`, in order. Chunks
    break between paragraphs where they can, then between words, and cut a
    word only when it alone is too long.
    """
    pieces: list[str] = []
    for paragraph in re.split(r"\n\s*\n", markdown):
        paragraph = paragraph.strip()
        if len(paragraph) <= MAX_CHUNK_CHARACTERS:
            if paragraph:
                pieces.append(paragraph)
        else:
            pieces.extend(_pack(_words(paragraph), separator=" "))
    return _pack(pieces, separator="\n\n")


def _words(paragraph: str) -> list[str]:
    """The paragraph's words, any too long for a chunk cut to fit."""
    return [
        word[start : start + MAX_CHUNK_CHARACTERS]
        for word in paragraph.split()
        for start in range(0, len(word), MAX_CHUNK_CHARACTERS)
    ]


def _pack(pieces: list[str], *, separator: str) -> list[str]:
    """As few chunks as the pieces fit in, joined by the separator, in order."""
    chunks: list[str] = []
    for piece in pieces:
        if chunks and len(chunks[-1]) + len(separator) + len(piece) <= (
            MAX_CHUNK_CHARACTERS
        ):
            chunks[-1] += separator + piece
        else:
            chunks.append(piece)
    return chunks
