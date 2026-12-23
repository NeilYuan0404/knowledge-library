from fastapi import Request
from fastapi.responses import JSONResponse

from app import conversations, documents, upload_formats, users, workspaces

# Every way a domain module refuses, as HTTP. A disabled sender gets 401 like
# any other session that is over, so the UI signs out; 403 only ever means
# "not an Administrator", and the UI leaves the Administrator pages on it.
REFUSALS = (
    users.UserAdministrationRefused,
    documents.DocumentRefused,
    conversations.ConversationRefused,
    workspaces.WorkspaceRefused,
)
# A detail of None means the refusal states its own, as when it names a limit
_REFUSALS: dict[type[Exception], tuple[int, str | None]] = {
    users.UserNotFound: (
        404,
        "The User with this id does not exist in the system",
    ),
    users.AdministratorCannotDismissThemself: (
        400,
        "An Administrator cannot dismiss themself",
    ),
    users.AdministratorCannotDisableThemself: (
        400,
        "An Administrator cannot disable themself",
    ),
    users.LastAdministrator: (
        400,
        "The last Administrator cannot be dismissed or disabled",
    ),
    users.SenderDisabled: (401, "Inactive User"),
    users.SenderNotAdministrator: (
        403,
        "The User doesn't have enough privileges",
    ),
    users.EmailTaken: (409, "User with this email already exists"),
    # 400, not 403, though an Administrator is refused too: see above
    documents.NotInWorkspace: (
        400,
        "You can publish only into a Workspace you belong to",
    ),
    # The same answer whether the Document is missing or merely unreadable
    documents.DocumentNotFound: (404, "Document not found"),
    # 400 again, though it is a refusal: 403 is kept for "not an Administrator"
    documents.NotPublisher: (
        400,
        "Only its publisher or an Administrator can change or delete this Document",
    ),
    documents.NotMarkdown: (400, "Only a Markdown Document can be edited in place"),
    documents.NotUpload: (400, "Only an uploaded Document can be replaced with a file"),
    documents.UnsupportedFormat: (
        415,
        f"Only {upload_formats.supported()} files can be uploaded",
    ),
    documents.UploadTooLarge: (413, None),
    # In an accepted format, so not 415, but its text cannot be read
    documents.UploadPasswordProtected: (
        422,
        "The file is protected by a password, so its text cannot be read. Remove "
        "the password and upload it again; nothing was published or changed.",
    ),
    documents.UploadDamaged: (
        422,
        "The file could not be read, so it may be damaged; nothing was published "
        "or changed.",
    ),
    # The provider is down rather than the request wrong, so it may be retried
    documents.IndexingFailed: (
        503,
        "The Document could not be indexed for Conversations, so nothing was "
        "published or changed. Try again later.",
    ),
    # The same answer whether the Conversation is missing or someone else's
    conversations.ConversationNotFound: (404, "Conversation not found"),
    # A provider is down, as above
    conversations.AnsweringFailed: (
        503,
        "The question could not be answered right now, so nothing was kept. "
        "Try again later.",
    ),
    # The same answer whether the Workspace is missing or merely not the reader's
    workspaces.WorkspaceNotFound: (404, "Workspace not found"),
    workspaces.UserNotFound: (404, "User not found"),
    workspaces.NameTaken: (409, "A Workspace with this name already exists"),
    workspaces.ContainsDocuments: (
        409,
        "This Workspace contains Documents, so it cannot be deleted",
    ),
}


async def refused(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, REFUSALS)
    status_code, detail = _REFUSALS[type(exc)]
    return JSONResponse(status_code=status_code, content={"detail": detail or str(exc)})
