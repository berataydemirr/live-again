"""Erişim denetimi ve temel savunmalar.

- Kimlik: tüm `/api/*` istekleri `X-Access-Key` başlığı ister (aile ile paylaşılan anahtar).
  `<img>`/`<audio>` başlık gönderemediği için medya (`/media/*`, `/api/r2/*`) ayrıca `?k=<medya jetonu>`
  kabul eder. Medya jetonu anahtardan HMAC ile türetilir, yalnız medya okumaya yarar.
- Anahtar ayarlanmamışsa API kapalıdır (503). Yerel geliştirme için `AUTH_DISABLED=true`.
- IP başına dakikalık istek sınırı; pahalı üretim uçları ve hatalı anahtar denemeleri için daha sıkı.
- Her isteğe kimlik (`X-Request-ID`) ve tek satırlık erişim kaydı; güvenlik başlıkları.
"""

import hashlib
import hmac
import logging
import time
import uuid
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.config import get_settings

log = logging.getLogger("live-again.access")

PUBLIC = ("/health", "/docs", "/redoc", "/openapi.json")
MEDIA = ("/media/", "/api/r2/")
# fal'a para harcatan uçlar
EXPENSIVE = (
    "/card",
    "/drafts",
    "/refine",
    "/animate",
    "/videos/direct",
    "/film",
    "/ambient",
    "/speech",
    "/inputs/file",
    "/inputs/images",
    "/finish",
    "/interview/start",
    "/interview/reply",
)
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "cross-origin",
}


def media_token(key: str) -> str:
    return hmac.new(key.encode(), b"live-again-media-v1", hashlib.sha256).hexdigest()[:40]


def _same(a: str, b: str) -> bool:
    return bool(a) and hmac.compare_digest(a.encode(), b.encode())


class _Window:
    """IP başına kayan pencere sayacı (tek süreç, bellek içi)."""

    def __init__(self) -> None:
        self.hits: defaultdict[str, deque[float]] = defaultdict(deque)

    def allow(self, key: str, limit: int, now: float) -> bool:
        q = self.hits[key]
        while q and now - q[0] > 60:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        if len(self.hits) > 10_000:  # bellek şişmesin
            self.hits.clear()
        return True


_window = _Window()


def reset_limits() -> None:
    _window.hits.clear()


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    return fwd.split(",")[0].strip() or (request.client.host if request.client else "?")


def _deny(status: int, detail: str, rid: str) -> JSONResponse:
    return JSONResponse({"detail": detail, "request_id": rid}, status, {"X-Request-ID": rid})


def check_access(request: Request) -> tuple[int, str] | None:
    """Erişim reddi için (durum, mesaj), izinliyse None."""
    s = get_settings()
    path = request.url.path
    if request.method == "OPTIONS" or path in PUBLIC or path.startswith("/docs"):
        return None
    if s.auth_disabled:
        return None
    if not s.access_key:
        return 503, "Sunucuda ACCESS_KEY ayarlanmamış; API kapalı."
    if _same(request.headers.get("x-access-key", ""), s.access_key):
        return None
    if path.startswith(MEDIA) and _same(
        request.query_params.get("k", ""), media_token(s.access_key)
    ):
        return None
    return 401, "Erişim anahtarı eksik ya da yanlış."


class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        rid = request.headers.get("x-request-id", "")[:64] or uuid.uuid4().hex[:12]
        request.state.request_id = rid
        s = get_settings()
        ip = client_ip(request)
        now = time.monotonic()
        t0 = time.perf_counter()
        path = request.url.path

        if request.method != "OPTIONS" and path not in PUBLIC:
            if not _window.allow(f"all:{ip}", s.rate_limit_per_min, now):
                return _deny(429, "Çok fazla istek; bir dakika sonra tekrar deneyin.", rid)
            if request.method == "POST" and path.endswith(EXPENSIVE):
                if not _window.allow(f"exp:{ip}", s.expensive_per_min, now):
                    return _deny(429, "Üretim isteği sınırı aşıldı; biraz bekleyin.", rid)

        denied = check_access(request)
        if denied:
            if denied[0] == 401 and not _window.allow(f"auth:{ip}", 10, now):
                return _deny(429, "Çok fazla hatalı anahtar denemesi.", rid)
            log.warning(
                "erişim reddi %s %s %s ip=%s rid=%s", denied[0], request.method, path, ip, rid
            )
            return _deny(*denied, rid)

        try:
            response = await call_next(request)
        except Exception:
            log.exception("işlenmeyen hata %s %s rid=%s", request.method, path, rid)
            return _deny(500, "Sunucu hatası. Kayıt kimliği: " + rid, rid)
        response.headers["X-Request-ID"] = rid
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if path not in ("/health",):
            log.info(
                "%s %s %d %.0fms ip=%s rid=%s",
                request.method,
                path,
                response.status_code,
                (time.perf_counter() - t0) * 1000,
                ip,
                rid,
            )
        return response
