from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Ayarlar tembel okunur: OpenAPI çıkarmak için hiçbir ortam değişkeni gerekmez."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    whisper_cli: str = "whisper-cli"
    whisper_model: str = ""
    fal_key: str = ""
    # fal hesabının eşzamanlı istek sınırı 2; fazlası 'concurrent requests limit' hatası verir
    fal_max_concurrency: int = 2
    data_dir: Path = Path("data")
    privacy_model_dir: Path | None = None
    llm_model: str = "google/gemini-2.5-flash"
    cors_origins: str = "http://localhost:3000"
    log_level: str = "INFO"

    # Cloudflare R2 (opsiyonel). Hepsi doluysa üretilen medya R2'ye yüklenir;
    # boşsa her şey yerelde kalır (yerel geliştirme davranışı değişmez).
    r2_account_id: str = ""
    r2_access_key_id: str = ""
    r2_secret_access_key: str = ""
    r2_bucket: str = ""
    r2_public_base: str = ""

    # Güvenlik. ACCESS_KEY boşsa API kapalı kalır (503); yerel geliştirmede AUTH_DISABLED=true.
    access_key: str = ""
    auth_disabled: bool = False
    # Kayıt yedeğinin şifreleme anahtarı. R2 anahtarından ayrı olmalı (kovayı okuyan çözemesin).
    backup_key: str = ""
    # Günlük fal harcama tavanı (USD) ve IP başına dakikalık istek sınırları
    daily_budget_usd: float = 10.0
    rate_limit_per_min: int = 240
    expensive_per_min: int = 12
    max_video_mb: int = 200

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def local_privacy_models(self) -> Path | None:
        if self.privacy_model_dir is not None:
            return self.privacy_model_dir
        installed = Path(__file__).resolve().parents[2] / ".privacy-models"
        return installed if installed.is_dir() else None


@lru_cache
def get_settings() -> Settings:
    s = Settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s
