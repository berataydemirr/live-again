import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core import backup, store
from app.core.config import get_settings
from app.core.security import SecurityMiddleware
from app.schemas.models import Job

settings = get_settings()
logging.basicConfig(level=settings.log_level)

log = logging.getLogger("live-again")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Açılışta R2'deki şifreli kayıtları geri yükler, yarım kalan işleri kapatır."""
    try:
        n = await asyncio.to_thread(backup.restore, settings.data_dir)
        if n:
            log.info("%d kayıt R2 yedeğinden geri yüklendi", n)
    except Exception:
        log.exception("kayıt yedeği geri yüklenemedi")
    for m in store.list_memories():
        stuck = [k for k, j in m.jobs.items() if j.status == "running"]
        if stuck:
            for k in stuck:
                m.jobs[k] = Job(status="error", error="Sunucu yeniden başladı, tekrar deneyin.")
            store.save_memory(m)
    if not settings.access_key and not settings.auth_disabled:
        log.error("ACCESS_KEY ayarlanmamış: /api uçları 503 dönecek")
    if not settings.backup_key and backup.enabled():
        log.warning(
            "BACKUP_KEY ayarlanmamış: yedekler R2 anahtarından türetilen anahtarla şifreleniyor"
        )
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Live Again API",
    version="0.1.0",
    description=(
        "Aileler için anı hatırlama: anlatılan anılardan rüyamsı görseller ve film. "
        "Kişisel veriler maskelenmeden dış servislere gitmez. Tüm /api uçları X-Access-Key ister."
    ),
)
# Sıra önemli: en son eklenen en dıştadır. CORS dışta olmalı ki 401/429 yanıtları da tarayıcıya ulaşsın.
app.add_middleware(SecurityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_list,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["content-type", "x-access-key", "x-request-id", "range"],
    expose_headers=["x-request-id", "content-range", "accept-ranges"],
)
app.include_router(router)

(settings.data_dir / "media").mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=settings.data_dir / "media"), name="media")


@app.get("/health")
def health() -> dict[str, str | bool]:
    return {"status": "ok", "auth": bool(settings.access_key) and not settings.auth_disabled}
