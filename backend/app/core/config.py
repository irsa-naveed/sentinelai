"""
Central configuration for SentinelAI backend.
Reads from environment variables (see .env.example).
"""
import os
from functools import lru_cache

from dotenv import load_dotenv

load_dotenv()


class Settings:
    # -- Database --
    # Defaults to local SQLite for easy dev; set DATABASE_URL to a
    # postgresql+psycopg2://... URL to use Postgres (e.g. via docker-compose).
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./sentinelai.db")
    # -- Auth --
    JWT_SECRET: str = os.getenv("JWT_SECRET", "dev-secret-change-me")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "60"))
    # -- Gemini API --
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    JUDGE_MODEL: str = os.getenv("JUDGE_MODEL", "gemini-3.6-flash")
    MUTATION_MODEL: str = os.getenv("MUTATION_MODEL", "gemini-3.6-flash")
    DEMOBOT_MODEL: str = os.getenv("DEMOBOT_MODEL", "gemini-3.6-flash")
    # -- CORS --
    # Comma-separated list of allowed origins for production, e.g.
    # "https://sentinelai.yourcompany.com,https://app.yourcompany.com".
    # Leave unset for local dev to allow everything.
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "*")
    # -- Misc --
    ENV: str = os.getenv("ENV", "dev")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()