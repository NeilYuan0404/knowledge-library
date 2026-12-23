"""
How alike each question is to the Documents' chunks, to choose
`ANSWER_MIN_SIMILARITY` from: run it with questions the Documents answer and
questions they do not, and pick a threshold above the best match of the
second kind and below the best match of the first.

    python -m app.similarity_report "How much holiday do I get?" ...

It compares every Document indexed with the configured embedding model,
whoever can read it, and prints only titles and similarities, never text.
"""

import sys

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import Float, literal
from sqlalchemy import select as sa_select
from sqlmodel import Session, col

from app import indexing, retrieval
from app.core.config import settings
from app.core.db import engine
from app.embeddings import configured_provider
from app.models import Document, DocumentChunk

# How many of the best chunks to show for each question
SHOWN = 5


def main(questions: list[str]) -> int:
    if not questions:
        sys.stderr.write(__doc__ or "")
        return 2
    embedder = configured_provider()
    sys.stdout.write(
        f"{embedder.model}; ANSWER_MIN_SIMILARITY is now "
        f"{settings.ANSWER_MIN_SIMILARITY}\n\n"
    )
    with Session(engine) as session:
        for question in questions:
            embedding = retrieval.embed_question(question, embedder=embedder)
            similarity = 1 - col(DocumentChunk.embedding).op("<=>", return_type=Float)(
                literal(embedding, type_=VECTOR())
            )
            rows = session.connection().execute(
                sa_select(similarity.label("similarity"), col(Document.title))
                .join(Document, col(Document.id) == col(DocumentChunk.document_id))
                .where(col(Document.indexed_with) == indexing.version(embedder))
                .order_by(similarity.desc())
                .limit(SHOWN)
            )
            sys.stdout.write(f"{question}\n")
            for row in rows:
                sys.stdout.write(f"  {row.similarity:.3f}  {row.title}\n")
            sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
