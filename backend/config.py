from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, read from environment variables or a .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Smart Resume Screener"
    version: str = "0.1.0"
    debug: bool = False

    database_url: str = "sqlite:///./resume_screener.db"

    gemini_api_key: str | None = None

    # The browser treats localhost and 127.0.0.1 as different origins, so the
    # Vite dev server is listed under both spellings. The deployed frontend is
    # listed alongside them; override CORS_ORIGINS to change the whole list.
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://smart-resume-screener-project.vercel.app",
    ]


@lru_cache
def get_settings() -> Settings:
    return Settings()
