from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=PROJECT_ROOT / ".env", env_prefix="AEGIS_", extra="ignore")

    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'data' / 'local' / 'aegis.db').as_posix()}"
    api_host: str = "127.0.0.1"
    api_port: int = 8010
    web_origin: str = "http://127.0.0.1:3000"
    lm_studio_url: str = "http://127.0.0.1:1234/v1"
    lm_studio_model: str = ""
    openai_api_key: str = ""
    fred_api_key: str = ""
    news_query: str = "(foreign exchange OR central bank OR interest rates)"
    upload_limit_bytes: int = 5 * 1024 * 1024
    local_data_dir: Path | None = None

    @property
    def sample_dir(self) -> Path:
        return PROJECT_ROOT / "data" / "sample"

    @property
    def local_dir(self) -> Path:
        return self.local_data_dir or PROJECT_ROOT / "data" / "local"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.local_dir.mkdir(parents=True, exist_ok=True)
    return settings
