from fastapi import FastAPI

from app.config import get_settings
from app.routers import health

settings = get_settings()

app = FastAPI(title=settings.name, debug=settings.debug)
app.include_router(health.router)
