from fastapi import APIRouter

from app.api.routes import employees, login, utils

api_router = APIRouter()
api_router.include_router(login.router)
api_router.include_router(employees.router)
api_router.include_router(utils.router)
