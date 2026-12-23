from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud, users
from app.core.config import settings
from app.models import User, UserCreate, UserUpdate
from tests.utils.utils import random_email, random_lower_string


def user_authentication_headers(
    *, client: TestClient, email: str, password: str
) -> dict[str, str]:
    data = {"username": email, "password": password}

    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=data)
    response = r.json()
    auth_token = response["access_token"]
    headers = {"Authorization": f"Bearer {auth_token}"}
    return headers


def first_administrator(db: Session) -> User:
    user = crud.get_user_by_email(session=db, email=settings.FIRST_SUPERUSER)
    assert user, "The first Administrator is set up by init_db"
    return user


def add_user(db: Session, user_in: UserCreate) -> User:
    """Add a User as the first Administrator would."""
    return users.add_user(db, sender=first_administrator(db), user_in=user_in)


def create_random_user(db: Session) -> User:
    email = random_email()
    password = random_lower_string()
    return add_user(db, UserCreate(email=email, password=password))


def authentication_token_from_email(
    *, client: TestClient, email: str, db: Session
) -> dict[str, str]:
    """
    Return a valid token for the User with given email.

    If the User doesn't exist it is created first.
    """
    password = random_lower_string()
    user = crud.get_user_by_email(session=db, email=email)
    if not user:
        add_user(db, UserCreate(email=email, password=password))
    else:
        users.change_user(
            db,
            sender=first_administrator(db),
            user_id=user.id,
            change=UserUpdate(password=password),
        )

    return user_authentication_headers(client=client, email=email, password=password)
