"""Ortak test yardımcıları."""

import uuid
from collections.abc import Awaitable, Callable, Iterator
from typing import Any

import pytest

from app.core.auth import UserDoc, current_active_user
from app.integrations.fal import client
from app.main import app

FalFake = Callable[[str, dict[str, Any]], Awaitable[dict[str, Any]]]

TEST_USER_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
TEST_USER = UserDoc(
    id=TEST_USER_ID,
    email="test@example.com",
    hashed_password="x",
    is_active=True,
    is_verified=True,
    display_name="Test Kullanıcı",
)


@pytest.fixture(autouse=True)
def _override_auth(request: pytest.FixtureRequest) -> Iterator[None]:
    """real_auth işaretli olmayan testlerde varsayılan test kullanıcısını bağlar."""
    if request.node.get_closest_marker("real_auth"):
        yield
        return
    app.dependency_overrides[current_active_user] = lambda: TEST_USER
    try:
        yield
    finally:
        app.dependency_overrides.pop(current_active_user, None)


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
