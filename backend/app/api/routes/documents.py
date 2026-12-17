import re
import uuid
from typing import Annotated, Any
from urllib.parse import quote

from fastapi import APIRouter, Form, Query, Response, UploadFile

from app import documents, upload_formats
from app.api.deps import CurrentEmployee, EmbeddingProviderDep, SessionDep
from app.models import (
    DocumentCreate,
    DocumentPublic,
    DocumentsPublic,
    DocumentTitle,
    DocumentUpdate,
    Message,
)

router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/", response_model=DocumentPublic)
def publish_document(
    *,
    session: SessionDep,
    current_employee: CurrentEmployee,
    embedder: EmbeddingProviderDep,
    document_in: DocumentCreate,
) -> Any:
    """
    Publish Markdown into a Workspace the current Employee belongs to. It is
    indexed for Conversations at once; if it cannot be, it is not published.
    """
    return documents.publish_document(
        session,
        publisher=current_employee,
        document_in=document_in,
        embedder=embedder,
    )


@router.post("/upload", response_model=DocumentPublic)
def upload_document(
    *,
    session: SessionDep,
    current_employee: CurrentEmployee,
    embedder: EmbeddingProviderDep,
    workspace_id: Annotated[uuid.UUID, Form()],
    title: Annotated[DocumentTitle, Form(min_length=1, max_length=255)],
    file: UploadFile,
) -> Any:
    """
    Publish an uploaded PDF or .docx into a Workspace the current Employee
    belongs to, under a title of their choosing. Its text is indexed for
    Conversations at once; a file with no text, such as a scanned PDF, is
    published but not searchable. A file whose text cannot be read, or that
    cannot be indexed, is not published.
    """
    return documents.upload_document(
        session,
        publisher=current_employee,
        workspace_id=workspace_id,
        title=title,
        filename=file.filename or "",
        file=file.file,
        embedder=embedder,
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


@router.get(
    "/{document_id}/original",
    response_class=Response,
    responses={
        200: {
            "description": "The uploaded file, byte for byte",
            "content": {
                upload_format.content_type: {
                    "schema": {"type": "string", "format": "binary"}
                }
                for upload_format in upload_formats.FORMATS
            },
        }
    },
)
def open_original(
    session: SessionDep, current_employee: CurrentEmployee, document_id: uuid.UUID
) -> Response:
    """
    Download the file an uploaded Document the current Employee can read was
    published from, under its original name.
    """
    original = documents.open_original(
        session, reader=current_employee, document_id=document_id
    )
    return Response(
        content=original.content,
        media_type=original.content_type,
        headers={
            "Content-Disposition": _attachment(original.filename),
            # Served as exactly the type it was recognized as
            "X-Content-Type-Options": "nosniff",
            # Who may read it can change, so no copy is kept along the way
            "Cache-Control": "private, no-store",
        },
    )


@router.put("/{document_id}/original", response_model=DocumentPublic)
def replace_original(
    *,
    session: SessionDep,
    current_employee: CurrentEmployee,
    embedder: EmbeddingProviderDep,
    document_id: uuid.UUID,
    file: UploadFile,
    title: Annotated[DocumentTitle | None, Form(min_length=1, max_length=255)] = None,
) -> Any:
    """
    Replace the file of an uploaded Document with another PDF or .docx, and
    its title when one is given, in the same change: its publisher, while they
    can read it, or any Administrator. Its text is indexed for Conversations
    in the same change. A refused file, or one that cannot be indexed, leaves
    the title as it was. The earlier file is not kept.
    """
    return documents.replace_original(
        session,
        replacer=current_employee,
        document_id=document_id,
        filename=file.filename or "",
        file=file.file,
        title=title,
        embedder=embedder,
    )


@router.patch("/{document_id}", response_model=DocumentPublic)
def change_document(
    *,
    session: SessionDep,
    current_employee: CurrentEmployee,
    embedder: EmbeddingProviderDep,
    document_id: uuid.UUID,
    document_in: DocumentUpdate,
) -> Any:
    """
    Change a Document's title, or a Markdown Document's Markdown: its
    publisher, while they can read it, or any Administrator. Its Workspace
    cannot be changed. New Markdown is indexed for Conversations in the same
    change; if it cannot be, nothing changes.
    """
    return documents.change_document(
        session,
        editor=current_employee,
        document_id=document_id,
        document_in=document_in,
        embedder=embedder,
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


def _attachment(filename: str) -> str:
    """
    A download under the file's own name: spelled out in UTF-8 for browsers,
    with a plain ASCII stand-in for any client that ignores that.
    """
    fallback = re.sub(r'[^\x20-\x7e]|["\\]', "_", filename)
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"
