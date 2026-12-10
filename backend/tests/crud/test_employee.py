from unittest.mock import patch

from fastapi.encoders import jsonable_encoder
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.core.db import init_db
from app.core.security import verify_password
from app.models import Employee, EmployeeCreate, EmployeeUpdate
from tests.utils.utils import random_email, random_lower_string


def test_create_employee(db: Session) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    assert employee.email == email
    assert hasattr(employee, "hashed_password")


def test_authenticate_employee(db: Session) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    authenticated_employee = crud.authenticate(
        session=db, email=email, password=password
    )
    assert authenticated_employee
    assert employee.email == authenticated_employee.email


def test_not_authenticate_employee(db: Session) -> None:
    email = random_email()
    password = random_lower_string()
    employee = crud.authenticate(session=db, email=email, password=password)
    assert employee is None


def test_check_if_employee_is_active(db: Session) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    assert employee.is_active is True


def test_check_if_employee_is_active_inactive(db: Session) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password, is_active=False)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    assert employee.is_active is False


def test_check_if_employee_is_administrator(db: Session) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password, is_administrator=True)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    assert employee.is_administrator is True


def test_check_if_employee_is_not_administrator_by_default(db: Session) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    assert employee.is_administrator is False


def test_get_employee(db: Session) -> None:
    password = random_lower_string()
    email = random_email()
    employee_in = EmployeeCreate(email=email, password=password, is_administrator=True)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    employee_2 = db.get(Employee, employee.id)
    assert employee_2
    assert employee.email == employee_2.email
    assert jsonable_encoder(employee) == jsonable_encoder(employee_2)


def test_update_employee(db: Session) -> None:
    password = random_lower_string()
    email = random_email()
    employee_in = EmployeeCreate(email=email, password=password, is_administrator=True)
    employee = crud.create_employee(session=db, employee_create=employee_in)
    new_password = random_lower_string()
    employee_in_update = EmployeeUpdate(password=new_password, is_administrator=True)
    if employee.id is not None:
        crud.update_employee(
            session=db, db_employee=employee, employee_in=employee_in_update
        )
    employee_2 = db.get(Employee, employee.id)
    assert employee_2
    assert employee.email == employee_2.email
    verified, _ = verify_password(new_password, employee_2.hashed_password)
    assert verified


def test_authenticate_employee_with_bcrypt_upgrades_to_argon2(db: Session) -> None:
    """Test that an Employee with bcrypt password hash gets upgraded to argon2 on login."""
    email = random_email()
    password = random_lower_string()

    # Create a bcrypt hash directly (simulating legacy password)
    bcrypt_hasher = BcryptHasher()
    bcrypt_hash = bcrypt_hasher.hash(password)
    assert bcrypt_hash.startswith("$2")  # bcrypt hashes start with $2

    # Create Employee with bcrypt hash directly in the database
    employee = Employee(email=email, hashed_password=bcrypt_hash)
    db.add(employee)
    db.commit()
    db.refresh(employee)

    # Verify the hash is bcrypt before authentication
    assert employee.hashed_password.startswith("$2")

    # Authenticate - this should upgrade the hash to argon2
    authenticated_employee = crud.authenticate(
        session=db, email=email, password=password
    )
    assert authenticated_employee
    assert authenticated_employee.email == email

    db.refresh(authenticated_employee)

    # Verify the hash was upgraded to argon2
    assert authenticated_employee.hashed_password.startswith("$argon2")

    verified, updated_hash = verify_password(
        password, authenticated_employee.hashed_password
    )
    assert verified
    # Should not need another update since it's already argon2
    assert updated_hash is None


def test_first_administrator_is_created_once_whatever_the_letter_case(
    db: Session,
) -> None:
    email = random_email()
    with patch("app.core.config.settings.FIRST_SUPERUSER", email.capitalize()):
        init_db(db)
        init_db(db)

    assert crud.authenticate(
        session=db, email=email, password=settings.FIRST_SUPERUSER_PASSWORD
    )
