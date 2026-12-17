"""
Keeping a Markdown Document's chunks in step with it, through `app.documents`
and `app.indexing` against Postgres.
"""

import io
import uuid
from collections.abc import Sequence

import pypdf
import pytest
from sqlmodel import Session, col, select

from app import documents, indexing, upload_formats
from app.embeddings import EmbeddingFailed, EmbeddingProvider, FakeEmbeddingProvider
from app.models import (
    Document,
    DocumentChunk,
    DocumentCreate,
    DocumentPublic,
    DocumentUpdate,
    DocumentUpload,
    Employee,
    Workspace,
)
from tests.test_documents import make_workspace
from tests.utils.employee import create_random_employee
from tests.utils.uploads import (
    DOCX_WITHOUT_XML,
    ENCRYPTED_DOCX,
    HANDBOOK_PDF_TEXT,
    sample,
)

PROVIDER = FakeEmbeddingProvider(dimensions=8)


def pdf_without_pages() -> bytes:
    """A PDF that opens but holds no page: broken, not merely without text."""
    out = io.BytesIO()
    pypdf.PdfWriter().write(out)
    return out.getvalue()


def chunks_of(db: Session, document_id: uuid.UUID) -> list[DocumentChunk]:
    db.expire_all()
    return list(
        db.exec(
            select(DocumentChunk)
            .where(col(DocumentChunk.document_id) == document_id)
            .order_by(col(DocumentChunk.position))
        ).all()
    )


def texts_of(db: Session, document_id: uuid.UUID) -> list[str]:
    return [chunk.text for chunk in chunks_of(db, document_id)]


def markdown(workspace: Workspace, body: str) -> DocumentCreate:
    return DocumentCreate(workspace_id=workspace.id, title="Holidays", body=body)


def test_publishing_markdown_stores_its_chunks_embedded_and_tagged(
    db: Session,
) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)
    body = "# Holidays\n\nAsk your manager.\n\n" + "More detail. " * 300

    published = documents.publish_document(
        db,
        publisher=publisher,
        document_in=markdown(workspace, body),
        embedder=PROVIDER,
    )

    chunks = chunks_of(db, published.id)
    assert len(chunks) > 1
    assert chunks[0].text == "# Holidays\n\nAsk your manager."
    assert [chunk.position for chunk in chunks] == list(range(len(chunks)))
    assert {chunk.workspace_id for chunk in chunks} == {workspace.id}
    for chunk in chunks:
        # Stored as single precision, so compared approximately
        assert chunk.embedding == pytest.approx(
            PROVIDER.embed([chunk.text])[0], rel=1e-6
        )


def published(db: Session, body: str = "Ask your manager.") -> DocumentPublic:
    publisher = create_random_employee(db)
    return documents.publish_document(
        db,
        publisher=publisher,
        document_in=markdown(make_workspace(db, publisher), body),
        embedder=PROVIDER,
    )


def publisher_of(db: Session, document: DocumentPublic) -> Employee:
    return db.exec(
        select(Employee).where(col(Employee.email) == document.publisher)
    ).one()


def test_editing_the_markdown_replaces_every_chunk(db: Session) -> None:
    document = published(db, "Old policy: ask HR.\n\n" + "Old detail. " * 300)

    documents.change_document(
        db,
        editor=publisher_of(db, document),
        document_id=document.id,
        document_in=DocumentUpdate(body="New policy: ask your manager."),
        embedder=PROVIDER,
    )

    # None of the old text is left to retrieve
    assert texts_of(db, document.id) == ["New policy: ask your manager."]


class CountingProvider(FakeEmbeddingProvider):
    def __init__(self) -> None:
        super().__init__(dimensions=PROVIDER.dimensions)
        self.calls = 0

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls += 1
        return super().embed(texts)


def test_retitling_keeps_the_chunks_without_embedding_again(db: Session) -> None:
    document = published(db, "Ask your manager.")
    before = chunks_of(db, document.id)
    provider = CountingProvider()

    documents.change_document(
        db,
        editor=publisher_of(db, document),
        document_id=document.id,
        document_in=DocumentUpdate(title="Leave"),
        embedder=provider,
    )

    assert provider.calls == 0
    assert [chunk.id for chunk in chunks_of(db, document.id)] == [
        chunk.id for chunk in before
    ]


class FailingProvider(FakeEmbeddingProvider):
    def __init__(self) -> None:
        super().__init__(dimensions=PROVIDER.dimensions)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        raise EmbeddingFailed("The provider is down")


