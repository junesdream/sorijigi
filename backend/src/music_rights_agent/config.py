"""Application settings loaded from environment variables and .env."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    frontend_origin: str = "http://localhost:3000"
    data_dir: Path = Path("./data")
    langsmith_project: str = "music-rights-agent"
    embedding_model: str = "openai/text-embedding-3-small"

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def policies_dir(self) -> Path:
        return self.data_dir / "policies"


@lru_cache
def get_settings() -> Settings:
    return Settings()
