import warnings
from typing import Literal, Self

from pydantic import (
    EmailStr,
    Field,
    HttpUrl,
    PostgresDsn,
    SecretStr,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        # Use top level .env file (one level above ./backend/)
        env_file="../.env",
        env_ignore_empty=True,
        extra="ignore",
        # A settings error must not print the settings, secrets among them
        hide_input_in_errors=True,
    )
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str
    # Session lifetime: 60 minutes * 24 hours * 8 days = 8 days
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 8
    FRONTEND_HOST: str = "http://localhost:5173"
    FASTAPI_ENV: Literal["development"] | None = None

    PROJECT_NAME: str
    # The largest file an Employee can upload as a Document: 25 MB
    DOCUMENT_UPLOAD_MAX_BYTES: int = Field(default=25 * 1024 * 1024, gt=0)
    # Which models embed Documents and answer questions: OpenAI's, or the
    # offline fakes that development and tests use, which understand nothing.
    # It has no default, so a deployment never answers with the fakes by
    # mistake (see docs/adr/0003-openai-for-embeddings-and-answers.md).
    MODEL_PROVIDER: Literal["openai", "fake"] | None = None
    # Needed for MODEL_PROVIDER=openai, and secret
    OPENAI_API_KEY: SecretStr | None = None
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    OPENAI_EMBEDDING_MODEL: str = "text-embedding-3-small"
    OPENAI_ANSWER_MODEL: str = "gpt-5.4-mini"
    # The most tokens one answer may take, reasoning included, which bounds
    # what it costs
    OPENAI_ANSWER_MAX_TOKENS: int = Field(default=4000, gt=0)
    # How long a call to OpenAI may take before it is given up on; it is
    # tried twice at most, while an Employee waits
    OPENAI_TIMEOUT_SECONDS: float = Field(default=30, gt=0)
    # The size of the vectors Document chunks are embedded as, at most 1536
    # for OpenAI's text-embedding-3-small; changing the size, or the model,
    # means running `python -m app.index_documents` to embed them again.
    EMBEDDING_DIMENSIONS: int = Field(default=1536, gt=0)
    # How alike a chunk must be to a question, as the cosine similarity of
    # their embeddings, for an answer to use it; when none is, the answer is a
    # refusal. What is alike enough depends on the embedding model, so choose
    # it again whenever the model changes.
    ANSWER_MIN_SIMILARITY: float = Field(default=0.3, ge=-1, le=1)
    # The most chunks one answer draws on, which bounds what the model is sent
    ANSWER_MAX_CHUNKS: int = Field(default=8, gt=0, le=100)
    # The most earlier turns of a Conversation a follow-up is asked with (the
    # latest ones), which bounds what the model is sent
    ANSWER_MAX_TURNS: int = Field(default=6, ge=0, le=50)
    SENTRY_DSN: HttpUrl | None = None
    DATABASE_URL: PostgresDsn

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _use_psycopg_driver(cls, value: str | PostgresDsn) -> str:
        database_url = str(value)
        for scheme in ("postgres://", "postgresql://"):
            if database_url.startswith(scheme):
                return database_url.replace(scheme, "postgresql+psycopg://", 1)
        return database_url

    SMTP_TLS: bool = True
    SMTP_SSL: bool = False
    SMTP_PORT: int = 587
    SMTP_HOST: str | None = None
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    EMAILS_FROM_EMAIL: EmailStr | None = None
    EMAILS_FROM_NAME: str | None = None

    @model_validator(mode="after")
    def _set_default_emails_from(self) -> Self:
        if not self.EMAILS_FROM_NAME:
            self.EMAILS_FROM_NAME = self.PROJECT_NAME
        return self

    @computed_field  # type: ignore[prop-decorator]
    @property
    def emails_enabled(self) -> bool:
        return bool(self.SMTP_HOST and self.EMAILS_FROM_EMAIL)

    EMAIL_TEST_USER: EmailStr = "test@example.com"
    FIRST_SUPERUSER: EmailStr
    FIRST_SUPERUSER_PASSWORD: str

    def _check_default_secret(self, var_name: str, value: str | None) -> None:
        if value == "changethis":
            message = (
                f'The value of {var_name} is "changethis", '
                "for security, please change it, at least for deployments."
            )
            if self.FASTAPI_ENV == "development":
                warnings.warn(message, stacklevel=1)
            else:
                raise ValueError(message)

    @model_validator(mode="after")
    def _require_a_model_provider(self) -> Self:
        if self.MODEL_PROVIDER is None:
            raise ValueError(
                "MODEL_PROVIDER is not set: set it to openai, with OPENAI_API_KEY, "
                "to answer with OpenAI, or to fake to answer with the offline "
                "fakes, for development and tests only"
            )
        if self.MODEL_PROVIDER == "openai" and not self.OPENAI_API_KEY:
            raise ValueError("MODEL_PROVIDER is openai, but OPENAI_API_KEY is not set")
        return self

    @model_validator(mode="after")
    def _enforce_non_default_secrets(self) -> Self:
        self._check_default_secret("SECRET_KEY", self.SECRET_KEY)
        for host in self.DATABASE_URL.hosts():
            self._check_default_secret("DATABASE_URL password", host["password"])
        self._check_default_secret(
            "FIRST_SUPERUSER_PASSWORD", self.FIRST_SUPERUSER_PASSWORD
        )

        return self


settings = Settings()  # type: ignore # ty: ignore[unused-ignore-comment]
