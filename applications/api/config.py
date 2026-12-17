"""Application settings loaded from environment variables or .env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SCIPLATFORM_", env_file=".env", extra="ignore")

    env: str = "dev"
    edition: str = "oss"  # "oss" | "enterprise"
    auth_mode: str = "local_single_user"  # "local_single_user" | "jwt_rbac"
    serve_web_dist: bool = False
    extra_plugins_dir: str = ""
    database_url: str = "sqlite:///./data/sciplatform.db"
    storage_dir: Path = Path("./data/objects")
    workdir_root: Path = Path("./data/workdirs")
    integrations_dir: Path = Path("./integrations")
    jwt_secret_key: str = "dev-only-insecure-secret-change-in-production-32bytes"
    jwt_algorithm: str = "HS256"
    access_token_exp_minutes: int = 10080
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    default_adapter: str = "local_subprocess"
    auth_rate_limit_per_min: int = 30
    storage_backend: str = "local_cas"
    s3_endpoint_url: str = ""
    s3_bucket: str = ""
    s3_region: str = "us-east-1"
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_prefix: str = "objects"
    collab_ai_endpoint: str = ""
    collab_ai_api_key: str = ""
    collab_ai_model: str = "gpt-4o-mini"
    collab_ai_monthly_token_quota: int = 100000


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
