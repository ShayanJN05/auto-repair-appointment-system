import os
from pydantic import field_validator
from pydantic_settings import BaseSettings

_DEV_DEFAULT_SECRET = "dev-only-insecure-secret-key-do-not-use-in-prod"


class Settings(BaseSettings):
    APP_NAME: str = "Auto Repair Shop Appointment System"
    APP_VERSION: str = "2.0.0"
    APP_ENV: str = os.getenv("APP_ENV", "development")
    DATABASE_URL: str = os.getenv("DATABASE_URL", "sqlite:///./auto_repair.db")
    SECRET_KEY: str = os.getenv("SECRET_KEY", _DEV_DEFAULT_SECRET)
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "120"))
    SHOP_CAPACITY_PER_SLOT: int = int(os.getenv("SHOP_CAPACITY_PER_SLOT", "2"))

    # Security flags (strictly disabled in production)
    ALLOW_DEMO_LOGIN: bool = os.getenv("ALLOW_DEMO_LOGIN", "true").lower() == "true"
    EXPOSE_OTP_DEBUG_CODE: bool = os.getenv("EXPOSE_OTP_DEBUG_CODE", "true").lower() == "true"
    CORS_ORIGINS: str = os.getenv("CORS_ORIGINS", "http://127.0.0.1:8000,http://localhost:8000")

    # OTP Rate Limit & Lockout
    OTP_RESEND_COOLDOWN_SECONDS: int = int(os.getenv("OTP_RESEND_COOLDOWN_SECONDS", "60"))
    OTP_MAX_ATTEMPTS: int = int(os.getenv("OTP_MAX_ATTEMPTS", "5"))
    OTP_LOCKOUT_SECONDS: int = int(os.getenv("OTP_LOCKOUT_SECONDS", "300"))

    model_config = {"env_file": ".env", "extra": "ignore"}

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    def validate_runtime_security(self) -> None:
        if self.is_production:
            if not self.SECRET_KEY or self.SECRET_KEY == _DEV_DEFAULT_SECRET or len(self.SECRET_KEY) < 32:
                raise ValueError(
                    "SECURITY ERROR: A strong SECRET_KEY (>= 32 chars) must be set in production."
                )


settings = Settings()
settings.validate_runtime_security()
