"""Ortak test yardımcıları."""

from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from app.integrations.fal import client

FalFake = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]


class _Handle:
    def __init__(self, coro: Awaitable[dict[str, Any]]) -> None:
        self._coro = coro

    async def get(self) -> dict[str, Any]:
        return await self._coro

    async def cancel(self) -> None:
        return None


def patch_fal(monkeypatch: pytest.MonkeyPatch, fake: FalFake) -> None:
    """client.call'ın iki yolunu (run_async ve submit_async) aynı sahte fonksiyona bağlar."""

    async def run_async(endpoint: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return await fake(endpoint, arguments)

    async def submit_async(endpoint: str, arguments: dict[str, Any]) -> _Handle:
        return _Handle(fake(endpoint, arguments))

    monkeypatch.setattr(client.fal_client, "run_async", run_async)
    monkeypatch.setattr(client.fal_client, "submit_async", submit_async)


@pytest.fixture(autouse=True)
def _open_api(monkeypatch: pytest.MonkeyPatch) -> None:
    """Testlerde kimlik ve hız sınırı devre dışı; güvenlik testleri bunları kendisi açar."""
    from app.core import security
    from app.core.config import get_settings

    s = get_settings()
    monkeypatch.setattr(s, "auth_disabled", True)
    monkeypatch.setattr(s, "rate_limit_per_min", 100_000)
    monkeypatch.setattr(s, "expensive_per_min", 100_000)
    monkeypatch.setattr(s, "daily_budget_usd", 0.0)
    security.reset_limits()
