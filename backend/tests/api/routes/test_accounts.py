"""Accounts exist only because an Administrator created them."""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from httpx import Response

from app.core.config import settings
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
