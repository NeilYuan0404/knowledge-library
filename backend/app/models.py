import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from pgvector.sqlalchemy import VECTOR
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    EmailStr,
    validate_email,
)
from pydantic import Field as PydanticField
from pydantic_core import PydanticCustomError
from sqlalchemy import (
    DateTime,
    ForeignKeyConstraint,
    Index,
    LargeBinary,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlmodel import AutoString, Field, SQLModel


def get_datetime_utc() -> datetime:
    return datetime.now(UTC)


def normalize_email(email: str) -> str:
    """The one form an email is stored and looked up in, whatever was typed."""
    try:
        _, email = validate_email(email)
    except PydanticCustomError:
        pass  # Not an email, so no account matches it
    return email.lower()


NormalizedEmail = Annotated[EmailStr, AfterValidator(normalize_email)]


# The unique index on User.email, which decides whether an email is taken
USER_EMAIL_INDEX = "ix_user_email"


# Shared properties
class UserBase(SQLModel):
    email: NormalizedEmail = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_administrator: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


# Properties to receive via API on update, all are optional
class UserUpdate(SQLModel):
    email: NormalizedEmail | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    is_administrator: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: NormalizedEmail | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class User(UserBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(default_factory=get_datetime_utc)


# Properties to return via API, id is always required
class UserPublic(UserBase):
    id: uuid.UUID
    created_at: datetime | None = None


class UsersPublic(SQLModel):
    data: list[UserPublic]
    count: int


def _strip(value: object) -> object:
    return value.strip() if isinstance(value, str) else value


# Surrounding spaces are not part of a Workspace's name, so " Sales" is "Sales"
WorkspaceName = Annotated[str, BeforeValidator(_strip)]


class WorkspaceBase(SQLModel):
    name: WorkspaceName = Field(min_length=1, max_length=255)


class WorkspaceCreate(WorkspaceBase):
    pass


class WorkspaceUpdate(WorkspaceBase):
    pass


# No two Workspaces share a name, whatever its letter case
WORKSPACE_NAME_INDEX = "ix_workspace_name_lower"


class Workspace(WorkspaceBase, table=True):
    __table_args__ = (Index(WORKSPACE_NAME_INDEX, text("lower(name)"), unique=True),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),
    )


class WorkspacePublic(WorkspaceBase):
    id: uuid.UUID
    created_at: datetime | None = None


class WorkspacesPublic(SQLModel):
    data: list[WorkspacePublic]
    count: int


class WorkspaceMembership(SQLModel, table=True):
    """A User belonging to a Workspace; deleting either ends it."""

    workspace_id: uuid.UUID = Field(
        foreign_key="workspace.id", primary_key=True, ondelete="CASCADE"
    )
    user_id: uuid.UUID = Field(
        foreign_key="user.id", primary_key=True, ondelete="CASCADE", index=True
    )


# Surrounding spaces are not part of a Document's title either
DocumentTitle = Annotated[str, BeforeValidator(_strip)]


class DocumentCreate(SQLModel):
    workspace_id: uuid.UUID
    title: DocumentTitle = Field(min_length=1, max_length=255)
    body: str = Field(min_length=1, max_length=100_000)


class DocumentUpdate(BaseModel):
    """
    A change to a Document's title, or a Markdown Document's Markdown, or
    both. An uploaded Document takes a title only; giving it Markdown is
    refused. Anything else, such as its Workspace, is refused rather than
    ignored; SQLModel cannot forbid extra fields, so this is a plain
    Pydantic model.
    """

    model_config = ConfigDict(extra="forbid")

    title: DocumentTitle | None = PydanticField(
        default=None, min_length=1, max_length=255
    )
    body: str | None = PydanticField(default=None, min_length=1, max_length=100_000)


# A Workspace that still contains a Document cannot be deleted
DOCUMENT_WORKSPACE_FK = "document_workspace_id_fkey"


class Document(SQLModel, table=True):
    """
    Markdown, or an uploaded file, that one User published into one
    Workspace they belonged to. It stays in that Workspace: nothing moves it,
    and the Workspace cannot be deleted while it is there.
    """

    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id"],
            ["workspace.id"],
            name=DOCUMENT_WORKSPACE_FK,
            ondelete="RESTRICT",
        ),
    )

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    workspace_id: uuid.UUID = Field(index=True)
    publisher_id: uuid.UUID = Field(foreign_key="user.id", index=True)
    # The last Administrator who changed another User's Document
    changed_by_administrator_id: uuid.UUID | None = Field(
        default=None, foreign_key="user.id"
    )
    title: str = Field(max_length=255)
    # The Markdown; None when the Document is an upload instead
    body: str | None = Field(default=None, sa_type=Text)
    # How its chunks were made, the chunking and the embedding model; None
    # until it is indexed
    indexed_with: str | None = Field(default=None, max_length=255)
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),
    )


class DocumentUpload(SQLModel, table=True):
    """
    The file an uploaded Document was published from, kept as it arrived.

    Its bytes live in their own table so that nothing that lists or reads
    Documents loads them by accident; only opening the original does. Which
    formats are accepted is up to `app.upload_formats`, not to this table.
    """

    document_id: uuid.UUID = Field(
        foreign_key="document.id", primary_key=True, ondelete="CASCADE"
    )
    filename: str = Field(max_length=255)
    content_type: str = Field(max_length=255)
    size: int
    content: bytes = Field(sa_type=LargeBinary)


