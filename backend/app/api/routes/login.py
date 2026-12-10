from datetime import timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm

from app import crud
from app.api.deps import CurrentEmployee, SessionDep
from app.core import security
from app.core.config import settings
from app.models import EmployeePublic, Token

router = APIRouter(tags=["login"])


@router.post("/login/access-token")
def login_access_token(
    session: SessionDep, form_data: Annotated[OAuth2PasswordRequestForm, Depends()]
) -> Token:
    """
    OAuth2 compatible token login, get an access token for future requests
    """
    employee = crud.authenticate(
        session=session, email=form_data.username, password=form_data.password
    )
    if not employee:
        raise HTTPException(status_code=400, detail="Incorrect email or password")
    elif not employee.is_active:
        raise HTTPException(status_code=400, detail="Inactive Employee")
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return Token(
        access_token=security.create_access_token(
            employee.id, expires_delta=access_token_expires
        )
    )


@router.post("/login/test-token", response_model=EmployeePublic)
def test_token(current_employee: CurrentEmployee) -> Any:
    """
    Test access token
    """
    return current_employee
