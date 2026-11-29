"""Kayıt yedeği: kişi ve anı kayıtları R2'de şifreli tutulur, sunucu yeniden başlayınca geri yüklenir.

Neden: FastAPI Cloud'da disk geçicidir; deploy, uyku veya çökme sonrası kayıtlar siliniyordu.
Neden şifreli: R2 kovası herkese açık (`r2.dev`) ve kayıtlar gerçek isimlerin jeton eşleşmesini
taşır. Dosyalar AES-GCM ile şifrelenir; anahtar, sunucudaki gizli R2 anahtarından türetilir
(ek ayar gerekmez, anahtar hiçbir yere yazılmaz). R2 kapalıysa hiçbir şey yapılmaz.
"""

import hashlib
import logging
import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings

log = logging.getLogger("live-again")
PREFIX = "records"
KINDS = ("users", "persons", "memories")
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kayit-yedegi")


def enabled() -> bool:
    from app.core import objectstore

    return objectstore.configured()


@lru_cache
def _aead(secret: str) -> AESGCM:
    key = hashlib.sha256(b"live-again-records-v1:" + secret.encode()).digest()
    return AESGCM(key)


def encrypt(plain: bytes, secret: str) -> bytes:
    nonce = os.urandom(12)
    return nonce + _aead(secret).encrypt(nonce, plain, PREFIX.encode())


def decrypt(blob: bytes, secret: str) -> bytes:
    return _aead(secret).decrypt(blob[:12], blob[12:], PREFIX.encode())


def _put(kind: str, rid: str, text: str) -> None:
    from app.core import objectstore

    s = get_settings()
    try:
        objectstore._client().put_object(
            Bucket=s.r2_bucket,
            Key=f"{PREFIX}/{kind}/{rid}.bin",
            Body=encrypt(text.encode("utf-8"), s.r2_secret_access_key),
            ContentType="application/octet-stream",
        )
    except Exception:  # yedek başarısızlığı uygulamayı durdurmaz
        log.exception("kayıt yedeklenemedi: %s/%s", kind, rid)


def push(kind: str, rid: str, text: str) -> None:
    """Kaydı arka planda (sırayla) R2'ye yazar. Çağıranı bekletmez."""
    if enabled():
        _pool.submit(_put, kind, rid, text)


def push_sync(kind: str, rid: str, text: str) -> None:
    """Kaydı eşzamanlı olarak R2'ye yazar (kayıt/parola gibi kritik anlar için)."""
    if enabled():
        _put(kind, rid, text)


def restore(data_dir: Path) -> int:
    """R2'deki şifreli kayıtları yerel diske geri yükler (yerelde olmayanları). Sayıyı döner."""
    if not enabled():
        return 0
    from app.core import objectstore

    s = get_settings()
    client = objectstore._client()
    count = 0
    for page in client.get_paginator("list_objects_v2").paginate(
        Bucket=s.r2_bucket, Prefix=f"{PREFIX}/"
    ):
        for obj in page.get("Contents", []):
            parts = obj["Key"].split("/")
            if len(parts) != 3 or parts[1] not in KINDS or not parts[2].endswith(".bin"):
                continue
            target = data_dir / parts[1] / (parts[2][: -len(".bin")] + ".json")
            if target.exists():
                continue
            try:
                blob = client.get_object(Bucket=s.r2_bucket, Key=obj["Key"])["Body"].read()
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(decrypt(blob, s.r2_secret_access_key))
                count += 1
            except Exception:
                log.exception("kayıt geri yüklenemedi: %s", obj["Key"])
    return count
