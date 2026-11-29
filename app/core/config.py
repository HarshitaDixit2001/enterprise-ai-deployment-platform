
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Enterprise AI Deployment & Evaluation Platform"
    app_env: str = "development"
    app_version: str = "0.1.0"
    log_level: str = "INFO"

    database_url: str = "sqlite+aiosqlite:///./enterprise_ai.db"


settings = Settings()
