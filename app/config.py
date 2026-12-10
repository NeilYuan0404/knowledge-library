from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_prefix="APP_")

    name: str = "knowledge-library"
    debug: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
