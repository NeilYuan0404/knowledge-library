"""
How keeping a Markdown Document's chunks in step answers over HTTP, checked
against the chunks in the database. The rules themselves are covered against
`app.documents` and `app.indexing` in tests/test_document_indexing.py.
"""

import uuid
from collections.abc import Generator, Sequence
from contextlib import contextmanager

from fastapi.testclient import TestClient
from sqlmodel import Session, col, select

from app.api.deps import get_embedding_provider
from app.embeddings import EmbeddingFailed, FakeEmbeddingProvider
from app.main import app
from app.models import DocumentChunk
from tests.api.routes.test_documents import (
    DOCUMENTS,
    publish,
    signed_in_employee,
    workspace_with,
)


def chunks_of(db: Session, document_id: str) -> list[DocumentChunk]:
    db.expire_all()
    return list(
        db.exec(
            select(DocumentChunk)
            .where(col(DocumentChunk.document_id) == uuid.UUID(document_id))
            .order_by(col(DocumentChunk.position))
        ).all()
    )


def test_publishing_editing_and_deleting_keep_the_chunks_in_step(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)

    r = publish(client, publisher, workspace_id)
    assert r.status_code == 200
    document_id = r.json()["id"]
    chunks = chunks_of(db, document_id)
    assert [chunk.text for chunk in chunks] == ["# Hello"]
    assert [str(chunk.workspace_id) for chunk in chunks] == [workspace_id]

    r = client.patch(
        f"{DOCUMENTS}/{document_id}", headers=publisher, json={"body": "# Goodbye"}
    )
    assert r.status_code == 200
    assert [chunk.text for chunk in chunks_of(db, document_id)] == ["# Goodbye"]

    r = client.delete(f"{DOCUMENTS}/{document_id}", headers=publisher)
    assert r.status_code == 200
    assert chunks_of(db, document_id) == []


class FailingProvider(FakeEmbeddingProvider):
    def __init__(self) -> None:
        super().__init__(dimensions=8)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise EmbeddingFailed("The provider is down")


@contextmanager
def provider_down() -> Generator[None]:
    app.dependency_overrides[get_embedding_provider] = FailingProvider
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_embedding_provider)


def test_markdown_that_cannot_be_indexed_is_refused_and_changes_nothing(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)
    document_id = publish(client, publisher, workspace_id).json()["id"]

    with provider_down():
        published = publish(client, publisher, workspace_id, title="Another")
        edited = client.patch(
            f"{DOCUMENTS}/{document_id}", headers=publisher, json={"body": "# Bye"}
        )

    for r in (published, edited):
        assert r.status_code == 503
        assert r.json() == {
            "detail": "The Markdown could not be indexed for Conversations, so "
            "nothing was published or changed. Try again later."
        }

    r = client.get(f"{DOCUMENTS}/", headers=publisher)
    assert [d["title"] for d in r.json()["data"]] == ["Guide"]
    assert (
        client.get(f"{DOCUMENTS}/{document_id}", headers=publisher).json()["body"]
        == "# Hello"
    )
    assert [chunk.text for chunk in chunks_of(db, document_id)] == ["# Hello"]
