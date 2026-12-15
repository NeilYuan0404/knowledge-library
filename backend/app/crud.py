from sqlmodel import Session, select

from app.core.security import verify_password
from app.models import Employee, normalize_email


def get_employee_by_email(*, session: Session, email: str) -> Employee | None:
    statement = select(Employee).where(Employee.email == normalize_email(email))
    session_employee = session.exec(statement).first()
    return session_employee


# Dummy hash to use for timing attack prevention when the Employee is not found
# This is an Argon2 hash of a random password, used to ensure constant-time comparison
DUMMY_HASH = "$argon2id$v=19$m=65536,t=3,p=4$MjQyZWE1MzBjYjJlZTI0Yw$YTU4NGM5ZTZmYjE2NzZlZjY0ZWY3ZGRkY2U2OWFjNjk"


def authenticate(*, session: Session, email: str, password: str) -> Employee | None:
    db_employee = get_employee_by_email(session=session, email=email)
    if not db_employee:
        # Prevent timing attacks by running password verification even when the Employee doesn't exist
        # This ensures the response time is similar whether or not the email exists
        verify_password(password, DUMMY_HASH)
        return None
    verified, updated_password_hash = verify_password(
        password, db_employee.hashed_password
    )
    if not verified:
        return None
    if updated_password_hash:
        db_employee.hashed_password = updated_password_hash
        session.add(db_employee)
        session.commit()
        session.refresh(db_employee)
    return db_employee
