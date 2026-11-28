"""Uzun işler arka planda koşar; durum anı kaydındaki `jobs` alanından izlenir."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from app.core import store
from app.schemas.models import Job

log = logging.getLogger("live-again")
_tasks: set[asyncio.Task[None]] = set()


async def _run(memory_id: str, name: str, fn: Callable[[], Awaitable[object]]) -> None:
    cancelled = False
    try:
        await fn()
        status = Job(status="done")
    except asyncio.CancelledError:
        cancelled = True
        status = Job(status="error", error="İşlem iptal edildi.")
    except Exception as e:  # hata kullanıcıya gösterilir
        log.exception("iş başarısız: %s", name)
        status = Job(status="error", error=str(e)[:400])
    try:
        async with store.mutate(memory_id) as m:
            m.jobs[name] = status
    except KeyError:
        pass
    if cancelled:
        raise asyncio.CancelledError


async def start(memory_id: str, name: str, fn: Callable[[], Awaitable[object]]) -> None:
    async with store.mutate(memory_id) as m:
        if m.jobs.get(name, Job()).status == "running":
            raise RuntimeError(f"'{name}' zaten çalışıyor")
        m.jobs[name] = Job(status="running")
    task = asyncio.create_task(_run(memory_id, name, fn))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
