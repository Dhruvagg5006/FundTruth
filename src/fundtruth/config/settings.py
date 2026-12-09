from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://fundtruth:fundtruth_dev@localhost:5432/fundtruth"
    raw_data_dir: Path = Path("data/raw")
    staging_data_dir: Path = Path("data/staging")


settings = Settings()