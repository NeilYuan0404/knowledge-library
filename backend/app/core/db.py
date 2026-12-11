from sqlmodel import Session, create_engine

from app import crud
from app.core.config import settings
from app.models import EmployeeCreate

engine = create_engine(str(settings.DATABASE_URL), pool_pre_ping=True)


# make sure all SQLModel models are imported (app.models) before initializing DB
# otherwise, SQLModel might fail to initialize relationships properly
# for more details: https://github.com/fastapi/full-stack-fastapi-template/issues/28


def init_db(session: Session) -> None:
    # Tables should be created with Alembic migrations
    # But if you don't want to use migrations, create
    # the tables un-commenting the next lines
    # from sqlmodel import SQLModel

    # This works because the models are already imported and registered from app.models
    # SQLModel.metadata.create_all(engine)

    employee = crud.get_employee_by_email(
        session=session, email=settings.FIRST_SUPERUSER
    )
    if not employee:
        employee_in = EmployeeCreate(
            email=settings.FIRST_SUPERUSER,
            password=settings.FIRST_SUPERUSER_PASSWORD,
            is_administrator=True,
        )
        employee = crud.create_employee(session=session, employee_create=employee_in)
