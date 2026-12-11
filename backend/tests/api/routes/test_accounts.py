"""Accounts exist only because an Administrator created them."""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import text
from sqlmodel import Session, select

from app.core.config import settings
from app.core.db import engine
from app.models import Employee
from tests.utils.utils import random_email, random_lower_string


def sign_in(client: TestClient, email: str, password: str) -> Response:
    return client.post(
        f"{settings.API_V1_STR}/login/access-token",
        data={"username": email, "password": password},
    )


def create_employee(
    client: TestClient, headers: dict[str, str], email: str, password: str
) -> str:
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=headers,
        json={"email": email, "password": password},
    )
    assert r.status_code == 200
    employee_id: str = r.json()["id"]
    return employee_id


def test_employee_created_by_administrator_can_sign_in(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email, password = random_email(), random_lower_string()
    create_employee(client, administrator_token_headers, email, password)

    r = sign_in(client, email, password)

    assert r.status_code == 200
    me = client.get(
        f"{settings.API_V1_STR}/employees/me",
        headers={"Authorization": f"Bearer {r.json()['access_token']}"},
    )
    assert me.json()["email"] == email
    assert me.json()["is_administrator"] is False


@pytest.mark.parametrize("typed", ["{0}.Alice@Example.COM", "{0}.alice@example.com"])
def test_letter_case_of_the_email_does_not_matter_at_sign_in(
    client: TestClient, administrator_token_headers: dict[str, str], typed: str
) -> None:
    unique, password = random_lower_string(), random_lower_string()
    created_as = f"{unique}.Alice@Example.COM"
    create_employee(client, administrator_token_headers, created_as, password)

    assert sign_in(client, typed.format(unique), password).status_code == 200


def test_two_employees_cannot_have_emails_differing_only_in_letter_case(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    unique, password = random_lower_string(), random_lower_string()
    create_employee(
        client, administrator_token_headers, f"{unique}.alice@example.com", password
    )

    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json={"email": f"{unique}.Alice@Example.COM", "password": password},
    )

    assert r.status_code == 400


def test_changed_email_is_normalized_like_a_new_one(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    unique, password = random_lower_string(), random_lower_string()
    employee_id = create_employee(
        client, administrator_token_headers, random_email(), password
    )

    by_administrator = client.patch(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=administrator_token_headers,
        json={"email": f"{unique}.Alice@Example.COM"},
    )
    assert by_administrator.json()["email"] == f"{unique}.alice@example.com"

    token = sign_in(client, f"{unique}.alice@example.com", password).json()
    by_employee = client.patch(
        f"{settings.API_V1_STR}/employees/me",
        headers={"Authorization": f"Bearer {token['access_token']}"},
        json={"email": f"{unique}.Bob@Example.COM"},
    )
    assert by_employee.json()["email"] == f"{unique}.bob@example.com"


def test_creating_an_employee_sends_no_email(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    with (
        patch("app.core.config.settings.SMTP_HOST", "smtp.example.com"),
        patch("app.core.config.settings.EMAILS_FROM_EMAIL", "info@example.com"),
        patch("emails.message.Message.send") as send,
    ):
        create_employee(
            client, administrator_token_headers, random_email(), random_lower_string()
        )

    send.assert_not_called()


def test_new_password_set_by_administrator_replaces_the_old_one(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email = random_email()
    old_password, new_password = random_lower_string(), random_lower_string()
    employee_id = create_employee(
        client, administrator_token_headers, email, old_password
    )

    r = client.patch(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=administrator_token_headers,
        json={"password": new_password},
    )

    assert r.status_code == 200
    assert sign_in(client, email, old_password).status_code == 400
    assert sign_in(client, email, new_password).status_code == 200


def test_wrong_email_and_wrong_password_get_the_same_error(
    client: TestClient,
) -> None:
    wrong_password = sign_in(client, settings.FIRST_SUPERUSER, random_lower_string())
    wrong_email = sign_in(client, random_email(), settings.FIRST_SUPERUSER_PASSWORD)

    assert wrong_password.status_code == wrong_email.status_code == 400
    assert (
        wrong_password.json()
        == wrong_email.json()
        == {"detail": "Incorrect email or password"}
    )


def test_signing_in_with_something_that_is_not_an_email_gets_the_same_error(
    client: TestClient,
) -> None:
    r = sign_in(client, "not-an-email", random_lower_string())

    assert r.status_code == 400
    assert r.json() == {"detail": "Incorrect email or password"}


def test_nobody_can_register_themself(client: TestClient) -> None:
    email, password = random_email(), random_lower_string()

    r = client.post(
        f"{settings.API_V1_STR}/employees/signup",
        json={"email": email, "password": password, "full_name": "Self Registered"},
    )

    assert r.status_code == 405
    assert sign_in(client, email, password).status_code == 400


def test_accounts_cannot_be_deleted(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email, password = random_email(), random_lower_string()
    employee_id = create_employee(client, administrator_token_headers, email, password)
    token = sign_in(client, email, password).json()["access_token"]

    by_administrator = client.delete(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=administrator_token_headers,
    )
    by_employee = client.delete(
        f"{settings.API_V1_STR}/employees/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert by_administrator.status_code == 405
    assert by_employee.status_code == 405
    assert sign_in(client, email, password).status_code == 200


def test_disabled_employee_cannot_sign_in_and_gets_the_same_error(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email, password = random_email(), random_lower_string()
    employee_id = create_employee(client, administrator_token_headers, email, password)

    disable = client.patch(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=administrator_token_headers,
        json={"is_active": False},
    )
    assert disable.status_code == 200
    assert disable.json()["is_active"] is False

    r = sign_in(client, email, password)
    assert r.status_code == 400
    assert r.json() == {"detail": "Incorrect email or password"}

    reenable = client.patch(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=administrator_token_headers,
        json={"is_active": True},
    )
    assert reenable.status_code == 200
    assert sign_in(client, email, password).status_code == 200


def test_disabled_employee_cannot_use_existing_token(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email, password = random_email(), random_lower_string()
    employee_id = create_employee(client, administrator_token_headers, email, password)
    token = sign_in(client, email, password).json()["access_token"]

    disable = client.patch(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=administrator_token_headers,
        json={"is_active": False},
    )
    assert disable.status_code == 200

    me = client.get(
        f"{settings.API_V1_STR}/employees/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me.status_code == 400


def test_administrator_cannot_dismiss_or_disable_themself(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    me = client.get(
        f"{settings.API_V1_STR}/employees/me",
        headers=administrator_token_headers,
    )
    administrator_id = me.json()["id"]

    dismiss_self = client.patch(
        f"{settings.API_V1_STR}/employees/{administrator_id}",
        headers=administrator_token_headers,
        json={"is_administrator": False},
    )
    assert dismiss_self.status_code == 400
    assert dismiss_self.json() == {"detail": "An Administrator cannot dismiss themself"}

    disable_self = client.patch(
        f"{settings.API_V1_STR}/employees/{administrator_id}",
        headers=administrator_token_headers,
        json={"is_active": False},
    )
    assert disable_self.status_code == 400
    assert disable_self.json() == {"detail": "An Administrator cannot disable themself"}


def wait_for_a_request_to_block_on_a_row_lock(holder: Session) -> None:
    for _ in range(100):
        blocked = holder.execute(
            text(
                "SELECT count(*) FROM pg_stat_activity "
                "WHERE wait_event_type = 'Lock' AND query LIKE '%FOR UPDATE%'"
            )
        ).scalar_one()
        if blocked:
            return
        time.sleep(0.05)


def test_two_changes_cannot_leave_no_active_administrator(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    """
    An Administrator disabling the other Administrator while the other one is
    disabling them must not leave zero active Administrators.
    """
    me = client.get(
        f"{settings.API_V1_STR}/employees/me", headers=administrator_token_headers
    )
    superuser_id = me.json()["id"]

    email, password = random_email(), random_lower_string()
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json={"email": email, "password": password, "is_administrator": True},
    )
    assert r.status_code == 200
    other_id = uuid.UUID(r.json()["id"])
    other_token = sign_in(client, email, password).json()["access_token"]
    other_headers = {"Authorization": f"Bearer {other_token}"}

    # Stand in for a change that is still in flight: it has locked the other
    # Administrator's row and disabled them, but has not committed yet.
    with Session(engine) as holder:
        other = holder.exec(
            select(Employee).where(Employee.id == other_id).with_for_update()
        ).one()
        other.is_active = False
        holder.add(other)
        holder.flush()

        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(
                client.patch,
                f"{settings.API_V1_STR}/employees/{superuser_id}",
                headers=other_headers,
                json={"is_active": False},
            )
            wait_for_a_request_to_block_on_a_row_lock(holder)
            holder.commit()
            response = pending.result()

    assert response.status_code == 400
    assert response.json() == {
        "detail": "The last Administrator cannot be dismissed or disabled"
    }


def test_administrator_can_dismiss_or_disable_another_administrator(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email, password = random_email(), random_lower_string()
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json={"email": email, "password": password, "is_administrator": True},
    )
    assert r.status_code == 200
    second_administrator_id = r.json()["id"]

    dismiss = client.patch(
        f"{settings.API_V1_STR}/employees/{second_administrator_id}",
        headers=administrator_token_headers,
        json={"is_administrator": False},
    )
    assert dismiss.status_code == 200
    assert dismiss.json()["is_administrator"] is False

    disable = client.patch(
        f"{settings.API_V1_STR}/employees/{second_administrator_id}",
        headers=administrator_token_headers,
        json={"is_active": False},
    )
    assert disable.status_code == 200
    assert disable.json()["is_active"] is False


@pytest.mark.parametrize(
    "removed",
    [
        "/employees/signup",
        "/private/employees/",
        "/password-recovery/{email}",
        "/password-recovery-html-content/{email}",
        "/reset-password/",
        "/items/",
        "/items/{id}",
    ],
)
def test_api_does_not_offer_removed_endpoints(client: TestClient, removed: str) -> None:
    paths = client.get(f"{settings.API_V1_STR}/openapi.json").json()["paths"]

    assert f"{settings.API_V1_STR}/login/access-token" in paths
    assert f"{settings.API_V1_STR}{removed}" not in paths
