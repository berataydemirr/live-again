"""Sesli röportaj: onay, yerel döküm yokluğu ve kişisel verinin dışarı sızmaması."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core import store
from app.core.config import get_settings
from app.main import app
from app.pipeline import ingest, local_whisper, speech, tree, visuals
from app.privacy import media
from app.schemas.models import (
    Consent,
    InterviewAttempt,
    Memory,
    MemoryInput,
    Person,
    Relative,
    VoiceClip,
)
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


def test_pre_image_short_greeting_asks_before_building_card(setup, monkeypatch):
    async def fake_tts(memory_id: str, text: str, person: Person, purpose: str) -> VoiceClip:
        return VoiceClip(url="/media/m/tts_greeting.mp3", duration_ms=1200)

    monkeypatch.setattr(speech, "synthesize", fake_tts)

    r = TestClient(app).post(
        "/api/memories/m/interview/start",
        data={"text": "Merhaba"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["job_started"] is False
    assert body["reply_turn"]["role"] == "ai"
    assert body["reply_turn"]["verdict"] == "ask"
    assert body["reply_turn"]["audio_url"] == "/media/m/tts_greeting.mp3"

    m = store.get_memory("m")
    assert m is not None
    assert m.card is None
    assert len(m.interview.attempts) == 0
    assert [t.role for t in m.interview.turns] == ["user", "ai"]


def test_silent_short_audio_returns_polite_clarify(setup, monkeypatch):
    p = store.get_person("p")
    assert p is not None
    p.consent.audio = True
    store.save_person(p)

    monkeypatch.setattr(media, "clean_audio", lambda src, dst: True)

    async def empty_transcribe(*args: Any, **kwargs: Any) -> str:
        raise ValueError("Kayıtta konuşma algılanmadı.")

    async def fake_tts(memory_id: str, text: str, person: Person, purpose: str) -> VoiceClip:
        return VoiceClip(url="/media/m/tts_retry.mp3", duration_ms=900)

    monkeypatch.setattr(ingest, "_transcribe", empty_transcribe)
    monkeypatch.setattr(speech, "synthesize", fake_tts)

    r = TestClient(app).post(
        "/api/memories/m/interview/start",
        data={"audio_mode": "auto"},
        files={"audio": ("a.webm", b"x" * 100, "audio/webm")},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["job_started"] is False
    assert body["reply_turn"]["verdict"] == "clarify"
    assert body["reply_turn"]["audio_url"] == "/media/m/tts_retry.mp3"


def test_full_voice_convo_retry_accept_and_promote(setup, monkeypatch):
    async def fake_tts(memory_id: str, text: str, person: Person, purpose: str) -> VoiceClip:
        return VoiceClip(url=f"/media/m/tts_{abs(hash(text)) % 10000}.mp3", duration_ms=1000)

    frame_calls: list[dict[str, Any]] = []

    async def fake_frame(
        memory_id: str,
        m: Memory,
        person: Person | None,
        *,
        strategy: str,
        prompt_text: str,
        anchor_remote_url: str = "",
        **kwargs: Any,
    ) -> dict[str, str]:
        idx = len(frame_calls) + 1
        frame_calls.append(
            {
                "strategy": strategy,
                "prompt_text": prompt_text,
                "anchor_remote_url": anchor_remote_url,
            }
        )
        return {
            "url": f"/media/m/frame_{idx}.jpg",
            "raw_url": f"/media/m/frame_{idx}_raw.jpg",
            "remote_url": f"https://cdn.example.com/frame_{idx}.jpg",
            "prompt": prompt_text or "initial",
            "model": "google/nano-banana-2.1",
            "ambient_id": "",
        }

    async def fake_fal(endpoint: str, args: dict[str, Any]) -> dict[str, Any]:
        sys_prompt = args.get("system_prompt", "")
        if "yardımcı yönetmensin" in sys_prompt:
            return {
                "output": json.dumps(
                    {
                        "summary_tr": "Taş evin önünde sabah sahnesi.",
                        "spoken_tr": "İlk sahneyi hazırladım, sence benzedi mi?",
                        "proposals": ["Ahşap veranda", "Akşamüstü ışığı"],
                    }
                )
            }
        if "röportajı yöneticisisin" in sys_prompt:
            prompt = args.get("prompt", "")
            if "bakır demlik" in prompt:
                return {
                    "output": json.dumps(
                        {
                            "verdict": "yes_refine",
                            "reason_tr": "Masada bakır demlik eklendi.",
                            "card_updates": {"objects_add": "bakır demlik"},
                            "visual_instruction_tr": "Verandadaki masaya bakır çay demliği ekle.",
                            "avoid_tr": "",
                            "spoken_tr": "Harika, masaya bakır demliği de ekliyorum.",
                            "proposals": [],
                        }
                    )
                }
            if "taş değildi ahşap" in prompt:
                return {
                    "output": json.dumps(
                        {
                            "verdict": "no_retry",
                            "reason_tr": "Ev taş değil ahşap olmalıydı.",
                            "card_updates": {"scene_add": "Ahşap ev."},
                            "visual_instruction_tr": "Taş ev yerine iki katlı ahşap ev yap.",
                            "avoid_tr": "Taş duvarlı ev",
                            "spoken_tr": "Anladım, evi ahşap yapıp yeniden çiziyorum.",
                            "proposals": [],
                        }
                    )
                }
        return {
            "output": json.dumps(
                {
                    "title": "Köy Evi",
                    "era_year": 1982,
                    "place": "Bolu",
                    "scene": "Bahçede çay keyfi.",
                    "moments": [{"caption": "Sabah", "visual_en": "garden tea"}],
                }
            )
        }

    monkeypatch.setattr(speech, "synthesize", fake_tts)
    monkeypatch.setattr(visuals, "generate_interview_frame", fake_frame)
    patch_fal(monkeypatch, fake_fal)

    client = TestClient(app)

    # 1. Substantive start builds card and generates Attempt #1 (draft)
    r1 = client.post(
        "/api/memories/m/interview/start",
        data={"text": "1982 yılında Bolu'daki köy evinin bahçesinde sabah çayı içerdik."},
    )
    assert r1.status_code == 200
    assert r1.json()["job_started"] is True
    m1 = store.get_memory("m")
    assert m1 is not None and len(m1.interview.attempts) == 1
    assert frame_calls[0]["strategy"] == "draft"

    # 2. NO + reason on Attempt #1 -> marks #1 rejected, retries with fresh draft
    r2 = client.post(
        "/api/memories/m/interview/reply",
        data={"text": "Hayır, ev taş değildi ahşap bir evdi.", "verdict_hint": "no"},
    )
    assert r2.status_code == 200
    assert r2.json()["job_started"] is True
    m2 = store.get_memory("m")
    assert m2 is not None and len(m2.interview.attempts) == 2
    assert m2.interview.attempts[0].status == "rejected"
    assert frame_calls[1]["strategy"] == "draft"
    assert "Taş duvarlı ev" in frame_calls[1]["prompt_text"]

    # 3. YES + detail -> accepts Attempt #2 as anchor, edits into Attempt #3
    r3 = client.post(
        "/api/memories/m/interview/reply",
        data={"text": "Evet benzedi, masada bakır demlik de vardı.", "verdict_hint": "yes"},
    )
    assert r3.status_code == 200
    assert r3.json()["job_started"] is True
    m3 = store.get_memory("m")
    assert m3 is not None and len(m3.interview.attempts) == 3
    assert m3.interview.attempts[1].status == "accepted"
    assert m3.interview.last_accepted_attempt_id == m3.interview.attempts[1].id
    assert frame_calls[2]["strategy"] == "edit"
    assert frame_calls[2]["anchor_remote_url"] == "https://cdn.example.com/frame_2.jpg"

    # 4. Done -> promotes Attempt #3 into m.images + m.selected[0]; rejected #1 never enters tree
    r4 = client.post(
        "/api/memories/m/interview/reply",
        data={"verdict_hint": "done"},
    )
    assert r4.status_code == 200
    assert r4.json()["job_started"] is False
    m4 = store.get_memory("m")
    assert m4 is not None and m4.interview.completed is True
    assert len(m4.images) == 1
    assert m4.images[0].url == "/media/m/frame_3.jpg"
    assert m4.selected.get(0) == m4.images[0].id
    mtree = tree.build_memory_tree(m4)
    assert len(mtree.moments) == 1
    assert mtree.moments[0].node_count == 1
