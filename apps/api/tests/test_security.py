"""Erişim denetimi, hız sınırı, harcama tavanı, kayıt kimliği ve yedek anahtarı."""

import pytest
from cryptography.exceptions import InvalidTag
from fastapi.testclient import TestClient

from app.core import backup, security, store
from app.core.config import get_settings
from app.main import app
from app.schemas.models import Memory


@pytest.fixture
def secured(tmp_path, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "data_dir", tmp_path)
    monkeypatch.setattr(s, "auth_disabled", False)
    monkeypatch.setattr(s, "access_key", "dogru-anahtar")
    return TestClient(app)


def test_no_key_configured_closes_api(secured, monkeypatch):
    monkeypatch.setattr(get_settings(), "access_key", "")
    assert secured.get("/api/persons").status_code == 503
    assert secured.get("/health").json()["status"] == "ok"


def test_key_required_and_checked(secured):
    assert secured.get("/api/persons").status_code == 401
    assert secured.get("/api/persons", headers={"x-access-key": "yanlis"}).status_code == 401
    r = secured.get("/api/persons", headers={"x-access-key": "dogru-anahtar"})
    assert r.status_code == 200 and r.headers["x-request-id"]
    assert r.headers["x-content-type-options"] == "nosniff"


def test_media_token_only_opens_media(secured):
    token = secured.get("/api/session", headers={"x-access-key": "dogru-anahtar"}).json()
    k = token["media_token"]
    assert k and k != "dogru-anahtar"
    assert secured.get(f"/api/r2/media/x/y.png?k={k}").status_code == 404  # izinli, dosya yok
    assert secured.get(f"/media/x/y.png?k={k}").status_code == 404
    assert secured.get("/api/r2/media/x/y.png?k=yanlis").status_code == 401
    assert secured.get(f"/api/persons?k={k}").status_code == 401  # jeton API'yi açmaz


def test_brute_force_and_rate_limits(secured, monkeypatch):
    codes = [
        secured.get("/api/persons", headers={"x-access-key": "x"}).status_code for _ in range(12)
    ]
    assert codes[:10] == [401] * 10 and codes[-1] == 429
    security.reset_limits()
    monkeypatch.setattr(get_settings(), "rate_limit_per_min", 3)
    h = {"x-access-key": "dogru-anahtar"}
    assert [secured.get("/api/persons", headers=h).status_code for _ in range(4)][-1] == 429


async def test_daily_budget_stops_fal_calls(tmp_path, monkeypatch):
    from app.integrations.fal import client
    from app.integrations.fal.registry import LLM

    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    monkeypatch.setattr(get_settings(), "daily_budget_usd", 1.0)
    store.save_memory(Memory(id="m", person_id="p", created_at=store.now()))
    monkeypatch.setattr(client, "spent_today", lambda: 0.99)
    with pytest.raises(ValueError, match="Günlük harcama"):
        await client.call("m", LLM, {"prompt": "merhaba"}, "deneme", 0.05)


def test_record_ids_cannot_escape_data_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    assert store.get_memory("../persons/x") is None
    assert store.get_person(r"..\x") is None
    with pytest.raises(ValueError):
        store.save_memory(Memory(id="../kacis", person_id="p", created_at=store.now()))


def test_backup_key_separate_and_old_backups_still_open(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "r2_secret_access_key", "r2-gizli")
    monkeypatch.setattr(s, "backup_key", "")
    old = backup.encrypt(b"eski", "r2-gizli")
    monkeypatch.setattr(s, "backup_key", "ayri-anahtar")
    assert backup.decrypt_any(old) == b"eski"
    new = backup.encrypt(b"yeni", backup._secrets()[0])
    with pytest.raises(InvalidTag):
        backup.decrypt(new, "r2-gizli")  # R2 anahtarını bilen yeni yedeği çözemez
