"""
How keeping a Document's chunks in step answers over HTTP, checked
against the chunks in the database. The rules themselves are covered against
`app.documents` and `app.indexing` in tests/test_document_indexing.py.
"""

import uuid
from collections.abc import Generator, Sequence
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response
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
from tests.utils.uploads import ENCRYPTED_DOCX, HANDBOOK_PDF_TEXT, sample

PASSWORD_PROTECTED = (
    "The file is protected by a password, so its text cannot be read. Remove "
    "the password and upload it again; nothing was published or changed."
)
DAMAGED = (
    "The file could not be read, so it may be damaged; nothing was published "
    "or changed."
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
            "detail": "The Document could not be indexed for Conversations, so "
            "nothing was published or changed. Try again later."
        }

    r = client.get(f"{DOCUMENTS}/", headers=publisher)
    assert [d["title"] for d in r.json()["data"]] == ["Guide"]
    assert (
        client.get(f"{DOCUMENTS}/{document_id}", headers=publisher).json()["body"]
        == "# Hello"
    )
    assert [chunk.text for chunk in chunks_of(db, document_id)] == ["# Hello"]


def upload_sample(
    client: TestClient, headers: dict[str, str], workspace_id: str, name: str
) -> Response:
    return client.post(
        f"{DOCUMENTS}/upload",
        headers=headers,
        data={"workspace_id": workspace_id, "title": "Handbook"},
        files={"file": (name, sample(name), "application/octet-stream")},
    )


def test_uploading_and_replacing_keep_the_chunks_in_step_with_the_file(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)

    r = upload_sample(client, publisher, workspace_id, "handbook.pdf")
    assert r.status_code == 200
    assert r.json()["searchable"] is True
    document_id = r.json()["id"]
    assert [chunk.text for chunk in chunks_of(db, document_id)] == [HANDBOOK_PDF_TEXT]

    r = client.put(
        f"{DOCUMENTS}/{document_id}/original",
        headers=publisher,
        files={"file": ("scan.pdf", sample("scan.pdf"), "application/pdf")},
    )
    assert r.status_code == 200
    assert r.json()["searchable"] is False
    assert chunks_of(db, document_id) == []

    r = client.delete(f"{DOCUMENTS}/{document_id}", headers=publisher)
    assert r.status_code == 200
    assert chunks_of(db, document_id) == []


def test_an_upload_with_no_text_is_published_opened_and_shown_unsearchable(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    colleague_id, colleague = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id, colleague_id)

    r = upload_sample(client, publisher, workspace_id, "scan.pdf")
    assert r.status_code == 200
    document_id = r.json()["id"]

    r = client.get(f"{DOCUMENTS}/{document_id}", headers=colleague)
    assert r.status_code == 200
    assert r.json()["searchable"] is False
    r = client.get(f"{DOCUMENTS}/{document_id}/original", headers=colleague)
    assert r.status_code == 200
    assert r.content == sample("scan.pdf")


def test_markdown_is_shown_searchable(client: TestClient, db: Session) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    r = publish(client, publisher, workspace_with(client, publisher_id))

    assert r.json()["searchable"] is True


@pytest.mark.parametrize(
    ("filename", "content", "detail"),
    [
        ("locked.pdf", sample("protected.pdf"), PASSWORD_PROTECTED),
        ("locked.docx", ENCRYPTED_DOCX, PASSWORD_PROTECTED),
        ("broken.pdf", sample("handbook.pdf")[:1000], DAMAGED),
    ],
)
def test_an_unreadable_upload_or_replacement_is_refused_telling_why(
    client: TestClient, db: Session, filename: str, content: bytes, detail: str
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)
    document_id = upload_sample(client, publisher, workspace_id, "handbook.pdf").json()[
        "id"
    ]

    uploaded = client.post(
        f"{DOCUMENTS}/upload",
        headers=publisher,
        data={"workspace_id": workspace_id, "title": "Locked"},
        files={"file": (filename, content, "application/octet-stream")},
    )
    replaced = client.put(
        f"{DOCUMENTS}/{document_id}/original",
        headers=publisher,
        files={"file": (filename, content, "application/octet-stream")},
    )

    for r in (uploaded, replaced):
        assert (r.status_code, r.json()) == (422, {"detail": detail})
    r = client.get(f"{DOCUMENTS}/", headers=publisher)
    assert [d["title"] for d in r.json()["data"]] == ["Handbook"]
    assert [chunk.text for chunk in chunks_of(db, document_id)] == [HANDBOOK_PDF_TEXT]


def test_an_upload_that_cannot_be_indexed_is_refused_and_publishes_nothing(
    client: TestClient, db: Session
) -> None:
    publisher_id, publisher = signed_in_employee(client, db)
    workspace_id = workspace_with(client, publisher_id)

    with provider_down():
        r = upload_sample(client, publisher, workspace_id, "handbook.pdf")

    assert r.status_code == 503
    assert client.get(f"{DOCUMENTS}/", headers=publisher).json()["count"] == 0
