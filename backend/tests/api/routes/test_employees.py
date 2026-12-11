import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app import crud
from app.core.config import settings
from app.core.security import verify_password
from app.models import Employee, EmployeeCreate
from tests.utils.employee import create_random_employee
from tests.utils.utils import random_email, random_lower_string


def test_get_employee_me_as_administrator(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    r = client.get(
        f"{settings.API_V1_STR}/employees/me", headers=administrator_token_headers
    )
    current_employee = r.json()
    assert current_employee
    assert current_employee["is_active"] is True
    assert current_employee["is_administrator"]
    assert current_employee["email"] == settings.FIRST_SUPERUSER


def test_get_employee_me_as_non_administrator(
    client: TestClient, non_administrator_token_headers: dict[str, str]
) -> None:
    r = client.get(
        f"{settings.API_V1_STR}/employees/me", headers=non_administrator_token_headers
    )
    current_employee = r.json()
    assert current_employee
    assert current_employee["is_active"] is True
    assert current_employee["is_administrator"] is False
    assert current_employee["email"] == settings.EMAIL_TEST_USER


def test_create_employee_new_email(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    email = random_email()
    password = random_lower_string()
    data = {"email": email, "password": password}
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json=data,
    )
    assert 200 <= r.status_code < 300
    created_employee = r.json()
    employee = crud.get_employee_by_email(session=db, email=email)
    assert employee
    assert employee.email == created_employee["email"]


def test_get_existing_employee_as_administrator(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    employee_id = employee.id
    r = client.get(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=administrator_token_headers,
    )
    assert 200 <= r.status_code < 300
    api_employee = r.json()
    existing_employee = crud.get_employee_by_email(session=db, email=email)
    assert existing_employee
    assert existing_employee.email == api_employee["email"]


def test_get_non_existing_employee_as_administrator(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    r = client.get(
        f"{settings.API_V1_STR}/employees/{uuid.uuid4()}",
        headers=administrator_token_headers,
    )
    assert r.status_code == 404
    assert r.json() == {"detail": "Employee not found"}


def test_get_existing_employee_current_employee(
    client: TestClient, db: Session
) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    employee_id = employee.id

    login_data = {
        "username": email,
        "password": password,
    }
    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=login_data)
    tokens = r.json()
    a_token = tokens["access_token"]
    headers = {"Authorization": f"Bearer {a_token}"}

    r = client.get(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=headers,
    )
    assert 200 <= r.status_code < 300
    api_employee = r.json()
    existing_employee = crud.get_employee_by_email(session=db, email=email)
    assert existing_employee
    assert existing_employee.email == api_employee["email"]


def test_get_existing_employee_permissions_error(
    db: Session,
    client: TestClient,
    non_administrator_token_headers: dict[str, str],
) -> None:
    employee = create_random_employee(db)

    r = client.get(
        f"{settings.API_V1_STR}/employees/{employee.id}",
        headers=non_administrator_token_headers,
    )
    assert r.status_code == 403
    assert r.json() == {"detail": "The Employee doesn't have enough privileges"}


def test_get_non_existing_employee_permissions_error(
    client: TestClient,
    non_administrator_token_headers: dict[str, str],
) -> None:
    employee_id = uuid.uuid4()

    r = client.get(
        f"{settings.API_V1_STR}/employees/{employee_id}",
        headers=non_administrator_token_headers,
    )
    assert r.status_code == 403
    assert r.json() == {"detail": "The Employee doesn't have enough privileges"}


def test_create_employee_existing_email(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    crud.create_employee(session=db, employee_create=employee_in)
    data = {"email": email, "password": password}
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=administrator_token_headers,
        json=data,
    )
    created_employee = r.json()
    assert r.status_code == 400
    assert "_id" not in created_employee


def test_create_employee_by_non_administrator(
    client: TestClient, non_administrator_token_headers: dict[str, str]
) -> None:
    email = random_email()
    password = random_lower_string()
    data = {"email": email, "password": password}
    r = client.post(
        f"{settings.API_V1_STR}/employees/",
        headers=non_administrator_token_headers,
        json=data,
    )
    assert r.status_code == 403


def test_retrieve_employees(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    crud.create_employee(session=db, employee_create=employee_in)

    email2 = random_email()
    password2 = random_lower_string()
    employee_in2 = EmployeeCreate(email=email2, password=password2)
    crud.create_employee(session=db, employee_create=employee_in2)

    r = client.get(
        f"{settings.API_V1_STR}/employees/", headers=administrator_token_headers
    )
    all_employees = r.json()

    assert len(all_employees["data"]) > 1
    assert "count" in all_employees
    for item in all_employees["data"]:
        assert "email" in item


def test_update_employee_me(
    client: TestClient, non_administrator_token_headers: dict[str, str], db: Session
) -> None:
    full_name = "Updated Name"
    email = random_email()
    data = {"full_name": full_name, "email": email}
    r = client.patch(
        f"{settings.API_V1_STR}/employees/me",
        headers=non_administrator_token_headers,
        json=data,
    )
    assert r.status_code == 200
    updated_employee = r.json()
    assert updated_employee["email"] == email
    assert updated_employee["full_name"] == full_name

    employee_query = select(Employee).where(Employee.email == email)
    employee_db = db.exec(employee_query).first()
    assert employee_db
    assert employee_db.email == email
    assert employee_db.full_name == full_name


def test_update_password_me(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    new_password = random_lower_string()
    data = {
        "current_password": settings.FIRST_SUPERUSER_PASSWORD,
        "new_password": new_password,
    }
    r = client.patch(
        f"{settings.API_V1_STR}/employees/me/password",
        headers=administrator_token_headers,
        json=data,
    )
    assert r.status_code == 200
    updated_employee = r.json()
    assert updated_employee["message"] == "Password updated successfully"

    employee_query = select(Employee).where(Employee.email == settings.FIRST_SUPERUSER)
    employee_db = db.exec(employee_query).first()
    assert employee_db
    assert employee_db.email == settings.FIRST_SUPERUSER
    verified, _ = verify_password(new_password, employee_db.hashed_password)
    assert verified

    # Revert to the old password to keep consistency in test
    old_data = {
        "current_password": new_password,
        "new_password": settings.FIRST_SUPERUSER_PASSWORD,
    }
    r = client.patch(
        f"{settings.API_V1_STR}/employees/me/password",
        headers=administrator_token_headers,
        json=old_data,
    )
    db.refresh(employee_db)

    assert r.status_code == 200
    verified, _ = verify_password(
        settings.FIRST_SUPERUSER_PASSWORD, employee_db.hashed_password
    )
    assert verified


def test_update_password_me_incorrect_password(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    new_password = random_lower_string()
    data = {"current_password": new_password, "new_password": new_password}
    r = client.patch(
        f"{settings.API_V1_STR}/employees/me/password",
        headers=administrator_token_headers,
        json=data,
    )
    assert r.status_code == 400
    updated_employee = r.json()
    assert updated_employee["detail"] == "Incorrect password"


def test_update_employee_me_email_exists(
    client: TestClient, non_administrator_token_headers: dict[str, str], db: Session
) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = crud.create_employee(session=db, employee_create=employee_in)

    data = {"email": employee.email}
    r = client.patch(
        f"{settings.API_V1_STR}/employees/me",
        headers=non_administrator_token_headers,
        json=data,
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "Employee with this email already exists"


def test_update_password_me_same_password_error(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    data = {
        "current_password": settings.FIRST_SUPERUSER_PASSWORD,
        "new_password": settings.FIRST_SUPERUSER_PASSWORD,
    }
    r = client.patch(
        f"{settings.API_V1_STR}/employees/me/password",
        headers=administrator_token_headers,
        json=data,
    )
    assert r.status_code == 400
    updated_employee = r.json()
    assert (
        updated_employee["detail"]
        == "New password cannot be the same as the current one"
    )


def test_update_employee(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = crud.create_employee(session=db, employee_create=employee_in)

    data = {"full_name": "Updated_full_name"}
    r = client.patch(
        f"{settings.API_V1_STR}/employees/{employee.id}",
        headers=administrator_token_headers,
        json=data,
    )
    assert r.status_code == 200
    updated_employee = r.json()

    assert updated_employee["full_name"] == "Updated_full_name"

    employee_query = select(Employee).where(Employee.email == email)
    employee_db = db.exec(employee_query).first()
    db.refresh(employee_db)
    assert employee_db
    assert employee_db.full_name == "Updated_full_name"


def test_update_employee_not_exists(
    client: TestClient, administrator_token_headers: dict[str, str]
) -> None:
    data = {"full_name": "Updated_full_name"}
    r = client.patch(
        f"{settings.API_V1_STR}/employees/{uuid.uuid4()}",
        headers=administrator_token_headers,
        json=data,
    )
    assert r.status_code == 404
    assert (
        r.json()["detail"] == "The Employee with this id does not exist in the system"
    )


def test_update_employee_email_exists(
    client: TestClient, administrator_token_headers: dict[str, str], db: Session
) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = crud.create_employee(session=db, employee_create=employee_in)

    email2 = random_email()
    password2 = random_lower_string()
    employee_in2 = EmployeeCreate(email=email2, password=password2)
    employee2 = crud.create_employee(session=db, employee_create=employee_in2)

    data = {"email": employee2.email}
    r = client.patch(
        f"{settings.API_V1_STR}/employees/{employee.id}",
        headers=administrator_token_headers,
        json=data,
    )
    assert r.status_code == 409
    assert r.json()["detail"] == "Employee with this email already exists"
