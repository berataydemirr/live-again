from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ayarlar tembel okunur: OpenAPI çıkarmak için hiçbir ortam değişkeni gerekmez."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    whisper_cli: str = "whisper-cli"
    whisper_model: str = ""
    fal_key: str = ""
    data_dir: Path = Path("data")
    llm_model: str = "google/gemini-2.5-flash"
    cors_origins: str = "http://localhost:3000"
    log_level: str = "INFO"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
