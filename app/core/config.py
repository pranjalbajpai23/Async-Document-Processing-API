import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "doc-processor"
    DEBUG: bool = os.getenv("DEBUG", "false").lower() == "true"

    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./jobs.db")

    UPLOAD_DIR: str = os.getenv("UPLOAD_DIR", "./uploads")
    MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "20"))

    MAX_RETRIES: int = int(os.getenv("MAX_RETRIES", "3"))

    RATE_LIMIT: str = os.getenv("RATE_LIMIT", "20/minute")

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
