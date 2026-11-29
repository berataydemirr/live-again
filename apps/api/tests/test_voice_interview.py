"""Sesli röportaj: onay, yerel döküm yokluğu ve kişisel verinin dışarı sızmaması."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.core.config import get_settings
from app.main import app
from app.pipeline import local_whisper
from app.schemas.models import Consent, Memory, Person, Relative
from tests.conftest import patch_fal


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    person = store.save_person(
        Person(
            id="p",
            display_name="Ayşe Kaya",
            relatives=[Relative(name="Hüseyin", role="babası")],
            consent=Consent(audio=False),
        )
    )
    store.save_memory(Memory(id="m", person_id=person.id, created_at=store.now()))
    return person


def test_audio_without_consent_is_rejected(setup):
    r = TestClient(app).post(
        "/api/memories/m/interview/start",
        data={"audio_mode": "auto"},
        files={"audio": ("a.webm", b"x" * 100, "audio/webm")},
    )
    assert r.status_code == 403


def test_local_transcription_unavailable_is_clear(setup, monkeypatch):
    monkeypatch.setattr(local_whisper, "available", lambda: False)
    r = TestClient(app).post(
        "/api/memories/m/interview/start",
        data={"audio_mode": "local"},
        files={"audio": ("a.webm", b"x" * 100, "audio/webm")},
    )
    assert r.status_code == 400 and "yerel döküm" in r.json()["detail"]


def test_vault_names_never_reach_fal(setup, monkeypatch):
    sent: list[str] = []

    async def fake(endpoint: str, args: dict[str, Any]) -> dict[str, Any]:
        sent.append(json.dumps(args, ensure_ascii=False))
        if "openrouter" in endpoint:
            return {
                "output": json.dumps(
                    {
                        "title": "Kordon",
                        "scene": "deniz kenarı",
                        "moments": [{"caption": "Akşam", "visual_en": "seaside promenade"}],
                    }
                )
            }
        return {}

    patch_fal(monkeypatch, fake)
    r = TestClient(app).post(
        "/api/memories/m/interview/start",
        data={"text": "Babam Hüseyin ile 1978'de Kordon'da yürürdük, TC'si 12345678950."},
    )
    assert r.status_code < 500
    m = store.get_memory("m")
    assert m and m.inputs and "Hüseyin" in m.inputs[0].local_text
    assert "Hüseyin" not in m.inputs[0].redacted_text
    assert sent, "röportaj modele hiç istek atmadı; test boşa geçerdi"
    outbound = " ".join(sent) + " ".join(e.preview for e in m.egress)
    assert "Hüseyin" not in outbound and "12345678950" not in outbound
