import os
from dotenv import load_dotenv

load_dotenv()


class Settings:
    """Application configuration loaded from environment variables."""

    APP_NAME: str = os.getenv("APP_NAME", "Workshop Machine Failure Forecaster")
    APP_VERSION: str = os.getenv("APP_VERSION", "0.2.0")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "").strip()
    IOT_API_KEY: str = os.getenv("IOT_API_KEY", "").strip()
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-change-me-in-production-secret-key").strip()
    TOKEN_EXPIRE_MINUTES: int = int(os.getenv("TOKEN_EXPIRE_MINUTES", "1440"))
    ALLOW_SIMULATED_DATA: bool = os.getenv("ALLOW_SIMULATED_DATA", "false").strip().lower() in ("1", "true", "yes")
    DEFAULT_ADMIN_EMAIL: str = os.getenv("DEFAULT_ADMIN_EMAIL", "admin@workshop.com").strip()
    DEFAULT_ADMIN_PASSWORD: str = os.getenv("DEFAULT_ADMIN_PASSWORD", "workshop2026").strip()
    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
        ).split(",")
        if origin.strip()
    ]


settings = Settings()
