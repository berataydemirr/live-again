import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.auth_routes import auth_status_router
from app.api.routes import router
from app.core import backup, store
from app.core.auth import UserCreate, UserRead, UserUpdate, auth_backend, fastapi_users
from app.core.config import get_settings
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
    yield


app = FastAPI(
    lifespan=lifespan,
    title="Live Again API",
    version="0.1.0",
    description="Aileler için anı hatırlama: anlatılan anılardan rüyamsı görseller ve film. Kişisel veriler yerelde kalır.",
)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_list, allow_methods=["*"], allow_headers=["*"]
)
app.include_router(auth_status_router)
app.include_router(
    fastapi_users.get_auth_router(auth_backend), prefix="/api/auth/jwt", tags=["auth"]
)
app.include_router(
    fastapi_users.get_register_router(UserRead, UserCreate), prefix="/api/auth", tags=["auth"]
)
app.include_router(
    fastapi_users.get_users_router(UserRead, UserUpdate), prefix="/api/users", tags=["users"]
)
app.include_router(router)

(settings.data_dir / "media").mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=settings.data_dir / "media"), name="media")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