class ShortChangingProvider(FakeEmbeddingProvider):
    """Answers with fewer vectors than it was given texts."""

    def __init__(self) -> None:
        super().__init__(dimensions=PROVIDER.dimensions)

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        return super().embed(texts)[:-1]


@pytest.mark.parametrize("provider", [FailingProvider(), ShortChangingProvider()])
def test_markdown_that_cannot_be_indexed_is_not_published(
    db: Session, provider: EmbeddingProvider
) -> None:
    publisher = create_random_employee(db)
    workspace = make_workspace(db, publisher)

    with pytest.raises(documents.IndexingFailed):
        documents.publish_document(
            db,
            publisher=publisher,
            document_in=markdown(workspace, "Ask your manager."),
            embedder=provider,
        )

    assert documents.list_documents(db, reader=publisher).count == 0
    db.expire_all()
    assert (
        db.exec(
            select(DocumentChunk).where(col(DocumentChunk.workspace_id) == workspace.id)
        ).all()
        == []
    )


@pytest.mark.parametrize("provider", [FailingProvider(), ShortChangingProvider()])
def test_markdown_edit_that_cannot_be_indexed_changes_nothing(
    db: Session, provider: EmbeddingProvider
) -> None:
    document = published(db, "Old policy: ask HR.")

    with pytest.raises(documents.IndexingFailed):
        documents.change_document(
            db,
            editor=publisher_of(db, document),
            document_id=document.id,
            document_in=DocumentUpdate(title="New", body="New policy."),
            embedder=provider,
        )

    publisher = publisher_of(db, document)
    read = documents.read_document(db, reader=publisher, document_id=document.id)
    assert (read.title, read.body) == ("Holidays", "Old policy: ask HR.")
    assert texts_of(db, document.id) == ["Old policy: ask HR."]


def test_a_refused_publish_or_edit_embeds_nothing(db: Session) -> None:
    outsider = create_random_employee(db)
    document = published(db)
    provider = CountingProvider()

    with pytest.raises(documents.NotInWorkspace):
        documents.publish_document(
            db,
            publisher=outsider,
            document_in=DocumentCreate(
                workspace_id=document.workspace_id, title="Mine", body="Text"
            ),
            embedder=provider,
        )
    with pytest.raises(documents.DocumentNotFound):
        documents.change_document(
            db,
            editor=outsider,
            document_id=document.id,
            document_in=DocumentUpdate(body="Text"),
            embedder=provider,
        )

    assert provider.calls == 0


def test_deleting_a_document_deletes_its_chunks(db: Session) -> None:
    document = published(db, "Ask your manager.")
    assert texts_of(db, document.id) != []

    documents.delete_document(
        db, deleter=publisher_of(db, document), document_id=document.id
    )

    assert texts_of(db, document.id) == []


def published_before_indexing(db: Session, body: str) -> Document:
    """A Markdown Document as it was stored before Documents were indexed."""
    publisher = create_random_employee(db)
    document = Document(
        workspace_id=make_workspace(db, publisher).id,
        publisher_id=publisher.id,
        title="Old",
        body=body,
    )
    db.add(document)
    db.commit()
    db.refresh(document)
    return document


def uploaded_before_indexing(db: Session, filename: str, content: bytes) -> Document:
    """An uploaded Document as it was stored before uploads were indexed."""
    publisher = create_random_employee(db)
    document = Document(
        workspace_id=make_workspace(db, publisher).id,
        publisher_id=publisher.id,
        title="Old upload",
    )
    db.add(document)
    db.flush()
    db.add(
        DocumentUpload(
            document_id=document.id,
            filename=filename,
            content_type=upload_formats.PDF.content_type
            if filename.endswith(".pdf")
            else upload_formats.DOCX.content_type,
            size=len(content),
            content=content,
        )
    )
    db.commit()
    db.refresh(document)
    return document


def test_indexing_pending_documents_indexes_those_never_indexed_once(
    db: Session,
) -> None:
    document = published_before_indexing(db, "Ask your manager.")
    upload = uploaded_before_indexing(db, "handbook.pdf", sample("handbook.pdf"))
    scan = uploaded_before_indexing(db, "scan.pdf", sample("scan.pdf"))
    # Accepted before damaged files were refused: it is kept, unsearchable
    damaged = uploaded_before_indexing(db, "old.pdf", b"%PDF-1.4 damaged")

    report = indexing.index_pending(db, embedder=PROVIDER)

    assert {document.id, upload.id, scan.id, damaged.id} <= set(report.indexed)
    assert report.failed == []
    assert texts_of(db, document.id) == ["Ask your manager."]
    assert texts_of(db, upload.id) == [HANDBOOK_PDF_TEXT]
    for unsearchable in (scan, damaged):
        assert texts_of(db, unsearchable.id) == []
        read = documents.read_document(
            db, reader=publisher_of_id(db, unsearchable), document_id=unsearchable.id
        )
        assert read.searchable is False
    # Nothing is left to do, so running it again indexes nothing
    assert indexing.index_pending(db, embedder=PROVIDER).indexed == []


