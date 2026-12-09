"""Environment-backed application configuration with safe local defaults."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_ENV_PATH = Path(__file__).resolve().parents[3] / ".env"
BACKEND_ENV_PATH = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    """Application settings loaded from environment variables, root .env, or backend .env."""

    model_config = SettingsConfigDict(
        env_file=(str(ROOT_ENV_PATH), str(BACKEND_ENV_PATH)),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "INDUSTRIA INTELLIGENCE"
    app_env: str = "development"
    spec_version: str = "1.1"
    log_level: str = "INFO"

    database_url: str = (
        "postgresql+psycopg://industria:change_me_local_dev_only@localhost:5432/"
        "industria_intelligence"
    )
    object_storage_backend: str = "local"
    object_storage_path: str = "./data/objects"

    ai_provider: str = "mock"
    ai_max_cost_usd_per_run: float = 0.50
    ai_request_timeout_seconds: int = 30
    gemini_api_key: SecretStr | None = Field(default=None)
    un_comtrade_subscription_key: SecretStr | None = Field(default=None)
    openalex_api_key: SecretStr | None = Field(default=None)
    epo_ops_key: SecretStr | None = Field(default=None)
    epo_ops_secret: SecretStr | None = Field(default=None)
    patentsview_api_key: SecretStr | None = Field(default=None)

    cors_origins: str = "http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        """Parse comma-separated CORS origins cleanly."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
