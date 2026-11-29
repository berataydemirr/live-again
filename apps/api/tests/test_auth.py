"""Kimlik doğrulama ve kullanıcı izolasyonu testleri (gerçek fastapi-users akışı)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core import backup, store
from app.core.config import get_settings
from app.main import app
from app.schemas.models import Memory, Person

pytestmark = pytest.mark.real_auth


@pytest.fixture(autouse=True)
def _isolated_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AUTH_SECRET", "test-secret-for-auth-suite-at-least-32-chars")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _register_and_login(
    client: TestClient, email: str, password: str = "gizli123", display_name: str = ""
) -> dict[str, str]:
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "display_name": display_name},
    )
    assert reg.status_code == 201, reg.text
    login = client.post(
        "/api/auth/jwt/login",
        data={"username": email, "password": password},
    )
    assert login.status_code == 200, login.text
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_auth_status_transitions() -> None:
    with TestClient(app) as client:
        r0 = client.get("/api/auth/status")
        assert r0.status_code == 200
        assert r0.json() == {
            "mode": "setup",
            "user_count": 0,
            "single_user_email": None,
            "single_user_display_name": None,
        }

        _register_and_login(client, "anne@aile.example.com", display_name="Ayşe")
        r1 = client.get("/api/auth/status")
        assert r1.status_code == 200
        assert r1.json() == {
            "mode": "single",
            "user_count": 1,
            "single_user_email": "anne@aile.example.com",
            "single_user_display_name": "Ayşe",
        }

        _register_and_login(client, "baba@aile.example.com", display_name="Mehmet")
        r2 = client.get("/api/auth/status")
        assert r2.status_code == 200
        assert r2.json() == {
            "mode": "multi",
            "user_count": 2,
            "single_user_email": None,
            "single_user_display_name": None,
        }


def test_unauthenticated_requests_rejected() -> None:
    with TestClient(app) as client:
        assert client.get("/api/config").status_code == 200
        assert client.get("/api/persons").status_code == 401
        assert client.get("/api/memories").status_code == 401
        assert client.get("/api/users/me").status_code == 401


def test_register_validation_and_me() -> None:
    with TestClient(app) as client:
        short_pw = client.post(
            "/api/auth/register",
            json={"email": "kisa@aile.example.com", "password": "123", "display_name": "Kısa"},
        )
        assert short_pw.status_code == 400

        headers = _register_and_login(client, "ali@aile.example.com", display_name="Ali")
        me = client.get("/api/users/me", headers=headers)
        assert me.status_code == 200
        assert me.json()["email"] == "ali@aile.example.com"
        assert me.json()["display_name"] == "Ali"

        dup = client.post(
            "/api/auth/register",
            json={"email": "ali@aile.example.com", "password": "gizli123", "display_name": "Ali2"},
        )
        assert dup.status_code == 400


def test_per_user_isolation_and_idor_returns_404() -> None:
    with TestClient(app) as client:
        h_a = _register_and_login(client, "usera@aile.example.com", display_name="User A")
        h_b = _register_and_login(client, "userb@aile.example.com", display_name="User B")

        p_a = client.post("/api/persons", json={"display_name": "Dede A"}, headers=h_a)
        assert p_a.status_code == 200
        pid_a = p_a.json()["id"]

        m_a = client.post("/api/memories", json={"person_id": pid_a, "title": "Boğaz"}, headers=h_a)
        assert m_a.status_code == 200
        mid_a = m_a.json()["id"]

        # User B sees empty lists and gets 404 on User A resources.
        assert client.get("/api/persons", headers=h_b).json() == []
        assert client.get("/api/memories", headers=h_b).json() == []
        assert (
            client.put(
                f"/api/persons/{pid_a}", json={"display_name": "Hack"}, headers=h_b
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/persons/{pid_a}/redact-preview",
                json={"text": "Merhaba"},
                headers=h_b,
            ).status_code
            == 404
        )
        assert (
            client.post(
                "/api/memories",
                json={"person_id": pid_a, "title": "Hack"},
                headers=h_b,
            ).status_code
            == 404
        )
        assert client.get(f"/api/memories/{mid_a}", headers=h_b).status_code == 404
        assert (
            client.post(
                f"/api/memories/{mid_a}/inputs/text",
                json={"text": "Gizli ek"},
                headers=h_b,
            ).status_code
            == 404
        )


def test_legacy_claim_on_first_user_only() -> None:
    store.save_person(Person(id="legacy_p", display_name="Eski Büyükanne"))
    store.save_memory(
        Memory(id="legacy_m", person_id="legacy_p", title="Eski Anı", created_at=store.now())
    )

    with TestClient(app) as client:
        h_first = _register_and_login(client, "ilk@aile.example.com", display_name="İlk")
        h_second = _register_and_login(client, "ikinci@aile.example.com", display_name="İkinci")

        persons_1 = client.get("/api/persons", headers=h_first).json()
        memories_1 = client.get("/api/memories", headers=h_first).json()
        assert [p["id"] for p in persons_1] == ["legacy_p"]
        assert [m["id"] for m in memories_1] == ["legacy_m"]

        assert client.get("/api/persons", headers=h_second).json() == []
        assert client.get("/api/memories", headers=h_second).json() == []


def test_r2_records_prefix_blocked_and_users_in_backup_kinds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "users" in backup.KINDS

    with TestClient(app) as client:
        assert client.get("/api/r2/records/users/abc.bin").status_code == 404

    secret = "r2-secret"
    encrypted = backup.encrypt(b'{"id": "u1"}', secret)

    class _FakeBody:
        def __init__(self, data: bytes) -> None:
            self._data = data

        def read(self) -> bytes:
            return self._data

    class _FakePaginator:
        def paginate(self, **_: object) -> list[dict[str, object]]:
            return [{"Contents": [{"Key": "records/users/u1.bin"}]}]

    class _FakeS3:
        def get_paginator(self, _: str) -> _FakePaginator:
            return _FakePaginator()

        def get_object(self, **_: object) -> dict[str, object]:
            return {"Body": _FakeBody(encrypted)}

    from app.core import objectstore

    monkeypatch.setattr(objectstore, "configured", lambda: True)
    monkeypatch.setattr(objectstore, "_client", lambda: _FakeS3())
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", secret)
    get_settings.cache_clear()
    try:
        restored = backup.restore(tmp_path)
        assert restored == 1
        assert (tmp_path / "users" / "u1.json").read_text(encoding="utf-8") == '{"id": "u1"}'
    finally:
        get_settings.cache_clear()
