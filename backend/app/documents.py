"""
Documents: publishing them, deciding who can list and read them, and who can
change or delete them.

An Employee reads the Documents of the Workspaces they belong to; an
Administrator reads every Document (ADR 0002). Anyone publishes only into a
Workspace they belong to. The publisher changes or deletes their Document
only while they can still read it; an Administrator always can, and a change
they make to another Employee's Document names them beside the publisher. A
Document a reader cannot read is reported exactly as one that does not exist.
Reading is never recorded.

A Document is either Markdown or a file uploaded in one of the formats
`app.upload_formats` accepts; the rules above are the same for both. Markdown
is edited in place; an upload is replaced by another file, in any accepted
format, and the earlier file is not kept. A replacement may also change the
title, and the two are one change: a refused file leaves the title as it was.
An upload's bytes are loaded only to open its original, never to list or read
it.

A Document is indexed for Conversations as it is published, as its Markdown
is edited, and as its upload is replaced, in the same change; one that cannot
be indexed is neither published nor changed (see `app.indexing`). An upload's
text is extracted by its format: a file with no text, such as a scanned PDF,
is still published and read, but Conversations cannot answer from it; a file
whose text cannot be read, being damaged or locked by a password, is
refused.

Nothing here knows about HTTP; `app.api.errors` maps the refusals.
"""

import logging
import uuid
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, BinaryIO

from sqlalchemy import ColumnElement, Select, case, exists
from sqlalchemy import null as sa_null
from sqlalchemy import select as sa_select
from sqlalchemy import true as sa_true
from sqlalchemy.orm import aliased
from sqlalchemy.orm.util import AliasedClass
from sqlmodel import Session, col, func, select

from app import indexing, upload_formats
from app.core.config import settings
from app.embeddings import EmbeddingFailed, EmbeddingProvider, configured_provider
from app.models import (
    Document,
    DocumentChunk,
    DocumentCreate,
    DocumentOriginal,
    DocumentPublic,
    DocumentsPublic,
    DocumentSummary,
    DocumentUpdate,
    DocumentUpload,
    Employee,
    Workspace,
    WorkspaceMembership,
)

logger = logging.getLogger(__name__)


class DocumentRefused(Exception):
    """Something about Documents that the rules do not allow."""


class NotInWorkspace(DocumentRefused):
    """
    The publisher does not belong to the Workspace, or it does not exist. An
    Administrator is refused too: they read everywhere but publish only where
    they belong.
    """


class DocumentNotFound(DocumentRefused):
    """No such Document, or the reader cannot read it: the two look the same."""


class NotPublisher(DocumentRefused):
    """
    The Employee can read the Document but neither published it nor is an
    Administrator, so they cannot change or delete it.
    """


class NotMarkdown(DocumentRefused):
    """An uploaded Document is replaced, not edited, so it takes no Markdown."""


class NotUpload(DocumentRefused):
    """A Markdown Document is edited in place, so it takes no file to replace."""


class UnsupportedFormat(DocumentRefused):
    """The upload is in none of the formats `app.upload_formats` accepts."""


class IndexingFailed(DocumentRefused):
    """
    The Document's text could not be indexed for Conversations, so nothing was
    published or changed; trying again later may work.
    """


class UploadDamaged(DocumentRefused):
    """The upload is in an accepted format, but too broken to read its text."""


class UploadPasswordProtected(DocumentRefused):
    """The upload opens only with a password, so its text cannot be read."""


class UploadTooLarge(DocumentRefused):
    """The upload is larger than the configured limit, which it names."""

    def __init__(self, limit: int) -> None:
        super().__init__(f"An upload can be at most {_describe_size(limit)}")


@dataclass(frozen=True)
class Original:
    """The file an uploaded Document was published from, as it was uploaded."""

    filename: str
    content_type: str
    content: bytes


def publish_document(
    session: Session,
    *,
    publisher: Employee,
    document_in: DocumentCreate,
    embedder: EmbeddingProvider | None = None,
) -> DocumentPublic:
    """
    An Employee publishes Markdown into a Workspace; it is readable, and
    indexed for Conversations, at once. If it cannot be indexed, it is not
    published.
    """
    document = Document.model_validate(
        document_in, update={"publisher_id": publisher.id}
    )
    # Refused before anything is embedded, then embedded with no transaction
    # open, since the provider is a network call
    _check_membership(session, publisher=publisher, workspace_id=document.workspace_id)
    session.rollback()
    index = _embed(document_in.body, embedder)
    return _publish(session, publisher=publisher, document=document, index=index)


