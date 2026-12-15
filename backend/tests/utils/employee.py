from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud, employees
from app.core.config import settings
from app.models import Employee, EmployeeCreate, EmployeeUpdate
from tests.utils.utils import random_email, random_lower_string


def employee_authentication_headers(
    *, client: TestClient, email: str, password: str
) -> dict[str, str]:
    data = {"username": email, "password": password}

    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=data)
    response = r.json()
    auth_token = response["access_token"]
    headers = {"Authorization": f"Bearer {auth_token}"}
    return headers


def first_administrator(db: Session) -> Employee:
    employee = crud.get_employee_by_email(session=db, email=settings.FIRST_SUPERUSER)
    assert employee, "The first Administrator is set up by init_db"
    return employee


def add_employee(db: Session, employee_in: EmployeeCreate) -> Employee:
    """Add an Employee as the first Administrator would."""
    return employees.add_employee(
        db, sender=first_administrator(db), employee_in=employee_in
    )


def create_random_employee(db: Session) -> Employee:
    email = random_email()
    password = random_lower_string()
    return add_employee(db, EmployeeCreate(email=email, password=password))


def authentication_token_from_email(
    *, client: TestClient, email: str, db: Session
) -> dict[str, str]:
    """
    Return a valid token for the Employee with given email.

    If the Employee doesn't exist it is created first.
    """
    password = random_lower_string()
    employee = crud.get_employee_by_email(session=db, email=email)
    if not employee:
        add_employee(db, EmployeeCreate(email=email, password=password))
    else:
        employees.change_employee(
            db,
            sender=first_administrator(db),
            employee_id=employee.id,
            change=EmployeeUpdate(password=password),
        )

    return employee_authentication_headers(
        client=client, email=email, password=password
    )
