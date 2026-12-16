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

Nothing here knows about HTTP; `app.api.errors` maps the refusals.
"""

import uuid
from typing import Any

from sqlalchemy import ColumnElement, Select
from sqlalchemy import select as sa_select
from sqlalchemy import true as sa_true
from sqlalchemy.orm import aliased
from sqlalchemy.orm.util import AliasedClass
from sqlmodel import Session, col, func, select

from app.models import (
    Document,
    DocumentCreate,
    DocumentPublic,
    DocumentsPublic,
    DocumentSummary,
    DocumentUpdate,
    Employee,
    Workspace,
    WorkspaceMembership,
)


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


def publish_document(
    session: Session, *, publisher: Employee, document_in: DocumentCreate
) -> DocumentPublic:
    """An Employee publishes Markdown into a Workspace; it is readable at once."""
    # Holding the membership row until the commit makes a removal from the
    # Workspace wait, so nobody publishes into one they were just removed from.
    membership = session.exec(
        select(WorkspaceMembership)
        .where(
            col(WorkspaceMembership.workspace_id) == document_in.workspace_id,
            col(WorkspaceMembership.employee_id) == publisher.id,
        )
        .with_for_update(read=True)
    ).first()
    if membership is None:
        session.rollback()
        raise NotInWorkspace
    document = Document.model_validate(
        document_in, update={"publisher_id": publisher.id}
    )
    session.add(document)
    session.commit()
    return read_document(session, reader=publisher, document_id=document.id)


def change_document(
    session: Session,
    *,
    editor: Employee,
    document_id: uuid.UUID,
    document_in: DocumentUpdate,
) -> DocumentPublic:
    """
    Change a Markdown Document's title or Markdown in place. An Administrator
    changing another Employee's Document is named as its changer; the
    publisher stays who they were.
    """
    document = _lock_changeable(session, changer=editor, document_id=document_id)
    changes = document_in.model_dump(exclude_none=True)
    document.sqlmodel_update(changes)
    # Only a change that changes something names the Administrator
    if changes and editor.id != document.publisher_id:
        document.changed_by_administrator_id = editor.id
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
            .where(col(Document.id) == document_id)
        )
        .first()
    )
    if row is None:
        raise DocumentNotFound
    return DocumentPublic.model_validate(row._mapping)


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


def _readable_by(reader: Employee) -> Select[Any]:
    """
    Select a summary of each Document the reader can read, naming its
    Workspace and its publisher.

    Membership is part of the query rather than checked afterwards, so a
    Document the reader cannot read is never loaded at all.
    """
    statement: Select[Any] = (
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
    )
    if reader.is_administrator:
        return statement
    return statement.join(
        WorkspaceMembership,
        (col(WorkspaceMembership.workspace_id) == col(Document.workspace_id))
        & (col(WorkspaceMembership.employee_id) == reader.id),
    )


def _named(employee: type[Employee] | AliasedClass[Employee]) -> ColumnElement[str]:
    """An Employee as a Document names them: by name, or by email if they set none."""
    return func.coalesce(func.nullif(employee.full_name, ""), employee.email)
