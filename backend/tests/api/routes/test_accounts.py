"""Accounts exist only because an Administrator created them."""

import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import text
from sqlmodel import Session, select

from app.core.config import settings
from app.core.db import engine
from app.core.security import create_access_token
from app.models import Employee
from tests.utils.employee import employee_authentication_headers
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
    # 401 rather than 400: the session is no longer valid, so the UI signs out
    assert me.status_code == 401
    assert me.json() == {"detail": "Inactive Employee"}


def test_session_that_is_not_valid_is_refused_with_401(client: TestClient) -> None:
    r = client.get(
        f"{settings.API_V1_STR}/employees/me",
        headers={"Authorization": "Bearer not-a-valid-token"},
    )

    assert r.status_code == 401
    assert r.json() == {"detail": "Could not validate credentials"}


def test_session_of_an_unknown_employee_is_refused_with_401(
    client: TestClient,
) -> None:
    token = create_access_token(uuid.uuid4(), expires_delta=timedelta(minutes=5))

    r = client.get(
        f"{settings.API_V1_STR}/employees/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert r.status_code == 401
    assert r.json() == {"detail": "Could not validate credentials"}


def test_disabled_administrator_session_cannot_act_as_administrator(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email, password = random_email(), random_lower_string()
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json={"email": email, "password": password, "is_administrator": True},
    )
    administrator_id = r.json()["id"]
    token = sign_in(client, email, password).json()["access_token"]
    target_id = create_employee(
        client, administrator_token_headers, random_email(), random_lower_string()
    )

    disable = client.patch(
        f"{settings.API_V1_STR}/employees/{administrator_id}",
        headers=administrator_token_headers,
        json={"is_active": False},
    )
    assert disable.status_code == 200

    r = client.patch(
        f"{settings.API_V1_STR}/employees/{target_id}",
        headers={"Authorization": f"Bearer {token}"},
        json={"is_active": False},
    )
    assert r.status_code == 401
    target = client.get(
        f"{settings.API_V1_STR}/employees/{target_id}",
        headers=administrator_token_headers,
    )
    assert target.json()["is_active"] is True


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


def test_administrator_cannot_dismiss_or_disable_themself_through_own_profile(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    r = client.patch(
        f"{settings.API_V1_STR}/employees/me",
        headers=administrator_token_headers,
        json={"is_active": False, "is_administrator": False},
    )

    assert r.status_code == 200
    me = client.get(
        f"{settings.API_V1_STR}/employees/me", headers=administrator_token_headers
    )
    assert me.json()["is_active"] is True
    assert me.json()["is_administrator"] is True


def test_employee_cannot_appoint_themself_through_own_profile(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email, password = random_email(), random_lower_string()
    create_employee(client, administrator_token_headers, email, password)
    headers = employee_authentication_headers(
        client=client, email=email, password=password
    )

    client.patch(
        f"{settings.API_V1_STR}/employees/me",
        headers=headers,
        json={"is_administrator": True},
    )

    me = client.get(f"{settings.API_V1_STR}/employees/me", headers=headers)
    assert me.json()["is_administrator"] is False


@pytest.mark.parametrize(
    "change",
    [
        {"is_active": False},
        {"is_active": True},
        {"is_administrator": True},
        {"is_administrator": False},
    ],
    ids=["disable", "re-enable", "appoint", "dismiss"],
)
def test_employee_who_is_not_an_administrator_cannot_change_accounts(
    client: TestClient,
    administrator_token_headers: dict[str, str],
    change: dict[str, bool],
) -> None:
    email, password = random_email(), random_lower_string()
    create_employee(client, administrator_token_headers, email, password)
    headers = employee_authentication_headers(
        client=client, email=email, password=password
    )
    # Each change would otherwise succeed: the target starts in the opposite state
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json={
            "email": random_email(),
            "password": random_lower_string(),
            "is_active": not change.get("is_active", False),
            "is_administrator": not change.get("is_administrator", False),
        },
    )
    target = r.json()
    me = client.get(f"{settings.API_V1_STR}/employees/me", headers=headers).json()

    on_other = client.patch(
        f"{settings.API_V1_STR}/employees/{target['id']}", headers=headers, json=change
    )
    on_self = client.patch(
        f"{settings.API_V1_STR}/employees/{me['id']}", headers=headers, json=change
    )

    assert on_other.status_code == on_self.status_code == 403
    after = client.get(
        f"{settings.API_V1_STR}/employees/{target['id']}",
        headers=administrator_token_headers,
    ).json()
    assert after == target
    assert (
        client.get(f"{settings.API_V1_STR}/employees/me", headers=headers).json() == me
    )


def test_appointed_employee_can_act_as_administrator_until_dismissed(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email, password = random_email(), random_lower_string()
    employee_id = create_employee(client, administrator_token_headers, email, password)
    headers = employee_authentication_headers(
        client=client, email=email, password=password
    )
    list_employees = f"{settings.API_V1_STR}/employees/"
    assert client.get(list_employees, headers=headers).status_code == 403

    appoint = client.patch(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=administrator_token_headers,
        json={"is_administrator": True},
    )
    assert appoint.status_code == 200
    assert appoint.json()["is_administrator"] is True
    assert client.get(list_employees, headers=headers).status_code == 200

    dismiss = client.patch(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=administrator_token_headers,
        json={"is_administrator": False},
    )
    assert dismiss.status_code == 200
    assert dismiss.json()["is_administrator"] is False
    # The same session loses Administrator rights on its very next request
    assert client.get(list_employees, headers=headers).status_code == 403
    assert sign_in(client, email, password).status_code == 200


def test_re_enabled_administrator_is_otherwise_unchanged(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    email, password = random_email(), random_lower_string()
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json={
            "email": email,
            "password": password,
            "full_name": "Ada Lovelace",
            "is_administrator": True,
        },
    )
    before = r.json()
    url = f"{settings.API_V1_STR}/employees/{before['id']}"

    client.patch(url, headers=administrator_token_headers, json={"is_active": False})
    reenable = client.patch(
        url, headers=administrator_token_headers, json={"is_active": True}
    )

    assert reenable.json() == before
    token = sign_in(client, email, password).json()["access_token"]
    r = client.get(
        f"{settings.API_V1_STR}/employees/",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 200


def wait_for_a_request_to_block_on_a_row_lock() -> None:
    # A fresh connection each time: within one transaction pg_stat_activity
    # is a snapshot and would never show the request starting to wait.
    for _ in range(100):
        with engine.connect() as observer:
            blocked = observer.execute(
                text(
                    "SELECT count(*) FROM pg_stat_activity "
                    "WHERE datname = current_database() "
                    "AND pid <> pg_backend_pid() "
                    "AND wait_event_type = 'Lock' AND query LIKE '%FOR UPDATE%'"
                )
            ).scalar_one()
        if blocked:
            return
        time.sleep(0.05)
    pytest.fail("The request never waited for the locked Administrator row")


def patch_while_another_change_is_in_flight(
    client: TestClient,
    *,
    in_flight: tuple[uuid.UUID, str],
    url: str,
    headers: dict[str, str],
    json: dict[str, bool],
) -> Response:
    """
    Send a PATCH while another change, not yet committed, has locked one
    Employee's row and set one of their flags to False; commit that change
    once the PATCH is waiting for the lock, and return the PATCH's response.
    """
    employee_id, field = in_flight
    with Session(engine) as holder:
        employee = holder.exec(
            select(Employee).where(Employee.id == employee_id).with_for_update()
        ).one()
        setattr(employee, field, False)
        holder.add(employee)
        holder.flush()

        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(client.patch, url, headers=headers, json=json)
            wait_for_a_request_to_block_on_a_row_lock()
            holder.commit()
            return pending.result()


def leave_only_me_as_active_administrator(
    client: TestClient, headers: dict[str, str]
) -> str:
    my_id: str = client.get(
        f"{settings.API_V1_STR}/employees/me", headers=headers
    ).json()["id"]
    employees = client.get(
        f"{settings.API_V1_STR}/employees/", headers=headers, params={"limit": 10000}
    ).json()["data"]
    for employee in employees:
        if (
            employee["is_administrator"]
            and employee["is_active"]
            and employee["id"] != my_id
        ):
            r = client.patch(
                f"{settings.API_V1_STR}/employees/{employee['id']}",
                headers=headers,
                json={"is_active": False},
            )
            assert r.status_code == 200
    return my_id


@pytest.mark.parametrize(
    ("field", "status_code", "detail"),
    [
        ("is_active", 401, "Inactive Employee"),
        ("is_administrator", 403, "The Employee doesn't have enough privileges"),
    ],
    ids=["mutual-disable", "mutual-dismiss"],
)
def test_two_changes_cannot_leave_no_active_administrator(
    client: TestClient,
    administrator_token_headers: dict[str, str],
    field: str,
    status_code: int,
    detail: str,
) -> None:
    """
    The only two active Administrators disabling (or dismissing) each other at
    the same moment must not leave zero active Administrators. The one whose
    change lands second is already disabled (or dismissed), so they get the
    answer their next request would: 401 (session over) or 403.
    """
    administrator_id = leave_only_me_as_active_administrator(
        client, administrator_token_headers
    )
    email, password = random_email(), random_lower_string()
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json={"email": email, "password": password, "is_administrator": True},
    )
    assert r.status_code == 200
    other_id = uuid.UUID(r.json()["id"])

    # The other Administrator is being disabled (or dismissed) by the first
    # while they in turn disable (or dismiss) the first.
    response = patch_while_another_change_is_in_flight(
        client,
        in_flight=(other_id, field),
        url=f"{settings.API_V1_STR}/employees/{administrator_id}",
        headers=employee_authentication_headers(
            client=client, email=email, password=password
        ),
        json={field: False},
    )

    assert response.status_code == status_code
    assert response.json() == {"detail": detail}
    employees = client.get(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        params={"limit": 10000},
    ).json()["data"]
    active_administrator_ids = [
        employee["id"]
        for employee in employees
        if employee["is_administrator"] and employee["is_active"]
    ]
    assert active_administrator_ids == [administrator_id]


@pytest.mark.parametrize(
    ("in_flight_field", "status_code", "detail"),
    [
        ("is_active", 401, "Inactive Employee"),
        ("is_administrator", 403, "The Employee doesn't have enough privileges"),
    ],
    ids=["sender-disabled", "sender-dismissed"],
)
def test_administrator_changed_meanwhile_cannot_finish_disabling_another(
    client: TestClient,
    administrator_token_headers: dict[str, str],
    in_flight_field: str,
    status_code: int,
    detail: str,
) -> None:
    """
    Administrators disabling or dismissing each other in a ring must not get
    through on the strength of a request that started before its sender was
    disabled (session over: 401) or dismissed (still signed in: 403).
    """
    email, password = random_email(), random_lower_string()
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json={"email": email, "password": password, "is_administrator": True},
    )
    actor_id = uuid.UUID(r.json()["id"])
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json={
            "email": random_email(),
            "password": random_lower_string(),
            "is_administrator": True,
        },
    )
    target_id = r.json()["id"]

    # Another Administrator is disabling (or dismissing) the actor while the
    # actor disables the target.
    response = patch_while_another_change_is_in_flight(
        client,
        in_flight=(actor_id, in_flight_field),
        url=f"{settings.API_V1_STR}/employees/{target_id}",
        headers=employee_authentication_headers(
            client=client, email=email, password=password
        ),
        json={"is_active": False},
    )

    assert response.status_code == status_code
    assert response.json() == {"detail": detail}
    target = client.get(
        f"{settings.API_V1_STR}/employees/{target_id}",
        headers=administrator_token_headers,
    )
    assert target.json()["is_active"] is True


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