def publisher_of_id(db: Session, document: Document) -> Employee:
    return db.exec(
        select(Employee).where(col(Employee.id) == document.publisher_id)
    ).one()


def test_changing_the_embedding_model_indexes_every_document_again(
    db: Session,
) -> None:
    document = published(db, "Ask your manager.")
    larger = FakeEmbeddingProvider(dimensions=16)

    report = indexing.index_pending(db, embedder=larger)

    assert document.id in report.indexed
    chunks = chunks_of(db, document.id)
    assert [chunk.text for chunk in chunks] == ["Ask your manager."]
    assert [len(chunk.embedding) for chunk in chunks] == [16]


class FailingOnProvider(FakeEmbeddingProvider):
    """A newer model that fails on any text containing a given word."""

    def __init__(self, word: str) -> None:
        super().__init__(dimensions=32)
        self.word = word

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if any(self.word in text for text in texts):
            raise EmbeddingFailed("The provider is down")
        return super().embed(texts)


def test_a_document_the_provider_fails_on_keeps_its_chunks_and_the_rest_go_ahead(
    db: Session,
) -> None:
    failing = published(db, "Fails here.")
    succeeding = published_before_indexing(db, "Works here.")
    provider = FailingOnProvider("Fails")

    report = indexing.index_pending(db, embedder=provider)

    assert failing.id in report.failed
    assert succeeding.id in report.indexed
    chunks = chunks_of(db, failing.id)
    assert [chunk.text for chunk in chunks] == ["Fails here."]
    assert [len(chunk.embedding) for chunk in chunks] == [PROVIDER.dimensions]
    assert texts_of(db, succeeding.id) == ["Works here."]


