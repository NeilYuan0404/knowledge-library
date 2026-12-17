"""
Retrieving the passages of Documents that answer a question, from those the
asker can read right now.

Who can read what is decided inside the query, by `documents.readable_by`, so
a chunk of a Document the asker cannot read is never loaded, let alone sent
to a model. Only chunks of Documents indexed the way the question is
embedded are compared with it: chunks of another model, kept by a Document
that has not been indexed again yet, may be vectors of another size, which
pgvector refuses to compare.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import Float, func, literal
from sqlalchemy import select as sa_select
from sqlmodel import Session, col

from app import documents, indexing
from app.embeddings import EmbeddingFailed, EmbeddingProvider
from app.models import Document, DocumentChunk, Employee


@dataclass(frozen=True)
class RetrievedDocument:
    """A Document that matched, with its passages that did, best first."""

    document_id: uuid.UUID
    title: str
    passages: list[str]


def embed_question(question: str, *, embedder: EmbeddingProvider) -> list[float]:
    """
    The question as a vector, touching no database: call it with no
    transaction open. Raises `EmbeddingFailed` if the provider fails.
    """
    vectors = embedder.embed([question])
    if len(vectors) != 1:
        raise EmbeddingFailed(f"Expected 1 embedding, got {len(vectors)}")
    return vectors[0]


def retrieve(
    session: Session,
    *,
    reader: Employee,
    question_embedding: Sequence[float],
    embedder: EmbeddingProvider,
    min_similarity: float,
    max_chunks: int,
) -> list[RetrievedDocument]:
    """
    The Documents the reader can read whose chunks are at least
    `min_similarity` alike the question (cosine similarity, from -1 to 1),
    best first, from at most `max_chunks` chunks. None when nothing is alike
    enough.
    """
    # Narrowed down first, and materialized, so Postgres cannot compute a
    # distance for a chunk before knowing it is readable and comparable
    candidates = (
        sa_select(
            col(DocumentChunk.document_id),
            col(DocumentChunk.position),
            col(DocumentChunk.text),
            col(DocumentChunk.embedding),
            col(Document.title),
        )
        .join(Document, col(Document.id) == col(DocumentChunk.document_id))
        .where(
            documents.readable_by(reader),
            col(Document.indexed_with) == indexing.version(embedder),
            # The same model makes vectors of one size, but a mistaken
            # provider must not turn into an error for every question
            func.vector_dims(col(DocumentChunk.embedding))
            == literal(len(question_embedding)),
        )
        .cte("candidate")
        .prefix_with("MATERIALIZED")
    )
    distance = candidates.c.embedding.op("<=>", return_type=Float)(
        literal(list(question_embedding), type_=VECTOR())
    )
    rows = (
        session.connection()
        .execute(
            sa_select(candidates.c.document_id, candidates.c.title, candidates.c.text)
            .where(distance <= 1 - min_similarity)
            .order_by(distance, candidates.c.document_id, candidates.c.position)
            .limit(max_chunks)
        )
        .all()
    )
    retrieved: dict[uuid.UUID, RetrievedDocument] = {}
    for row in rows:
        if row.document_id not in retrieved:
            retrieved[row.document_id] = RetrievedDocument(
                document_id=row.document_id, title=row.title, passages=[]
            )
        retrieved[row.document_id].passages.append(row.text)
    return list(retrieved.values())
