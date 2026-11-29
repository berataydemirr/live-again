"""Yerel depo: kişiler, anılar ve medya `DATA_DIR` altında JSON ve dosya olarak durur.

Aile verisi bulut veritabanına gitmez (KVKK). Uzun fal çağrıları kilit dışında yapılır,
sonuç `mutate` ile diske taze okunarak yazılır; paralel işler birbirini ezmez.
"""

import asyncio
import json
import logging
import os
import re
import shutil
import tempfile
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from pydantic import ValidationError

from app.core import backup
from app.core.config import get_settings
from app.schemas.models import Memory, Person

log = logging.getLogger("live-again")
_locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:10]


_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


def _valid(rid: str) -> bool:
    """Kayıt kimliği dosya adına dönüşür; yol karakterleri ("..", "/", "\\") reddedilir."""
    return bool(_ID.fullmatch(rid))


def _dir(name: str) -> Path:
    p = get_settings().data_dir / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def media_dir(memory_id: str) -> Path:
    return _dir("media") / memory_id


def media_url(path: Path) -> str:
    rel = path.resolve().relative_to((get_settings().data_dir / "media").resolve())
    return "/media/" + rel.as_posix()


def media_path(url: str) -> Path:
    if "://" in url:
        # R2 gibi mutlak adres: anahtar `media/<memory_id>/<ad>` yereldeki yolla aynıdır.
        # Dosya yerelde olmayabilir; okumadan önce objectstore.ensure_local kullanılır.
        return get_settings().data_dir / urlparse(url).path.lstrip("/")
    return get_settings().data_dir / "media" / url.removeprefix("/media/")


# ---------- kişiler ----------


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_name, path)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def save_person(p: Person) -> Person:
    if not _valid(p.id):
        raise ValueError("Geçersiz kişi kimliği")
    text = p.model_dump_json(indent=2)
    _atomic_write_text(_dir("persons") / f"{p.id}.json", text)
    backup.push("persons", p.id, text)
    return p


def get_person(pid: str) -> Person | None:
    if not _valid(pid):
        return None
    f = _dir("persons") / f"{pid}.json"
    if not f.exists():
        return None
    try:
        return Person.model_validate_json(f.read_text(encoding="utf-8"))
    except (ValidationError, ValueError, OSError):
        log.warning("bozuk kişi kaydı atlandı: %s", f.name)
        return None


def list_persons() -> list[Person]:
    out: list[Person] = []
    for f in sorted(_dir("persons").glob("*.json")):
        try:
            out.append(Person.model_validate_json(f.read_text(encoding="utf-8")))
        except (ValidationError, ValueError, OSError):
            log.warning("bozuk kişi kaydı atlandı: %s", f.name)
    return out


# ---------- anılar ----------


def _mem_file(mid: str) -> Path:
    return _dir("memories") / f"{mid}.json"


def save_memory(m: Memory) -> Memory:
    if not _valid(m.id):
        raise ValueError("Geçersiz anı kimliği")
    text = m.model_dump_json(indent=2)
    _atomic_write_text(_mem_file(m.id), text)
    backup.push("memories", m.id, text)
    return m


def get_memory(mid: str) -> Memory | None:
    if not _valid(mid):
        return None
    f = _mem_file(mid)
    if not f.exists():
        return None
    try:
        return Memory.model_validate_json(f.read_text(encoding="utf-8"))
    except (ValidationError, ValueError, OSError):
        log.warning("bozuk anı kaydı atlandı: %s", f.name)
        return None


def list_memories(person_id: str | None = None) -> list[Memory]:
    out: list[Memory] = []
    for f in _dir("memories").glob("*.json"):
        try:
            out.append(Memory.model_validate_json(f.read_text(encoding="utf-8")))
        except (ValidationError, ValueError, OSError):
            log.warning("bozuk anı kaydı atlandı: %s", f.name)
    if person_id:
        out = [m for m in out if m.person_id == person_id]
    return sorted(out, key=lambda m: m.created_at, reverse=True)


@asynccontextmanager
async def mutate(mid: str) -> AsyncIterator[Memory]:
    async with _locks[mid]:
        m = get_memory(mid)
        if m is None:
            raise KeyError(mid)
        yield m
        save_memory(m)


def delete_memory(mid: str) -> bool:
    """Anıyı kalıcı olarak siler: kayıt, yerel medya, R2 medyası ve şifreli yedek."""
    if not _valid(mid):
        return False
    f = _mem_file(mid)
    existed = f.exists()
    f.unlink(missing_ok=True)
    shutil.rmtree(media_dir(mid), ignore_errors=True)
    backup.remove("memories", mid, media_prefix=f"media/{mid}/")
    _locks.pop(mid, None)
    return existed


def delete_person(pid: str) -> int:
    """Kişiyi ve tüm anılarını kalıcı olarak siler. Silinen anı sayısını döner."""
    if not _valid(pid):
        return 0
    count = 0
    for m in list_memories(pid):
        count += delete_memory(m.id)
    (_dir("persons") / f"{pid}.json").unlink(missing_ok=True)
    backup.remove("persons", pid)
    return count


def dump(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False)