class DocumentChunk(SQLModel, table=True):
    """
    A piece of a Document's text and its embedding, which a
    Conversation retrieves it by. It names the Document's Workspace too, so
    retrieval can keep to the Workspaces a reader belongs to; a Document never
    moves, so the two cannot disagree. Its chunks go when the Document does.
    """

    __table_args__ = (UniqueConstraint("document_id", "position"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    document_id: uuid.UUID = Field(
        foreign_key="document.id", ondelete="CASCADE", index=True
    )
    workspace_id: uuid.UUID = Field(foreign_key="workspace.id", index=True)
    # Where the chunk comes in the Document, from 0
    position: int
    text: str = Field(sa_type=Text)
    # Of no fixed size, so another model can be chosen; the Document's
    # indexed_with names the model and chunking
    embedding: list[float] = Field(sa_type=VECTOR())


class DocumentSummary(SQLModel):
    """A Document as a list shows it, naming its Workspace and publisher."""

    id: uuid.UUID
    title: str
    workspace_id: uuid.UUID
    workspace_name: str
    # The publisher's name, or their email when they have set no name
    publisher: str
    created_at: datetime | None = None


class DocumentOriginal(SQLModel):
    """The uploaded file a Document was published from, without its bytes."""

    filename: str
    content_type: str
    # In bytes
    size: int


class DocumentPublic(DocumentSummary):
    # The Markdown, or None for an upload
    body: str | None
    # The uploaded file, or None for Markdown
    original: DocumentOriginal | None
    # Whether Conversations can answer from it: False when no text could be
    # found in it, such as in a scanned PDF; None until it is first indexed
    searchable: bool | None
    # Named like the publisher; None until an Administrator changes the
    # Document of another User
    changed_by_administrator: str | None
    # Whether the reader may change or delete it
    can_change: bool


class DocumentsPublic(SQLModel):
    data: list[DocumentSummary]
    count: int


# Surrounding spaces are not part of a question
Question = Annotated[str, BeforeValidator(_strip)]


class QuestionAsked(SQLModel):
    question: Question = Field(min_length=1, max_length=4000)


class ConversationCreate(QuestionAsked):
    """The question that starts a Conversation."""


class FollowUpCreate(QuestionAsked):
    """Another question in a Conversation, answered in the light of the earlier."""


# How long a Conversation's title, its first question shortened, can be
CONVERSATION_TITLE_LENGTH = 255

# What a message in a Conversation is
MessageRole = Literal["question", "answer"]


class Conversation(SQLModel, table=True):
    """A private session of one User's questions and their answers."""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    user_id: uuid.UUID = Field(foreign_key="user.id", ondelete="CASCADE", index=True)
    # The first question, shortened to fit, for a list to show
    title: str = Field(max_length=CONVERSATION_TITLE_LENGTH)
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),
    )


class CurrentConversation(SQLModel, table=True):
    """
    Which of their Conversations a User is in, kept on their account so that
    any computer can continue it. A User who is in none has no row.
    """

    user_id: uuid.UUID = Field(
        foreign_key="user.id", primary_key=True, ondelete="CASCADE"
    )
    conversation_id: uuid.UUID = Field(
        foreign_key="conversation.id", ondelete="CASCADE", index=True
    )


class CurrentConversationPublic(SQLModel):
    # None when the User is in no Conversation
    conversation_id: uuid.UUID | None


class CurrentConversationUpdate(SQLModel):
    # None to be in no Conversation; it must be said, not left out
    conversation_id: uuid.UUID | None


class CitationPublic(SQLModel):
    """
    A Document an answer used, as it was then: its id, to open it, and its
    title at the time. It is kept as it was even after the Document is changed,
    deleted, or can no longer be read by the Conversation's owner; opening it
    then answers as for any Document they cannot read.
    """

    document_id: uuid.UUID
    title: str


class ConversationMessage(SQLModel, table=True):
    """A question in a Conversation, or the answer to one."""

    __table_args__ = (UniqueConstraint("conversation_id", "position"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    conversation_id: uuid.UUID = Field(
        foreign_key="conversation.id", ondelete="CASCADE"
    )
    # Where it comes in the Conversation, from 0
    position: int
    role: MessageRole = Field(sa_type=AutoString(length=16))
    content: str = Field(sa_type=Text)
    # An answer's citations, as `CitationPublic`s; a snapshot rather than a
    # reference, so a Document can go without touching any Conversation
    citations: list[dict[str, str]] = Field(
        default_factory=list,
        sa_type=JSONB,
        sa_column_kwargs={"server_default": text("'[]'::jsonb")},
    )
    # The ids of every Document the model was given for an answer, cited or
    # not: it may restate one it did not cite, so they say which turns must
    # stay from the model once its owner can no longer read one. Never shown.
    retrieved_document_ids: list[str] = Field(
        default_factory=list,
        sa_type=JSONB,
        sa_column_kwargs={"server_default": text("'[]'::jsonb")},
    )
    created_at: datetime | None = Field(
        default_factory=get_datetime_utc,
        sa_type=DateTime(timezone=True),
    )


class ConversationMessagePublic(SQLModel):
    role: MessageRole
    content: str
    # Empty for a question, and for an answer that found nothing to use
    citations: list[CitationPublic]
    created_at: datetime | None = None


class ConversationSummary(SQLModel):
    id: uuid.UUID
    title: str
    created_at: datetime | None = None


class ConversationPublic(ConversationSummary):
    messages: list[ConversationMessagePublic]


class ConversationsPublic(SQLModel):
    data: list[ConversationSummary]
    count: int


# Generic message
class Message(SQLModel):
    message: str


# JSON payload containing access token
class Token(SQLModel):
    access_token: str
    token_type: str = "bearer"


# Contents of JWT token
class TokenPayload(SQLModel):
    sub: str | None = None