def test_changing_how_markdown_is_chunked_indexes_every_document_again(
    db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = published(db, "Ask your manager.")
    monkeypatch.setattr(indexing, "CHUNKING", "a newer chunking")

    assert document.id in indexing.index_pending(db, embedder=PROVIDER).indexed


def uploaded(
    db: Session,
    filename: str,
    content: bytes,
    *,
    embedder: EmbeddingProvider = PROVIDER,
) -> DocumentPublic:
    publisher = create_random_employee(db)
    return documents.upload_document(
        db,
        publisher=publisher,
        workspace_id=make_workspace(db, publisher).id,
        title="Handbook",
        filename=filename,
        file=io.BytesIO(content),
        embedder=embedder,
    )


def test_uploading_a_pdf_stores_chunks_of_its_text(db: Session) -> None:
    document = uploaded(db, "handbook.pdf", sample("handbook.pdf"))

    chunks = chunks_of(db, document.id)
    assert [chunk.text for chunk in chunks] == [HANDBOOK_PDF_TEXT]
    assert {chunk.workspace_id for chunk in chunks} == {document.workspace_id}
    assert document.searchable is True


def test_uploading_a_docx_stores_chunks_of_its_paragraphs_and_tables(
    db: Session,
) -> None:
    document = uploaded(db, "handbook.docx", sample("handbook.docx"))

    assert texts_of(db, document.id) == [
        "Expenses policy\n\n"
        "Receipts for travel expenses are filed within thirty days.\n\n"
        "Item\n\nLimit\n\nHotel\n\nNinety euros"
    ]
    assert document.searchable is True


def test_an_upload_with_no_text_is_published_but_not_searchable(
    db: Session,
) -> None:
    document = uploaded(db, "scan.pdf", sample("scan.pdf"))

    assert texts_of(db, document.id) == []
    assert document.searchable is False
    read = documents.read_document(
        db, reader=publisher_of(db, document), document_id=document.id
    )
    assert read.original is not None
    assert read.searchable is False


def test_an_upload_opening_with_no_password_is_indexed(db: Session) -> None:
    document = uploaded(db, "restricted.pdf", sample("restricted.pdf"))

    assert texts_of(db, document.id) == [HANDBOOK_PDF_TEXT]


def test_a_pdf_page_that_cannot_be_read_does_not_cost_the_other_pages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    extract = pypdf.PageObject.extract_text
    calls = 0

    def fail_first(page: pypdf.PageObject, *args: object, **kwargs: object) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise ValueError("bad page")
        return extract(page, *args, **kwargs)

    writer = pypdf.PdfWriter()
    reader = pypdf.PdfReader(io.BytesIO(sample("handbook.pdf")))
    writer.add_page(reader.pages[0])
    writer.add_page(reader.pages[0])
    out = io.BytesIO()
    writer.write(out)
    monkeypatch.setattr(pypdf.PageObject, "extract_text", fail_first)

    assert upload_formats.PDF.extract_text(out.getvalue()) == HANDBOOK_PDF_TEXT


@pytest.mark.parametrize(
    ("filename", "content", "refusal"),
    [
        ("locked.pdf", sample("protected.pdf"), documents.UploadPasswordProtected),
        ("locked.docx", ENCRYPTED_DOCX, documents.UploadPasswordProtected),
        ("broken.pdf", sample("handbook.pdf")[:1000], documents.UploadDamaged),
        ("broken.docx", DOCX_WITHOUT_XML, documents.UploadDamaged),
        ("empty.pdf", pdf_without_pages(), documents.UploadDamaged),
    ],
)
def test_an_upload_whose_text_cannot_be_read_is_refused_and_embeds_nothing(
    db: Session, filename: str, content: bytes, refusal: type[Exception]
) -> None:
    publisher = create_random_employee(db)
    provider = CountingProvider()

    with pytest.raises(refusal):
        documents.upload_document(
            db,
            publisher=publisher,
            workspace_id=make_workspace(db, publisher).id,
            title="Locked",
            filename=filename,
            file=io.BytesIO(content),
            embedder=provider,
        )

    assert documents.list_documents(db, reader=publisher).count == 0
    assert provider.calls == 0


def replace(
    db: Session,
    document: DocumentPublic,
    filename: str,
    content: bytes,
    *,
    embedder: EmbeddingProvider = PROVIDER,
) -> DocumentPublic:
    return documents.replace_original(
        db,
        replacer=publisher_of(db, document),
        document_id=document.id,
        filename=filename,
        file=io.BytesIO(content),
        title="Replaced",
        embedder=embedder,
    )


def test_replacing_an_upload_replaces_every_chunk(db: Session) -> None:
    document = uploaded(db, "handbook.pdf", sample("handbook.pdf"))

    replaced = replace(db, document, "handbook.docx", sample("handbook.docx"))

    texts = texts_of(db, document.id)
    assert len(texts) == 1
    assert texts[0].startswith("Expenses policy")
    assert replaced.searchable is True

    replaced = replace(db, document, "scan.pdf", sample("scan.pdf"))

    # None of the old text is left to retrieve
    assert texts_of(db, document.id) == []
    assert replaced.searchable is False


@pytest.mark.parametrize("provider", [FailingProvider(), ShortChangingProvider()])
def test_a_replacement_that_cannot_be_indexed_changes_nothing(
    db: Session, provider: EmbeddingProvider
) -> None:
    document = uploaded(db, "handbook.pdf", sample("handbook.pdf"))

    with pytest.raises(documents.IndexingFailed):
        replace(
            db, document, "handbook.docx", sample("handbook.docx"), embedder=provider
        )

    publisher = publisher_of(db, document)
    read = documents.read_document(db, reader=publisher, document_id=document.id)
    assert read.title == "Handbook"
    assert read.original is not None and read.original.filename == "handbook.pdf"
    assert texts_of(db, document.id) == [HANDBOOK_PDF_TEXT]


def test_a_refused_replacement_embeds_nothing(db: Session) -> None:
    document = uploaded(db, "handbook.pdf", sample("handbook.pdf"))
    markdown_document = published(db)
    outsider = create_random_employee(db)
    provider = CountingProvider()

    with pytest.raises(documents.DocumentNotFound):
        documents.replace_original(
            db,
            replacer=outsider,
            document_id=document.id,
            filename="handbook.docx",
            file=io.BytesIO(sample("handbook.docx")),
            embedder=provider,
        )
    with pytest.raises(documents.NotUpload):
        replace(
            db,
            markdown_document,
            "handbook.docx",
            sample("handbook.docx"),
            embedder=provider,
        )
    with pytest.raises(documents.UploadPasswordProtected):
        replace(db, document, "locked.pdf", sample("protected.pdf"), embedder=provider)

    assert provider.calls == 0
    assert texts_of(db, document.id) == [HANDBOOK_PDF_TEXT]


def test_deleting_an_upload_deletes_its_chunks(db: Session) -> None:
    document = uploaded(db, "handbook.pdf", sample("handbook.pdf"))

    documents.delete_document(
        db, deleter=publisher_of(db, document), document_id=document.id
    )

    assert texts_of(db, document.id) == []
