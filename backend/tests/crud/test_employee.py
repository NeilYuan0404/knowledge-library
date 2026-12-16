from pwdlib.hashers.bcrypt import BcryptHasher
from sqlmodel import Session

from app import crud
from app.core.security import verify_password
from app.models import Employee, EmployeeCreate
from tests.utils.employee import add_employee
from tests.utils.utils import random_email, random_lower_string


def test_authenticate_employee(db: Session) -> None:
    email = random_email()
    password = random_lower_string()
    employee_in = EmployeeCreate(email=email, password=password)
    employee = add_employee(db, employee_in)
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
