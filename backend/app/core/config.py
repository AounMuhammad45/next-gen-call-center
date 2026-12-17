from functools import lru_cache
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "NEXTGEN DIALER"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"

    SECRET_KEY: str = "dev-only-secret-key-change-in-production-min-32-chars"
    ENCRYPTION_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CORS_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    DATABASE_URL: str = "sqlite:///./nextgen_dialer.db"
    REDIS_URL: str = "redis://localhost:6379/0"

    RATE_LIMIT_REQUESTS: int = 180
    RATE_LIMIT_WINDOW_SECONDS: int = 60

    ASTERISK_ENABLED: bool = False
    ASTERISK_AMI_HOST: str = "127.0.0.1"
    ASTERISK_AMI_PORT: int = 5038
    ASTERISK_AMI_USER: str = "nextgen_ami"
    ASTERISK_AMI_SECRET: str = ""
    ASTERISK_ARI_URL: str = "http://127.0.0.1:8088/ari"
    ASTERISK_ARI_USER: str = "nextgen_ari"
    ASTERISK_ARI_SECRET: str = ""
    ASTERISK_WSS_URL: str = "wss://localhost:8089/ws"
    ASTERISK_SIP_DOMAIN: str = "localhost"

    RECORDINGS_DIR: str = "./recordings"
    DEFAULT_RECORDING_RETENTION_DAYS: int = 90

    # Cloud S3-compatible Recording Storage (AWS S3 / Cloudflare R2 / Tigris)
    AWS_ENDPOINT_URL_S3: str = ""
    AWS_ACCESS_KEY_ID: str = ""
    AWS_SECRET_ACCESS_KEY: str = ""
    AWS_REGION: str = "us-east-1"
    S3_RECORDINGS_BUCKET: str = "nextgen-recordings"

    # Optional AI Provider Key for Call Summary & QA (falls back to built-in deterministic NLP analyzer if unset)
    OPENAI_API_KEY: str = ""

    PAYMENT_PROVIDER: str = "sandbox"

    SUPER_ADMIN_EMAIL: str = "owner@nextgendialer.com"
    SUPER_ADMIN_PASSWORD: str = "NextGenOwner!2026"

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
