from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "WHOOP Athlete Performance"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000

    mongodb_uri: str = ""
    mongodb_mcp_uri: str = ""
    mongodb_database: str = "athlete-performance"

    token_encryption_key: str = ""

    whoop_client_id: str = ""
    whoop_client_secret: str = ""
    whoop_redirect_uri: str = (
        "http://localhost:8000/oauth/callback"
    )

    sync_interval_minutes: int = 30

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
