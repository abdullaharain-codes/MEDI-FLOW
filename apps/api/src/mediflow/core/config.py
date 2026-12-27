from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    # Secrets come from environment variables only; no .env file is read by application code.
    model_config = SettingsConfigDict(
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = Field(default="MediFlow", min_length=1)
    app_env: str = Field(default="local", min_length=1)
    log_level: str = Field(default="INFO", min_length=1)
    api_host: str = Field(default="127.0.0.1", min_length=1)
    api_port: int = Field(default=8000, ge=1, le=65535)

    database_url: str = Field(min_length=1)
    migrator_database_url: str = Field(min_length=1)
    redis_url: str = Field(min_length=1)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    # pydantic-settings loads required fields from environment variables at runtime.
    return Settings()  # type: ignore[call-arg]
