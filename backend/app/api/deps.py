from collections.abc import Generator
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from pydantic import ValidationError
from sqlmodel import Session

from app import llm
from app.core import security
from app.core.config import settings
from app.core.db import engine
from app.embeddings import EmbeddingProvider, configured_provider
from app.models import TokenPayload, User

reusable_oauth2 = OAuth2PasswordBearer(
    tokenUrl=f"{settings.API_V1_STR}/login/access-token"
)


def get_db() -> Generator[Session]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_db)]
TokenDep = Annotated[str, Depends(reusable_oauth2)]


def get_embedding_provider() -> EmbeddingProvider:
    return configured_provider()


EmbeddingProviderDep = Annotated[EmbeddingProvider, Depends(get_embedding_provider)]


def get_llm_provider() -> llm.LLMProvider:
    return llm.configured_provider()


LLMProviderDep = Annotated[llm.LLMProvider, Depends(get_llm_provider)]


def get_current_user(session: SessionDep, token: TokenDep) -> User:
    try:
        payload = jwt.decode(
            token, settings.SECRET_KEY, algorithms=[security.ALGORITHM]
        )
        token_data = TokenPayload(**payload)
    except InvalidTokenError, ValidationError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )
    # Every reason a session is no longer valid is a 401, so the UI returns to
    # sign-in on 401 alone; 403 only ever means "not an Administrator".
    user = session.get(User, token_data.sub)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Inactive User"
        )
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_current_active_administrator(current_user: CurrentUser) -> User:
    if not current_user.is_administrator:
        raise HTTPException(
            status_code=403, detail="The User doesn't have enough privileges"
        )
    return current_user
