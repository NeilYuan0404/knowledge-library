from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, delete

from app.core.config import settings
from app.core.db import engine, init_db
from app.main import app
from app.models import Document, Employee, Workspace
from tests.utils.employee import authentication_token_from_email
from tests.utils.utils import get_administrator_token_headers


@pytest.fixture(scope="session", autouse=True)
def db() -> Generator[Session]:
    with Session(engine) as session:
        init_db(session)
        yield session
        # Documents hold on to their Workspace and publisher, so they go first;
        # memberships go with either side through ON DELETE CASCADE
        session.execute(delete(Document))
        session.execute(delete(Workspace))
        session.execute(delete(Employee))
        session.commit()


@pytest.fixture(scope="module")
def client() -> Generator[TestClient]:
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def administrator_token_headers(client: TestClient) -> dict[str, str]:
    return get_administrator_token_headers(client)


@pytest.fixture(scope="module")
def non_administrator_token_headers(client: TestClient, db: Session) -> dict[str, str]:
    return authentication_token_from_email(
        client=client, email=settings.EMAIL_TEST_USER, db=db
    )
