import os
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    APP_NAME: str = "Auto Repair Shop Appointment System"
    APP_VERSION: str = "1.0.0"
    APP_ENV: str = os.getenv("APP_ENV", "development")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./auto_repair.db")
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-key-auto-repair-2026")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120"))
    SHOP_CAPACITY_PER_SLOT: int = int(os.getenv("SHOP_CAPACITY_PER_SLOT", "2"))

    model_config = {"env_file": ".env", "extra": "ignore"}


settings = Settings()
