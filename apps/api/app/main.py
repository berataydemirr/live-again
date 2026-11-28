import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import get_settings

settings = get_settings()
logging.basicConfig(level=settings.log_level)

app = FastAPI(
    title="Live Again API",
    version="0.1.0",
    description="Aileler için anı hatırlama: anlatılan anılardan rüyamsı görseller ve film. Kişisel veriler yerelde kalır.",
)
app.add_middleware(
    CORSMiddleware, allow_origins=settings.cors_list, allow_methods=["*"], allow_headers=["*"]
)
app.include_router(router)

(settings.data_dir / "media").mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=settings.data_dir / "media"), name="media")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
