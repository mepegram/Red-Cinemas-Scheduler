import os
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_app_env() -> Literal["development", "production", "test"]:
    if os.getenv("VERCEL", "").lower() in {"1", "true"}:
        return "production"
    return "development"


def _default_demo_seed() -> bool:
    return _default_app_env() == "development"


class Settings(BaseSettings):
    app_env: Literal["development", "production", "test"] = Field(
        default_factory=_default_app_env
    )
    database_url: str = "sqlite:///./red_cinemas.db"
    database_url_unpooled: str | None = None
    sqlite_source_url: str = "sqlite:///./red_cinemas.db"
    jwt_secret: str = "development-only-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60
    invitation_expire_hours: int = 72
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    enable_demo_seed: bool = Field(default_factory=_default_demo_seed)

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.app_env != "production":
            return self

        if (
            len(self.jwt_secret) < 32
            or self.jwt_secret in {
                "development-only-secret-change-me",
                "change-this-in-production",
            }
        ):
            raise ValueError("Production requires a unique JWT_SECRET of at least 32 characters")

        database_scheme = urlsplit(self.database_url).scheme
        if database_scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
            raise ValueError("Production DATABASE_URL must use PostgreSQL")

        origins = self.cors_origin_list
        if not origins:
            raise ValueError("Production CORS_ORIGINS must contain explicit HTTPS origins")
        for origin in origins:
            parsed_origin = urlsplit(origin)
            if (
                origin == "*"
                or parsed_origin.scheme != "https"
                or not parsed_origin.netloc
                or parsed_origin.path not in {"", "/"}
                or parsed_origin.query
                or parsed_origin.fragment
            ):
                raise ValueError(
                    "Production CORS_ORIGINS must contain explicit HTTPS origins"
                )

        if self.enable_demo_seed:
            raise ValueError("Demo data seeding must be disabled in production")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
