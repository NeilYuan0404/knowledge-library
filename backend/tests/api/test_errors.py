"""Every way Employee administration refuses a change, as the UI sees it."""

import asyncio
import json

import pytest

from app import employees
from app.api.errors import employee_administration_refused


@pytest.mark.parametrize(
    ("refusal", "status_code", "detail"),
    [
        (
            employees.EmployeeNotFound,
            404,
            "The Employee with this id does not exist in the system",
        ),
        (
            employees.AdministratorCannotDismissThemself,
            400,
            "An Administrator cannot dismiss themself",
        ),
        (
            employees.AdministratorCannotDisableThemself,
            400,
            "An Administrator cannot disable themself",
        ),
        (
            employees.LastAdministrator,
            400,
            "The last Administrator cannot be dismissed or disabled",
        ),
        # 401 rather than 403: the sender's session is over, so the UI signs out
        (employees.SenderDisabled, 401, "Inactive Employee"),
        (
            employees.SenderNotAdministrator,
            403,
            "The Employee doesn't have enough privileges",
        ),
        (employees.EmailTaken, 409, "Employee with this email already exists"),
    ],
)
def test_each_refusal_has_its_status_and_detail(
    refusal: type[employees.EmployeeAdministrationRefused],
    status_code: int,
    detail: str,
) -> None:
    response = asyncio.run(employee_administration_refused(None, refusal()))  # type: ignore[arg-type]

    assert response.status_code == status_code
    assert json.loads(bytes(response.body)) == {"detail": detail}


def test_every_refusal_is_mapped() -> None:
    def subclasses(cls: type) -> set[type]:
        found: set[type] = set()
        direct: list[type] = cls.__subclasses__()
        for subclass in direct:
            found |= {subclass, *subclasses(subclass)}
        return found

    for refusal in subclasses(employees.EmployeeAdministrationRefused):
        asyncio.run(employee_administration_refused(None, refusal()))  # type: ignore[arg-type]
