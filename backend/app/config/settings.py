from typing import List
from pydantic import EmailStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", case_sensitive=True, extra="ignore")
    PROJECT_NAME: str = "Clinix Health Suite"
    API_V1_PREFIX: str = "/api/v1"
    ENVIRONMENT: str = "development"
    SECRET_KEY: str = "change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    DEFAULT_TIMEZONE: str = "UTC"
    DEFAULT_CURRENCY: str = "USD"
    DEFAULT_LANG: str = "en"
    DATABASE_URL: str = "postgresql+psycopg2://clinic:clinic@localhost:5432/clinic"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_POOL_TIMEOUT_SECONDS: int = 30
    DB_POOL_RECYCLE_SECONDS: int = 1800
    REDIS_URL: str | None = None
    HEALTHCHECK_REDIS_TIMEOUT_SECONDS: float = 2.0
    BACKEND_CORS_ORIGINS: List[str] = ["http://localhost:5173"]
    PUBLIC_FRONTEND_URL: str = "http://localhost:5173"
    PUBLIC_BASE_DOMAIN: str = "clinic.local"
    DEFAULT_TENANT_SLUG: str = "demo"
    SALES_DEMO_MODE: bool = True
    ALLOW_PUBLIC_CLINIC_REGISTRATION: bool = False
    SMTP_HOST: str | None = None
    SMTP_PORT: int = 587
    SMTP_USER: str | None = None
    SMTP_PASSWORD: str | None = None
    SMTP_FROM: EmailStr | None = None
    SMTP_TLS: bool = True
    TWILIO_ACCOUNT_SID: str | None = None
    TWILIO_AUTH_TOKEN: str | None = None
    TWILIO_FROM: str | None = None
    TWILIO_WHATSAPP_FROM: str | None = None
    STRIPE_SECRET_KEY: str | None = None
    STRIPE_WEBHOOK_SECRET: str | None = None
    STRIPE_SAAS_WEBHOOK_SECRET: str | None = None
    MERCADOPAGO_ACCESS_TOKEN: str | None = None
    MERCADOPAGO_WEBHOOK_SECRET: str | None = None
    PAYPAL_CLIENT_ID: str | None = None
    PAYPAL_CLIENT_SECRET: str | None = None
    PAYPAL_WEBHOOK_ID: str | None = None
    UPLOAD_DIR: str = "./uploads"
    # Must only be enabled when UPLOAD_DIR is backed by verified durable,
    # private storage with a separate backup/restore procedure.
    UPLOAD_STORAGE_DURABLE: bool = False
    S3_ENDPOINT: str | None = None
    S3_BUCKET_NAME: str | None = None
    S3_REGION: str | None = None
    S3_ACCESS_KEY_ID: str | None = None
    S3_SECRET_ACCESS_KEY: str | None = None
    MAX_UPLOAD_MB: int = 15
    TELEMEDICINE_BASE_URL: str = "https://meet.jit.si"
    SENTRY_DSN: str | None = None
    SENTRY_TRACES_SAMPLE_RATE: float = 0.05
    RATE_LIMIT_LOGIN: str = "10/minute"
    RATE_LIMIT_DEFAULT: str = "120/minute"
    FIRST_ADMIN_EMAIL: EmailStr = "admin@clinic.app"
    FIRST_ADMIN_PASSWORD: str = "Admin1234!"
    TWO_FA_ISSUER: str = "Clinix Health Suite"
    TOTP_ENCRYPTION_KEY: str | None = None
    # AI is opt-in. Clinical PHI is never sent unless explicitly enabled by the clinic.
    AI_ENABLED: bool = False
    AI_ALLOW_PHI: bool = False
    AI_API_BASE_URL: str | None = None
    AI_API_KEY: str | None = None
    AI_MODEL: str | None = None
    AI_TIMEOUT_SECONDS: float = 20.0
    SUPERADMIN_PASSWORD: str = "SuperAdmin1234!"
    RESET_SUPERADMIN_PASSWORD: bool = False
    SIGNED_LINK_SECRET: str = "change-me-signed"
    SIGNED_LINK_TTL_DAYS: int = 7
    NO_SHOW_GRACE_MINUTES: int = 20
    NO_SHOW_FEE: float = 0
    NO_SHOW_BLOCK_THRESHOLD: int = 3
    BRAND_NAME: str = "Clinix Health Suite"
    BRAND_LOGO_URL: str = ""
    BRAND_PRIMARY_COLOR: str = "#0ea5e9"
    BRAND_SUPPORT_EMAIL: str = ""

    @field_validator("BACKEND_CORS_ORIGINS", mode="before")
    @classmethod
    def assemble_cors(cls, v):
        if isinstance(v, str) and not v.startswith("["):
            return [i.strip() for i in v.split(",")]
        return v

settings = Settings()
