from fastapi import APIRouter

from app.api.routes import (
    conversations,
    documents,
    login,
    users,
    utils,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
api_router.include_router(workspaces.router)
api_router.include_router(documents.router)
api_router.include_router(conversations.router)
