from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

AppEnv = Literal["development", "test", "staging", "production"]
EmailProvider = Literal["brevo", "stub"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_env: AppEnv = Field(default="development", alias="APP_ENV")
    database_url: str = Field(
        default="postgresql+asyncpg://realtimechat:realtimechat@localhost:5432/realtimechat",
        alias="DATABASE_URL",
    )
    database_migration_url: str | None = Field(default=None, alias="DATABASE_MIGRATION_URL")
    jwt_secret_key: str = Field(default="", alias="JWT_SECRET_KEY")
    jwt_access_token_ttl_seconds: int = Field(
        default=900,
        ge=60,
        le=3600,
        alias="JWT_ACCESS_TOKEN_TTL_SECONDS",
    )
    cors_allowed_origins: str = Field(
        default="http://localhost:5173",
        alias="CORS_ALLOWED_ORIGINS",
    )
    frontend_base_url: str = Field(default="http://localhost:5173", alias="FRONTEND_BASE_URL")
    session_inactivity_days: int = Field(default=30, ge=1, alias="SESSION_INACTIVITY_DAYS")
    email_provider: EmailProvider = Field(default="brevo", alias="EMAIL_PROVIDER")
    brevo_api_key: str = Field(default="", alias="BREVO_API_KEY")
    email_from_address: str = Field(default="", alias="EMAIL_FROM_ADDRESS")
    email_from_name: str = Field(default="RealTimeChat", alias="EMAIL_FROM_NAME")
    trust_proxy_headers: bool = Field(default=False, alias="TRUST_PROXY_HEADERS")
    trusted_proxy_count: int = Field(default=1, ge=1, alias="TRUSTED_PROXY_COUNT")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @model_validator(mode="after")
    def validate_runtime_security(self) -> Settings:
        if self.app_env != "test":
            if self.email_provider != "brevo":
                raise ValueError("EMAIL_PROVIDER must be 'brevo' when APP_ENV is not 'test'.")
            if not self.brevo_api_key.strip():
                raise ValueError("BREVO_API_KEY must be set when APP_ENV is not 'test'.")
            if not self.email_from_address.strip():
                raise ValueError("EMAIL_FROM_ADDRESS must be set when APP_ENV is not 'test'.")
            if len(self.jwt_secret_key) < 32:
                raise ValueError(
                    "JWT_SECRET_KEY must be at least 32 characters when APP_ENV is not 'test'."
                )
            if self.jwt_secret_key.strip().lower().startswith("replace-with-"):
                raise ValueError("JWT_SECRET_KEY must not use an example placeholder value.")
            if "*" in self.cors_origins_list:
                raise ValueError("CORS_ALLOWED_ORIGINS must not contain wildcard '*'.")
            if self.app_env in {"staging", "production"}:
                if not self.normalized_frontend_base_url.startswith("https://"):
                    raise ValueError(
                        "FRONTEND_BASE_URL must use https:// in staging and production."
                    )
                if any(not origin.startswith("https://") for origin in self.cors_origins_list):
                    raise ValueError(
                        "CORS_ALLOWED_ORIGINS must use https:// in staging and production."
                    )
                lowered_db = self.database_url.lower()
                if (
                    "realtimechat:realtimechat@localhost" in lowered_db
                    or "realtimechat:realtimechat@127.0.0.1" in lowered_db
                ):
                    raise ValueError(
                        "DATABASE_URL must not use default local dev credentials "
                        "in staging and production."
                    )
        elif not self.jwt_secret_key:
            raise ValueError("JWT_SECRET_KEY must be set.")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.cors_allowed_origins.split(",")
            if origin.strip()
        ]

    @property
    def effective_migration_url(self) -> str:
        if self.database_migration_url and self.database_migration_url.strip():
            return self.database_migration_url.strip()
        return self.database_url

    @property
    def normalized_frontend_base_url(self) -> str:
        return self.frontend_base_url.strip().rstrip("/")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
