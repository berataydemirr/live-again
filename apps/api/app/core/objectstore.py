"""Cloudflare R2 nesne depolama katmanı (opsiyonel).

R2 yapılandırılmışsa üretilen medya (fal sentetik çıktıları, `temiz_*` dosyaları, film)
`media/<memory_id>/<ad>` anahtarıyla yüklenir ve kayıttaki adres R2 public adresi olur.
Ham `girdi_*` dosyaları asla yüklenmez. Her yükleme `memory.egress`'e yazılır (kural #2).

R2 yapılandırılmamışsa hiçbir şey yapılmaz: her şey yerelde `/media` üzerinden kalır.
"""

import asyncio
import logging
import mimetypes
import os
import tempfile
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

import boto3

from app.core import store
from app.core.config import get_settings
from app.schemas.models import Egress

log = logging.getLogger("live-again")


def configured() -> bool:
    s = get_settings()
    return bool(
        s.r2_account_id
        and s.r2_access_key_id
        and s.r2_secret_access_key
        and s.r2_bucket
        and s.r2_public_base
    )


def is_remote(url: str) -> bool:
    return configured() and url.startswith(get_settings().r2_public_base.rstrip("/"))


@lru_cache
def _client() -> Any:
    s = get_settings()
    return boto3.client(
        "s3",
        endpoint_url=f"https://{s.r2_account_id}.r2.cloudflarestorage.com",
        aws_access_key_id=s.r2_access_key_id,
        aws_secret_access_key=s.r2_secret_access_key,
        region_name="auto",
    )


_MIME_BY_EXT: dict[str, str] = {
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".mp4": "video/mp4",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def _guess_content_type(name: str, existing: str | None = None) -> str:
    if existing and existing not in ("application/octet-stream", "binary/octet-stream"):
        return existing
    ext = Path(name).suffix.lower()
    if ext in _MIME_BY_EXT:
        return _MIME_BY_EXT[ext]
    guessed, _ = mimetypes.guess_type(name)
    return guessed or "application/octet-stream"


def public_url(key: str) -> str:
    return f"{get_settings().r2_public_base.rstrip('/')}/{key}"


def _upload_file(s3: Any, file_path: str, bucket: str, key: str, content_type: str) -> None:
    try:
        s3.upload_file(file_path, bucket, key, ExtraArgs={"ContentType": content_type})
    except TypeError:
        s3.upload_file(file_path, bucket, key)


async def upload(path: Path, memory_id: str, purpose: str) -> str | None:
    """Dosyayı R2'ye yükler, public adresi döner. R2 kapalıysa None döner.

    Anahtar `media/<memory_id>/<ad>` biçiminde; `store.media_url`'ün yerel rel yoluyla
    birebir aynıdır, böylece R2 <-> yerel eşlemesi kayıpsız olur.
    """
    if not configured():
        return None
    bucket = get_settings().r2_bucket
    key = f"media/{memory_id}/{path.name}"
    content_type = _guess_content_type(path.name)
    await asyncio.to_thread(_upload_file, _client(), str(path), bucket, key, content_type)
    url = public_url(key)
    try:
        async with store.mutate(memory_id) as m:
            m.egress.append(
                Egress(
                    at=store.now(),
                    endpoint=f"r2://{bucket}",
                    purpose=purpose,
                    preview=f"<r2: {key}>",
                    files=[path.name],
                )
            )
    except KeyError:
        # Anı kaydı yoksa (ör. replika restart'ı) egress yazılamaz; dosya zaten yüklendi.
        log.warning("R2 egress kaydı atlandı, anı bulunamadı: %s", memory_id)
    return url


_DOWNLOAD_LOCKS: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


def _atomic_write_bytes(p: Path, content: bytes) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=p.parent, prefix=f".{p.name}.", suffix=".tmp")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_bytes(content)
        os.replace(tmp_path, p)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


async def ensure_local(url: str) -> Path:
    """URL için okunabilir yerel dosya döner.

    Yerelde yoksa ve adres R2 public adresiyse (replika restart'ı sonrası) dosyayı
    scratch'e indirir. Ne yerel ne R2'de varsa FileNotFoundError yükselir.
    """
    p = store.media_path(url)
    if p.exists():
        return p
    if not is_remote(url):
        raise FileNotFoundError(f"Yerel medya bulunamadı: {url}")
    # Herkese açık adres yerine kimlikli S3 isteği: kova özel (public erişim kapalı) olabilir
    key = url[len(get_settings().r2_public_base.rstrip("/")) + 1 :]
    async with _DOWNLOAD_LOCKS[str(p)]:
        if p.exists():
            return p
        try:
            body = await asyncio.to_thread(
                lambda: (
                    _client().get_object(Bucket=get_settings().r2_bucket, Key=key)["Body"].read()
                )
            )
        except Exception as e:
            raise FileNotFoundError(f"R2'de bulunamadı: {key}") from e
        await asyncio.to_thread(_atomic_write_bytes, p, body)
    return p


def open_object(key: str, byte_range: str | None = None) -> tuple[Any, str, int | None, str | None]:
    """R2 nesnesini akış olarak açar: (gövde, içerik tipi, boyut, aralık).

    Bazı ağlar (ör. Türkiye'deki internet sağlayıcıları) `*.r2.dev` adreslerini engelliyor;
    tarayıcı medyayı API üzerinden alabilsin diye kullanılır. Sadece `media/` altı.
    """
    if not configured() or not key.startswith("media/") or ".." in key:
        raise FileNotFoundError(key)
    try:
        kwargs: dict[str, Any] = {"Bucket": get_settings().r2_bucket, "Key": key}
        if byte_range:
            kwargs["Range"] = byte_range
        obj = _client().get_object(**kwargs)
    except Exception as e:
        raise FileNotFoundError(key) from e
    return (
        obj["Body"],
        _guess_content_type(key, obj.get("ContentType")),
        obj.get("ContentLength"),
        obj.get("ContentRange"),
    )
