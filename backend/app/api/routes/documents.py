import uuid
from typing import Any

from fastapi import APIRouter, Query

from app import documents
from app.api.deps import CurrentEmployee, SessionDep
from app.models import (
    DocumentCreate,
    DocumentPublic,
    DocumentsPublic,
    DocumentUpdate,
    Message,
)

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/", response_model=DocumentPublic)
def publish_document(
    *,
    session: SessionDep,
    current_employee: CurrentEmployee,
    document_in: DocumentCreate,
) -> Any:
    """
    Publish Markdown into a Workspace the current Employee belongs to.
    """
    return documents.publish_document(
        session, publisher=current_employee, document_in=document_in
    )


@router.get("/", response_model=DocumentsPublic)
def read_documents(
    session: SessionDep,
    current_employee: CurrentEmployee,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
) -> Any:
    """
    List the Documents the current Employee can read, newest first.
    """
    return documents.list_documents(
        session, reader=current_employee, skip=skip, limit=limit
    )


@router.get("/{document_id}", response_model=DocumentPublic)
def read_document(
    session: SessionDep, current_employee: CurrentEmployee, document_id: uuid.UUID
) -> Any:
    """
    Get a Document the current Employee can read.
    """
    return documents.read_document(
        session, reader=current_employee, document_id=document_id
    )


@router.patch("/{document_id}", response_model=DocumentPublic)
def change_document(
    *,
    session: SessionDep,
    current_employee: CurrentEmployee,
    document_id: uuid.UUID,
    document_in: DocumentUpdate,
) -> Any:
    """
    Change a Document's title or Markdown: its publisher, while they can read
    it, or any Administrator. Its Workspace cannot be changed.
    """
    return documents.change_document(
        session,
        editor=current_employee,
        document_id=document_id,
        document_in=document_in,
    )


@router.delete("/{document_id}", response_model=Message)
def delete_document(
    session: SessionDep, current_employee: CurrentEmployee, document_id: uuid.UUID
) -> Message:
    """
    Delete a Document: its publisher, while they can read it, or any
    Administrator.
    """
    documents.delete_document(
        session, deleter=current_employee, document_id=document_id
    )
    return Message(message="Document deleted successfully")