def upload_document(
    session: Session,
    *,
    publisher: Employee,
    workspace_id: uuid.UUID,
    title: str,
    filename: str,
    file: BinaryIO,
    embedder: EmbeddingProvider | None = None,
) -> DocumentPublic:
    """
    An Employee publishes an uploaded file into a Workspace under a title of
    their choosing; it is readable at once, opens as it was uploaded, and its
    text is indexed for Conversations. If its text cannot be read or indexed,
    it is not published.
    """
    document = Document(
        workspace_id=workspace_id, publisher_id=publisher.id, title=title
    )
    upload, text = _receive(document.id, filename=filename, file=file)
    # Refused before anything is embedded, then embedded with no transaction
    # open, since the provider is a network call
    _check_membership(session, publisher=publisher, workspace_id=workspace_id)
    session.rollback()
    index = _embed(text, embedder)
    return _publish(
        session, publisher=publisher, document=document, upload=upload, index=index
    )


def replace_original(
    session: Session,
    *,
    replacer: Employee,
    document_id: uuid.UUID,
    filename: str,
    file: BinaryIO,
    title: str | None = None,
    embedder: EmbeddingProvider | None = None,
) -> DocumentPublic:
    """
    Replace an uploaded Document's file with another, in any accepted format,
    and its title when one is given. Both are committed together with the
    new file's chunks, so a refused file, or one that cannot be indexed,
    leaves the title, file and chunks as they were. The Document keeps its
    identity, publisher and Workspace; the earlier file is not kept. An
    Administrator replacing another Employee's file is named as its changer.
    """
    # Received before anything is locked, and refused before anything is
    # embedded; then embedded with no transaction open, since the provider is
    # a network call
    received, text = _receive(document_id, filename=filename, file=file)
    _lock_upload(session, replacer=replacer, document_id=document_id)
    session.rollback()
    index = _embed(text, embedder)
    document, upload = _lock_upload(session, replacer=replacer, document_id=document_id)
    upload.sqlmodel_update(received.model_dump(exclude={"document_id"}))
    session.add(upload)
    if title is not None:
        document.title = title
    indexing.store(session, document, index)
    _name_changer(document, replacer)
    session.add(document)
    session.commit()
    return read_document(session, reader=replacer, document_id=document_id)


def change_document(
    session: Session,
    *,
    editor: Employee,
    document_id: uuid.UUID,
    document_in: DocumentUpdate,
    embedder: EmbeddingProvider | None = None,
) -> DocumentPublic:
    """
    Change a Document's title, or a Markdown Document's Markdown, in place.
    New Markdown is indexed for Conversations in the same change, so if it
    cannot be indexed nothing changes. An Administrator changing another
    Employee's Document is named as its changer; the publisher stays who they
    were.
    """
    changes = document_in.model_dump(exclude_none=True)
    index = None
    if document_in.body is not None:
        # Refused before anything is embedded, then embedded with no
        # transaction open, since the provider is a network call
        _lock_markdown(session, editor=editor, document_id=document_id)
        session.rollback()
        index = _embed(document_in.body, embedder)
    document = (
        _lock_markdown(session, editor=editor, document_id=document_id)
        if index is not None
        else _lock_changeable(session, changer=editor, document_id=document_id)
    )
    document.sqlmodel_update(changes)
    if index is not None:
        indexing.store(session, document, index)
    # Only a change that changes something names the Administrator
    if changes:
        _name_changer(document, editor)
    session.add(document)
    session.commit()
    return read_document(session, reader=editor, document_id=document_id)


def delete_document(
    session: Session, *, deleter: Employee, document_id: uuid.UUID
) -> None:
    document = _lock_changeable(session, changer=deleter, document_id=document_id)
    session.delete(document)
    session.commit()


def list_documents(
    session: Session, *, reader: Employee, skip: int = 0, limit: int = 100
) -> DocumentsPublic:
    """The Documents the reader can read, newest first, without their bodies."""
    # A summary is plain columns rather than ORM objects, so it is run on the
    # session's connection, in the same transaction.
    readable = _readable_by(reader)
    count = (
        session.connection()
        .execute(sa_select(func.count()).select_from(readable.subquery()))
        .scalar_one()
    )
    rows = (
        session.connection()
        .execute(
            readable.order_by(col(Document.created_at).desc(), col(Document.id))
            .offset(skip)
            .limit(limit)
        )
        .all()
    )
    return DocumentsPublic(
        data=[DocumentSummary.model_validate(row._mapping) for row in rows],
        count=count,
    )


