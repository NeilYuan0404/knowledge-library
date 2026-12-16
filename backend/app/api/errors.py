from fastapi import Request
from fastapi.responses import JSONResponse

from app import documents, employees

# Every way Employee administration refuses a change, as HTTP. A disabled
# sender gets 401 like any other session that is over, so the UI signs out;
# 403 only ever means "not an Administrator".
_REFUSALS: dict[type[employees.EmployeeAdministrationRefused], tuple[int, str]] = {
    employees.EmployeeNotFound: (
        404,
        "The Employee with this id does not exist in the system",
    ),
    employees.AdministratorCannotDismissThemself: (
        400,
        "An Administrator cannot dismiss themself",
    ),
    employees.AdministratorCannotDisableThemself: (
        400,
        "An Administrator cannot disable themself",
    ),
    employees.LastAdministrator: (
        400,
        "The last Administrator cannot be dismissed or disabled",
    ),
    employees.SenderDisabled: (401, "Inactive Employee"),
    employees.SenderNotAdministrator: (
        403,
        "The Employee doesn't have enough privileges",
    ),
    employees.EmailTaken: (409, "Employee with this email already exists"),
}


async def employee_administration_refused(
    _request: Request, exc: Exception
) -> JSONResponse:
    assert isinstance(exc, employees.EmployeeAdministrationRefused)
    status_code, detail = _REFUSALS[type(exc)]
    return JSONResponse(status_code=status_code, content={"detail": detail})


# Not 403 for publishing outside one's Workspaces: 403 only ever means "not an
# Administrator", and the UI leaves the Administrator pages on it.
_DOCUMENT_REFUSALS: dict[type[documents.DocumentRefused], tuple[int, str]] = {
    documents.NotInWorkspace: (
        400,
        "You can publish only into a Workspace you belong to",
    ),
    # The same answer whether the Document is missing or merely unreadable
    documents.DocumentNotFound: (404, "Document not found"),
}


async def document_refused(_request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, documents.DocumentRefused)
    status_code, detail = _DOCUMENT_REFUSALS[type(exc)]
    return JSONResponse(status_code=status_code, content={"detail": detail})
