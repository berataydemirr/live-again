"""fal çağrılarının tek kapısı. Her çağrı önce dışa veri kaydına yazılır, sonra gönderilir.

- Metin alanları gönderilmeden önce `assert_clean` ile son kez taranır.
- Yüklenecek dosya sadece `privacy.media` ile temizlenmiş kopya olabilir (çağıran garanti eder).
- Her çıktı hemen indirilir; fal adresleri kalıcı değildir.
"""

import asyncio
import json
import os
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

import fal_client
import httpx

from app.core import objectstore, store
from app.core.config import get_settings
from app.integrations.fal.registry import Model
from app.privacy.text import assert_clean
from app.schemas.models import Egress, Person

TEXT_KEYS = ("prompt", "system_prompt", "lyrics", "text")
DIRECT_ROLES = {"llm", "vision"}
DIRECT_TIMEOUT_SECONDS = 60.0
QUEUE_TIMEOUT_SECONDS = 300.0
# Video ve müzik kuyrukta uzun bekleyebiliyor
ROLE_TIMEOUT_SECONDS = {"video": 900.0, "music": 600.0, "music_fallback": 600.0}
_SEMAPHORES: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = WeakKeyDictionary()


def _semaphore() -> asyncio.Semaphore:
    loop = asyncio.get_running_loop()
    sem = _SEMAPHORES.get(loop)
    if sem is None:
        sem = asyncio.Semaphore(max(1, get_settings().fal_max_concurrency))
        _SEMAPHORES[loop] = sem
    return sem


def _ensure_key() -> None:
    key = get_settings().fal_key
    if key and not os.environ.get("FAL_KEY"):
        os.environ["FAL_KEY"] = key


def _preview(args: dict[str, Any]) -> str:
    def short(v: Any) -> Any:
        if isinstance(v, str) and v.startswith("http"):
            return "<dosya: " + v.rsplit("/", 1)[-1][:24] + ">"
        if isinstance(v, list):
            return [short(x) for x in v]
        if isinstance(v, dict):
            return {k: short(x) for k, x in v.items()}
        return v

    return json.dumps(short(args), ensure_ascii=False)[:1500]


async def upload(path: Path) -> str:
    _ensure_key()
    return await fal_client.upload_file_async(path)


def spent_today() -> float:
    """Bugün (UTC) tüm anılarda fal'a yazılan tahmini harcama. Kayıtlar yedekten döndüğü için
    yeniden başlatma tavanı sıfırlamaz."""
    today = store.now()[:10]
    return sum(
        e.cost_usd for m in store.list_memories() for e in m.egress if e.at.startswith(today)
    )


async def _record(
    memory_id: str,
    model: Model,
    args: dict[str, Any],
    purpose: str,
    files: list[str] | None,
    cost: float,
) -> None:
    async with store.mutate(memory_id) as m:
        m.egress.append(
            Egress(
                at=store.now(),
                endpoint=model.endpoint,
                purpose=purpose,
                preview=_preview(args),
                files=files or [],
                cost_usd=round(cost, 4),
            )
        )
        m.cost_usd = round(m.cost_usd + cost, 4)


async def call(
    memory_id: str,
    model: Model,
    args: dict[str, Any],
    purpose: str,
    cost: float,
    person: Person | None = None,
    files: list[str] | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    _ensure_key()
    for k in TEXT_KEYS:
        if isinstance(args.get(k), str):
            assert_clean(args[k], person)

    # Eşzamanlı çağrılar tavanı en fazla birkaç çağrı kadar aşabilir; kabul edilebilir
    spent = await asyncio.to_thread(spent_today)
    cap = get_settings().daily_budget_usd
    if cap > 0 and spent + cost > cap:
        raise ValueError(
            f"Günlük harcama sınırına ulaşıldı (${spent:.2f} / ${cap:.2f}). Yarın tekrar deneyin."
        )
    await _record(memory_id, model, args, purpose, files, cost)

    for attempt in range(RATE_RETRIES + 1):
        try:
            return await _execute(model, args, timeout_seconds)
        except Exception as e:
            # fal hesabı aynı anda sınırlı iş kabul ediyor; dolunca kısa bekleyip yeniden dene
            if attempt == RATE_RETRIES or not _is_rate_limited(e):
                raise
            await asyncio.sleep(2.0 * (attempt + 1))
    raise RuntimeError("ulaşılamaz")


RATE_RETRIES = 4


def _is_rate_limited(e: Exception) -> bool:
    text = str(e).lower()
    return "concurrent requests limit" in text or "429" in text or "rate limit" in text


async def _execute(
    model: Model, args: dict[str, Any], timeout_seconds: float | None
) -> dict[str, Any]:
    async with _semaphore():
        if model.role in DIRECT_ROLES:
            result = await asyncio.wait_for(
                fal_client.run_async(model.endpoint, arguments=args),
                timeout=timeout_seconds or DIRECT_TIMEOUT_SECONDS,
            )
        else:
            handle = await fal_client.submit_async(model.endpoint, arguments=args)
            try:
                result = await asyncio.wait_for(
                    handle.get(),
                    timeout=timeout_seconds
                    or ROLE_TIMEOUT_SECONDS.get(model.role, QUEUE_TIMEOUT_SECONDS),
                )
            except (asyncio.CancelledError, TimeoutError) as e:
                try:
                    await asyncio.shield(handle.cancel())
                except Exception:
                    pass
                if isinstance(e, TimeoutError):
                    raise TimeoutError(
                        f"{model.endpoint} zaman aşımına uğradı; fal kuyruğu yoğun olabilir, yeniden deneyin."
                    ) from e
                raise
    return dict(result)


async def persist(
    url: str,
    memory_id: str,
    name: str,
    purpose: str = "medya arşivi",
    *,
    archive: bool = True,
) -> str:
    """fal çıktısını yerel medya klasörüne indirir; kalıcı adresi döndürür.

    R2 yapılandırılmışsa ve `archive` açıksa dosya R2'ye yüklenir; değilse /media adresi.
    """
    d = store.media_dir(memory_id)
    d.mkdir(parents=True, exist_ok=True)
    ext = Path(url.split("?")[0]).suffix or ".bin"
    path = d / f"{name}{ext}"
    async with httpx.AsyncClient(timeout=120, follow_redirects=True) as c:
        r = await c.get(url)
        r.raise_for_status()
        path.write_bytes(r.content)
    if not archive:
        return store.media_url(path)
    return await objectstore.upload(path, memory_id, purpose) or store.media_url(path)