def read_document(
    session: Session, *, reader: Employee, document_id: uuid.UUID
) -> DocumentPublic:
    changer = aliased(Employee)
    row = (
        session.connection()
        .execute(
            _readable_by(reader)
            .add_columns(
                col(Document.body),
                # What the original is, but not its bytes
                col(DocumentUpload.filename),
                col(DocumentUpload.content_type),
                col(DocumentUpload.size),
                _searchable().label("searchable"),
                _named(changer).label("changed_by_administrator"),
                # Whoever can read the Document they published still belongs
                # to its Workspace, so they may change it
                (
                    col(Document.publisher_id) == reader.id
                    if not reader.is_administrator
                    else sa_true()
                ).label("can_change"),
            )
            .outerjoin(
                changer,
                col(changer.id) == col(Document.changed_by_administrator_id),
            )
            .outerjoin(
                DocumentUpload,
                col(DocumentUpload.document_id) == col(Document.id),
            )
            .where(col(Document.id) == document_id)
        )
        .first()
    )
    if row is None:
        raise DocumentNotFound
    fields = dict(row._mapping)
    filename = fields.pop("filename")
    content_type = fields.pop("content_type")
    size = fields.pop("size")
    original = (
        DocumentOriginal(filename=filename, content_type=content_type, size=size)
        if filename is not None
        else None
    )
    return DocumentPublic.model_validate({**fields, "original": original})


def open_original(
    session: Session, *, reader: Employee, document_id: uuid.UUID
) -> Original:
    """The uploaded file of a Document the reader can read, byte for byte."""
    row = (
        session.connection()
        .execute(
            _readable_by(reader)
            .with_only_columns(
                col(DocumentUpload.filename),
                col(DocumentUpload.content_type),
                col(DocumentUpload.content),
            )
            .join(DocumentUpload, col(DocumentUpload.document_id) == col(Document.id))
            .where(col(Document.id) == document_id)
        )
        .first()
    )
    # Markdown has no original to open, so it answers like a missing upload
    if row is None:
        raise DocumentNotFound
    return Original(
        filename=row.filename, content_type=row.content_type, content=row.content
    )


def _publish(
    session: Session,
    *,
    publisher: Employee,
    document: Document,
    upload: DocumentUpload | None = None,
    index: indexing.Index | None = None,
) -> DocumentPublic:
    # Holding the membership row until the commit makes a removal from the
    # Workspace wait, so nobody publishes into one they were just removed from.
    _check_membership(
        session, publisher=publisher, workspace_id=document.workspace_id, lock=True
    )
    session.add(document)
    if upload is not None:
        # The Document row must exist before the row that refers to it
        session.flush()
        session.add(upload)
    if index is not None:
        indexing.store(session, document, index)
    session.commit()
    return read_document(session, reader=publisher, document_id=document.id)


def _check_membership(
    session: Session,
    *,
    publisher: Employee,
    workspace_id: uuid.UUID,
    lock: bool = False,
) -> None:
    """Refuse a publisher who does not belong to the Workspace."""
    statement = select(WorkspaceMembership).where(
        col(WorkspaceMembership.workspace_id) == workspace_id,
        col(WorkspaceMembership.employee_id) == publisher.id,
    )
    if lock:
        statement = statement.with_for_update(read=True)
    if session.exec(statement).first() is None:
        session.rollback()
        raise NotInWorkspace


def _embed(text: str, embedder: EmbeddingProvider | None) -> indexing.Index:
    """
    Index a Document's text with no transaction open, or refuse it if that
    fails.
    """
    try:
        return indexing.embed(text, embedder=embedder or configured_provider())
    except EmbeddingFailed:
        logger.exception("Could not index a Document's text")
        raise IndexingFailed


def _lock_changeable(
    session: Session, *, changer: Employee, document_id: uuid.UUID
) -> Document:
    """
    The Document, locked until the commit, if the changer may change or delete
    it.

    A publisher's membership is held FOR SHARE as well, so a removal from the
    Workspace waits rather than slipping in between the check and the change.
    """
    document = session.exec(
        select(Document).where(col(Document.id) == document_id).with_for_update()
    ).first()
    if document is None:
        session.rollback()
        raise DocumentNotFound
    if changer.is_administrator:
        return document
    membership = session.exec(
        select(WorkspaceMembership)
        .where(
            col(WorkspaceMembership.workspace_id) == document.workspace_id,
            col(WorkspaceMembership.employee_id) == changer.id,
        )
        .with_for_update(read=True)
    ).first()
    if membership is None:
        session.rollback()
        raise DocumentNotFound
    if document.publisher_id != changer.id:
        session.rollback()
        raise NotPublisher
    return document


