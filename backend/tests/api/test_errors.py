"""Every way a domain module refuses, as the UI sees it."""

import asyncio
import json

import pytest

from app import documents, users, workspaces
from app.api.errors import REFUSALS, refused


@pytest.mark.parametrize(
    ("refusal", "status_code", "detail"),
    [
        (
            users.UserNotFound(),
            404,
            "The User with this id does not exist in the system",
        ),
        (
            users.AdministratorCannotDismissThemself(),
            400,
            "An Administrator cannot dismiss themself",
        ),
        (
            users.AdministratorCannotDisableThemself(),
            400,
            "An Administrator cannot disable themself",
        ),
        (
            users.LastAdministrator(),
            400,
            "The last Administrator cannot be dismissed or disabled",
        ),
        # 401 rather than 403: the sender's session is over, so the UI signs out
        (users.SenderDisabled(), 401, "Inactive User"),
        (
            users.SenderNotAdministrator(),
            403,
            "The User doesn't have enough privileges",
        ),
        (users.EmailTaken(), 409, "User with this email already exists"),
        # 400 rather than 403, which would send an Administrator off their page
        (
            documents.NotInWorkspace(),
            400,
            "You can publish only into a Workspace you belong to",
        ),
        (documents.DocumentNotFound(), 404, "Document not found"),
        (
            documents.NotPublisher(),
            400,
            "Only its publisher or an Administrator can change or delete this Document",
        ),
        (
            documents.NotMarkdown(),
            400,
            "Only a Markdown Document can be edited in place",
        ),
        (
            documents.UnsupportedFormat(),
            415,
            "Only PDF and .docx files can be uploaded",
        ),
        # The refusal names the limit it was held to
        (
            documents.UploadTooLarge(25 * 1024 * 1024),
            413,
            "An upload can be at most 25 MB",
        ),
        (documents.UploadTooLarge(1536), 413, "An upload can be at most 1536 bytes"),
        # In an accepted format, so not 415
        (
            documents.UploadPasswordProtected(),
            422,
            "The file is protected by a password, so its text cannot be read. "
            "Remove the password and upload it again; nothing was published or "
            "changed.",
        ),
        (
            documents.UploadDamaged(),
            422,
            "The file could not be read, so it may be damaged; nothing was "
            "published or changed.",
        ),
        (workspaces.WorkspaceNotFound(), 404, "Workspace not found"),
        (workspaces.UserNotFound(), 404, "User not found"),
        (
            workspaces.NameTaken(),
            409,
            "A Workspace with this name already exists",
        ),
        (
            workspaces.ContainsDocuments(),
            409,
            "This Workspace contains Documents, so it cannot be deleted",
        ),
    ],
)
def test_each_refusal_has_its_status_and_detail(
    refusal: Exception,
    status_code: int,
    detail: str,
) -> None:
    response = asyncio.run(refused(None, refusal))  # type: ignore[arg-type]

    assert response.status_code == status_code
    assert json.loads(bytes(response.body)) == {"detail": detail}


def test_every_refusal_is_mapped() -> None:
    def subclasses(cls: type) -> set[type]:
        found: set[type] = set()
        direct: list[type] = cls.__subclasses__()
        for subclass in direct:
            found |= {subclass, *subclasses(subclass)}
        return found

    # Sample arguments for the refusals that take some
    arguments: dict[type, tuple[object, ...]] = {documents.UploadTooLarge: (1024,)}
    for refusal in {r for base in REFUSALS for r in subclasses(base)}:
        instance = refusal(*arguments.get(refusal, ()))
        asyncio.run(refused(None, instance))  # type: ignore[arg-type]
