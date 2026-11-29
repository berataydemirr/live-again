"""Yerel depo: kişiler, anılar ve medya `DATA_DIR` altında JSON ve dosya olarak durur.

Aile verisi bulut veritabanına gitmez (KVKK). Uzun fal çağrıları kilit dışında yapılır,
sonuç `mutate` ile diske taze okunarak yazılır; paralel işler birbirini ezmez.
"""

import asyncio
import json
import os
import tempfile
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from app.core import backup
from app.core.config import get_settings
from app.schemas.models import Memory, Person

_locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:10]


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
    text = p.model_dump_json(indent=2)
    _atomic_write_text(_dir("persons") / f"{p.id}.json", text)
    backup.push("persons", p.id, text)
    return p


def get_person(pid: str) -> Person | None:
    f = _dir("persons") / f"{pid}.json"
    return Person.model_validate_json(f.read_text(encoding="utf-8")) if f.exists() else None


def list_persons(owner_id: str | None = None) -> list[Person]:
    out = [
        Person.model_validate_json(f.read_text(encoding="utf-8"))
        for f in sorted(_dir("persons").glob("*.json"))
    ]
    if owner_id is not None:
        out = [p for p in out if p.owner_id == owner_id]
    return out


# ---------- anılar ----------


def _mem_file(mid: str) -> Path:
    return _dir("memories") / f"{mid}.json"


def save_memory(m: Memory) -> Memory:
    text = m.model_dump_json(indent=2)
    _atomic_write_text(_mem_file(m.id), text)
    backup.push("memories", m.id, text)
    return m


def get_memory(mid: str) -> Memory | None:
    f = _mem_file(mid)
    return Memory.model_validate_json(f.read_text(encoding="utf-8")) if f.exists() else None


def list_memories(person_id: str | None = None, owner_id: str | None = None) -> list[Memory]:
    out = [
        Memory.model_validate_json(f.read_text(encoding="utf-8"))
        for f in _dir("memories").glob("*.json")
    ]
    if owner_id is not None:
        out = [m for m in out if m.owner_id == owner_id]
    if person_id:
        out = [m for m in out if m.person_id == person_id]
    return sorted(out, key=lambda m: m.created_at, reverse=True)


def claim_legacy_records(owner_id: str) -> int:
    """Sahipsiz (owner_id=='') eski kişi ve anı kayıtlarını ilk kullanıcıya devreder."""
    claimed = 0
    for p in list_persons():
        if p.owner_id == "":
            save_person(p.model_copy(update={"owner_id": owner_id}))
            claimed += 1
    for m in list_memories():
        if m.owner_id == "":
            save_memory(m.model_copy(update={"owner_id": owner_id}))
            claimed += 1
    return claimed


# ---------- kullanıcılar ----------


def user_file(uid: str) -> Path:
    return _dir("users") / f"{uid}.json"


def list_user_files() -> list[Path]:
    return sorted(_dir("users").glob("*.json"))


def write_user_json(uid: str, text: str) -> None:
    _atomic_write_text(user_file(uid), text)
    backup.push_sync("users", uid, text)


def delete_user_file(uid: str) -> None:
    f = user_file(uid)
    if f.exists():
        f.unlink()


@asynccontextmanager
async def mutate(mid: str) -> AsyncIterator[Memory]:
    async with _locks[mid]:
        m = get_memory(mid)
        if m is None:
            raise KeyError(mid)
        yield m
        save_memory(m)


def dump(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False)
