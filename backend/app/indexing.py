"""
Indexing Documents: the chunks of their text, with their embeddings, that
Conversations retrieve from.

A Document's text is its Markdown, or the text extracted from its upload by
the upload's format (see `app.upload_formats`). Its chunks always match its
current text. New chunks are embedded before anything is locked, since a
provider is a network call, and are then written in the same transaction as
the Markdown or upload itself: either both change or neither does. An upload
with no text has no chunks, so Conversations never answer from it. A
Document records how its chunks were made, the chunking and the embedding
model, so one indexed another way, or never indexed, is found and indexed
again by `index_pending`. Deleting a Document deletes its chunks.
"""

import logging
import re
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select as sa_select
from sqlmodel import Session, col, delete, or_, select

from app import upload_formats
from app.embeddings import EmbeddingFailed, EmbeddingProvider
from app.models import Document, DocumentChunk, DocumentUpload

logger = logging.getLogger(__name__)

# Change it whenever `chunk_markdown`, or how an upload's text is extracted,
# changes, so every Document is chunked again by `index_pending`
CHUNKING = "paragraphs-2000"

# Small enough for any embedding model to take whole, large enough to keep a
# few paragraphs of context together
MAX_CHUNK_CHARACTERS = 2000


@dataclass(frozen=True)
class Index:
    """A text's chunks and their embeddings, ready to store with it."""

    # How the chunks were made, as `indexed_with` records it
    version: str
    chunks: list[str]
    embeddings: list[list[float]]


def embed(text: str, *, embedder: EmbeddingProvider) -> Index:
    """
    Chunk and embed a Document's text, touching no database: call it with no
    transaction open. Raises `EmbeddingFailed` if the provider fails.
    """
    chunks = chunk_markdown(text)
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
    Markdown or upload it was made from. The Document should be locked or new.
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
    Index every Document that is not indexed with the current chunking and
    the embedder's model: those published before Documents, or uploads, were
    indexed, and all of them after either changes. Each is committed on its
    own, so one the provider fails on keeps the chunks it had and the rest go
    ahead; running it again picks up where it left off. An upload accepted
    before damaged files were refused, whose text cannot be read, is indexed
    with no chunks, so it is not tried again.
    """
    pending = session.exec(
        select(Document.id)
        .where(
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
    source = _source(session, document_id)
    # Embedded with no transaction open, since the provider is a network call
    session.rollback()
    if source is None:
        return False
    index = embed(_text(document_id, source), embedder=embedder)
    document = session.exec(
        select(Document).where(col(Document.id) == document_id).with_for_update()
    ).first()
    # Deleted, edited or replaced meanwhile; each change indexes its own text
    if document is None or _source(session, document_id) != source:
        session.rollback()
        return False
    store(session, document, index)
    session.commit()
    return True


@dataclass(frozen=True)
class _Source:
    """What a Document's text is made from: its Markdown, or its upload."""

    markdown: str | None
    content_type: str | None
    content: bytes | None


def _source(session: Session, document_id: uuid.UUID) -> _Source | None:
    row = (
        session.connection()
        .execute(
            sa_select(
                col(Document.body),
                col(DocumentUpload.content_type),
                col(DocumentUpload.content),
            )
            .outerjoin(
                DocumentUpload, col(DocumentUpload.document_id) == col(Document.id)
            )
            .where(col(Document.id) == document_id)
        )
        .first()
    )
    if row is None:
        return None
    return _Source(
        markdown=row.body, content_type=row.content_type, content=row.content
    )


def _text(document_id: uuid.UUID, source: _Source) -> str:
    if source.markdown is not None:
        return source.markdown
    assert source.content_type is not None and source.content is not None
    try:
        return upload_formats.extract_text(source.content_type, source.content)
    except upload_formats.UnreadableFile:
        logger.warning("The upload of Document %s has no readable text", document_id)
        return ""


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