def _lock_markdown(
    session: Session, *, editor: Employee, document_id: uuid.UUID
) -> Document:
    """The Document, locked like `_lock_changeable`, if it is also Markdown."""
    document = _lock_changeable(session, changer=editor, document_id=document_id)
    if document.body is None:
        session.rollback()
        raise NotMarkdown
    return document


def _lock_upload(
    session: Session, *, replacer: Employee, document_id: uuid.UUID
) -> tuple[Document, DocumentUpload]:
    """
    The Document, locked like `_lock_changeable`, and its upload, if it is
    one.
    """
    document = _lock_changeable(session, changer=replacer, document_id=document_id)
    upload = session.get(DocumentUpload, document_id)
    if upload is None:
        session.rollback()
        raise NotUpload
    return document, upload


def _searchable() -> ColumnElement[bool | None]:
    """
    Whether Conversations can answer from the Document: whether its text was
    indexed into any chunk. Unknown until it is first indexed.
    """
    return case(
        (col(Document.indexed_with).is_(None), sa_null()),
        else_=exists().where(col(DocumentChunk.document_id) == col(Document.id)),
    )


def _name_changer(document: Document, changer: Employee) -> None:
    """Name an Administrator who changes another Employee's Document."""
    if changer.id != document.publisher_id:
        document.changed_by_administrator_id = changer.id


def _readable_by(reader: Employee) -> Select[Any]:
    """
    Select a summary of each Document the reader can read, naming its
    Workspace and its publisher.

    Who can read is part of the query rather than checked afterwards, so a
    Document the reader cannot read is never loaded at all.
    """
    return (
        sa_select(
            col(Document.id),
            col(Document.title),
            col(Document.workspace_id),
            col(Workspace.name).label("workspace_name"),
            _named(Employee).label("publisher"),
            col(Document.created_at),
        )
        .join(Workspace, col(Workspace.id) == col(Document.workspace_id))
        .join(Employee, col(Employee.id) == col(Document.publisher_id))
        .where(readable_by(reader))
    )


def readable_by(reader: Employee) -> ColumnElement[bool]:
    """
    A condition on `Document` that holds for the Documents the reader can
    read right now: every Document for an Administrator, otherwise those of
    the Workspaces they belong to. Any query that loads Documents, or what
    was made from them, for a reader puts it in its WHERE clause.
    """
    if reader.is_administrator:
        return sa_true()
    return col(Document.workspace_id).in_(
        select(WorkspaceMembership.workspace_id).where(
            col(WorkspaceMembership.employee_id) == reader.id
        )
    )


def _named(employee: type[Employee] | AliasedClass[Employee]) -> ColumnElement[str]:
    """An Employee as a Document names them: by name, or by email if they set none."""
    return func.coalesce(func.nullif(employee.full_name, ""), employee.email)


def _receive(
    document_id: uuid.UUID, *, filename: str, file: BinaryIO
) -> tuple[DocumentUpload, str]:
    """
    The upload of a Document, if it is in an accepted format and size, and
    its text, if that can be read.
    """
    max_bytes = settings.DOCUMENT_UPLOAD_MAX_BYTES
    # One byte past the limit is enough to know it is too large
    content = file.read(max_bytes + 1)
    if len(content) > max_bytes:
        raise UploadTooLarge(max_bytes)
    filename = _base_name(filename)
    try:
        upload_format = upload_formats.recognize(filename, content)
        if upload_format is None:
            raise UnsupportedFormat
        text = upload_format.extract_text(content)
    except upload_formats.PasswordProtected:
        raise UploadPasswordProtected
    except upload_formats.Damaged:
        raise UploadDamaged
    upload = DocumentUpload(
        document_id=document_id,
        filename=filename,
        content_type=upload_format.content_type,
        size=len(content),
        content=content,
    )
    return upload, text


def _base_name(filename: str) -> str:
    """
    The file's own name, without any folders a browser sent along, shortened
    to fit while keeping its extension.
    """
    name = PurePosixPath(filename.replace("\\", "/")).name
    suffix = PurePosixPath(name).suffix
    if len(name) <= 255:
        return name
    return name[: 255 - len(suffix)] + suffix


def _describe_size(size: int) -> str:
    for unit, factor in (("MB", 1024 * 1024), ("KB", 1024)):
        if size % factor == 0:
            return f"{size // factor} {unit}"
    return f"{size} bytes"
