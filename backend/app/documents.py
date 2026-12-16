"""
Documents: publishing them, and deciding who can list and read them.

An Employee reads the Documents of the Workspaces they belong to; an
Administrator reads every Document (ADR 0002). Anyone publishes only into a
Workspace they belong to. A Document a reader cannot read is reported exactly
as one that does not exist. Reading is never recorded.

Nothing here knows about HTTP; `app.api.errors` maps the refusals.
"""

import uuid
from typing import Any

from sqlalchemy import Select
from sqlalchemy import select as sa_select
from sqlmodel import Session, col, func, select

from app.models import (
    Document,
    DocumentCreate,
    DocumentPublic,
    DocumentsPublic,
    DocumentSummary,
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
    row = (
        session.connection()
        .execute(
            _readable_by(reader)
            .add_columns(col(Document.body))
            .where(col(Document.id) == document_id)
        )
        .first()
    )
    if row is None:
        raise DocumentNotFound
    return DocumentPublic.model_validate(row._mapping)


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
            # A publisher who has set no name is shown by their email
            func.coalesce(
                func.nullif(col(Employee.full_name), ""), col(Employee.email)
            ).label("publisher"),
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
