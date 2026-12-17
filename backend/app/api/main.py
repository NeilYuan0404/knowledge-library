from fastapi import APIRouter

from app.api.routes import (
    conversations,
    documents,
    employees,
    login,
    utils,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(employees.router)
api_router.include_router(utils.router)
api_router.include_router(workspaces.router)
api_router.include_router(documents.router)
api_router.include_router(conversations.router)
