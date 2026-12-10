from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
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


def create_random_employee(db: Session) -> Employee:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    return employee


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
        employee_in_create = EmployeeCreate(email=email, password=password)
        employee = crud.create_employee(session=db, employee_create=employee_in_create)
    else:
        employee_in_update = EmployeeUpdate(password=password)
        if not employee.id:
            raise Exception("Employee id not set")
        employee = crud.update_employee(
            session=db, db_employee=employee, employee_in=employee_in_update
        )

    return employee_authentication_headers(
        client=client, email=email, password=password
    )
