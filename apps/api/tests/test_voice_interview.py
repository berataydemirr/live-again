"""Sesli röportaj: onay, yerel döküm yokluğu ve kişisel verinin dışarı sızmaması."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.core.config import get_settings
from app.main import app
from app.pipeline import local_whisper
from app.schemas.models import Consent, InterviewAttempt, Memory, MemoryInput, Person, Relative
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


def test_start_session_greets_on_empty_entry(setup, monkeypatch):
    patch_fal(monkeypatch, lambda endpoint, args: _async_empty())
    client = TestClient(app)

    r1 = client.post("/api/memories/m/interview/start")
    assert r1.status_code == 200
    body1 = r1.json()
    assert body1["job_started"] is False
    assert body1["reply_turn"]["role"] == "ai"
    assert body1["reply_turn"]["verdict"] == "start"
    assert "Selam, anıyı anlatın dinleyelim" in body1["reply_turn"]["text"]

    r2 = client.post("/api/memories/m/interview/start")
    assert r2.status_code == 200
    body2 = r2.json()
    assert len(body2["memory"]["interview"]["turns"]) == 1


def test_start_session_greets_even_when_inputs_exist(setup, monkeypatch):
    patch_fal(monkeypatch, lambda endpoint, args: _async_empty())

    async def _seed():
        async with store.mutate("m") as mm:
            mm.inputs.append(
                MemoryInput(
                    id="inp1",
                    kind="text",
                    local_text="1978 yazında Kordon",
                    redacted_text="1978 yazında Kordon",
                )
            )

    import asyncio

    asyncio.run(_seed())

    r = TestClient(app).post("/api/memories/m/interview/start")
    assert r.status_code == 200
    body = r.json()
    assert body["job_started"] is False
    assert body["reply_turn"]["verdict"] == "start"
    assert "Selam, anıyı anlatın dinleyelim" in body["reply_turn"]["text"]


def test_handle_reply_persists_spoken_turn_to_inputs_and_redacts(setup, monkeypatch):
    sent: list[str] = []

    async def fake(endpoint: str, args: dict[str, Any]) -> dict[str, Any]:
        sent.append(json.dumps(args, ensure_ascii=False))
        if "openrouter" in endpoint:
            return {
                "output": json.dumps(
                    {
                        "verdict": "clarify",
                        "reason_tr": "Ek detay istendi",
                        "spoken_tr": "Biraz daha açar mısınız?",
                        "proposals": ["Gün batımıydı"],
                    }
                )
            }
        return {}

    patch_fal(monkeypatch, fake)

    async def _seed():
        async with store.mutate("m") as mm:
            att = InterviewAttempt(id="att1", index=1, strategy="draft", prompt="seaside")
            mm.interview.attempts.append(att)
            mm.interview.current_attempt_id = "att1"

    import asyncio

    asyncio.run(_seed())

    r = TestClient(app).post(
        "/api/memories/m/interview/reply",
        data={"text": "Babam Hüseyin ile oradaydık"},
    )
    assert r.status_code == 200
    m = store.get_memory("m")
    assert m is not None
    assert any(t.role == "user" and "Hüseyin" in t.text for t in m.interview.turns)
    assert any("Hüseyin" in i.local_text and "Hüseyin" not in i.redacted_text for i in m.inputs)
    outbound = " ".join(sent) + " ".join(e.preview for e in m.egress)
    assert "Hüseyin" not in outbound


async def _async_empty() -> dict[str, Any]:
    return {}
