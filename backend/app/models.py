import uuid
from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, EmailStr, validate_email
from pydantic_core import PydanticCustomError
from sqlmodel import Field, SQLModel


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


# Shared properties
class EmployeeBase(SQLModel):
    email: NormalizedEmail = Field(unique=True, index=True, max_length=255)
    is_active: bool = True
    is_administrator: bool = False
    full_name: str | None = Field(default=None, max_length=255)


# Properties to receive via API on creation
class EmployeeCreate(EmployeeBase):
    password: str = Field(min_length=8, max_length=128)


# Properties to receive via API on update, all are optional
class EmployeeUpdate(SQLModel):
    email: NormalizedEmail | None = Field(default=None, max_length=255)
    is_active: bool | None = None
    is_administrator: bool | None = None
    full_name: str | None = Field(default=None, max_length=255)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class EmployeeUpdateMe(SQLModel):
    full_name: str | None = Field(default=None, max_length=255)
    email: NormalizedEmail | None = Field(default=None, max_length=255)


class UpdatePassword(SQLModel):
    current_password: str = Field(min_length=8, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


# Database model, database table inferred from class name
class Employee(EmployeeBase, table=True):
    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    hashed_password: str
    created_at: datetime | None = Field(default_factory=get_datetime_utc)


# Properties to return via API, id is always required
class EmployeePublic(EmployeeBase):
    id: uuid.UUID
    created_at: datetime | None = None


class EmployeesPublic(SQLModel):
    data: list[EmployeePublic]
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
