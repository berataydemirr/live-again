import wave
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.core import store
from app.core.config import get_settings
from app.pipeline import ingest, local_whisper, memory
from app.schemas.models import Consent, Memory, Person


@pytest.fixture
def interview(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    p = store.save_person(Person(id="p", display_name="Deniz", consent=Consent(audio=False)))
    store.save_memory(Memory(id="m", person_id=p.id, created_at=store.now()))
    audio = tmp_path / "test.wav"
    with wave.open(str(audio), "wb") as f:
        f.setparams((2, 2, 44100, 0, "NONE", ""))
        f.writeframes(bytes(44100 * 4))
    return p, audio.read_bytes()


async def test_local_question_survives_cleanup_and_stays_out_of_card(interview, monkeypatch):
    p, data = interview
    upload = AsyncMock(side_effect=AssertionError("unexpected audio egress"))
    monkeypatch.setattr(ingest.client, "upload", upload)

    def offline(clean: Path) -> str:
        with wave.open(str(clean)) as f:
            assert (f.getnchannels(), f.getframerate(), f.getsampwidth()) == (1, 16000, 2)
        return "Deniz, okul nasıldı?"

    monkeypatch.setattr(local_whisper, "transcribe", offline)
    item = await ingest.add_file("m", "audio", "input.wav", data, p, "local", "facilitator")
    assert item.speaker == "facilitator"
    assert "Deniz" in item.local_text and "Deniz" not in item.redacted_text
    saved = store.get_memory("m")
    assert saved and not saved.egress
    upload.assert_not_awaited()
    with pytest.raises(ValueError, match="en az bir girdi"):
        await memory.build_card("m", p)


async def test_cloud_requires_current_consent(interview, monkeypatch):
    p, data = interview
    upload = AsyncMock(return_value="https://example.invalid/safe.wav")
    monkeypatch.setattr(ingest.client, "upload", upload)
    with pytest.raises(ingest.ConsentError):
        await ingest.add_file("m", "audio", "input.wav", data, p)
    p.consent.audio = True  # Eski istek izinli olsa da depodaki son onay kapalı.
    with pytest.raises(ingest.ConsentError):
        await ingest.add_file("m", "audio", "input.wav", data, p)
    upload.assert_not_awaited()
    store.save_person(p)
    call = AsyncMock(return_value={"text": "Çarşıya giderdik."})
    monkeypatch.setattr(ingest.client, "call", call)
    item = await ingest.add_file("m", "audio", "input.wav", data, p)
    assert item.speaker == "narrator" and item.local_text == "Çarşıya giderdik."
    assert upload.await_args and upload.await_args.args[0].suffix == ".wav"
    assert call.await_args and call.await_args.args[2]["language"] == "tr"


async def test_local_failure_never_falls_back(interview, monkeypatch):
    p, data = interview
    p.consent.audio = True
    store.save_person(p)
    monkeypatch.setattr(get_settings(), "whisper_model", "")
    upload = AsyncMock()
    monkeypatch.setattr(ingest.client, "upload", upload)
    with pytest.raises(ValueError, match="WHISPER_MODEL"):
        await ingest.add_file("m", "audio", "input.wav", data, p, "local")
    upload.assert_not_awaited()
    assert not list(store.media_dir("m").iterdir())


async def test_twenty_minute_interview_creates_separate_cards(interview, tmp_path, monkeypatch):
    import json

    from app.pipeline import interview as segmentation

    person, _ = interview
    source = tmp_path / "uzun.wav"
    stories = ["Vapur iskelesinde bekledik.", "Düğünde dans ettik.", "Askerde nöbet tuttuk."]
    with wave.open(str(source), "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", ""))
        for _ in range(1200):
            audio.writeframes(bytes(32000))

    def transcribe(part):
        start = int(part.stem.split("_")[1]) / 16000
        return stories[int(start // 100) % 3]

    async def model(mid, prompt, system, purpose, person):
        if purpose == "Görüşme bölümü özeti":
            return prompt
        cards = []
        for story in stories:
            ids = [int(line.split(":")[0]) for line in prompt.splitlines() if story in line]
            assert len(ids) > 1
            cards.append(dict(title=story, summary=story, segments=ids, contradictions=[]))
        return json.dumps({"cards": cards})

    monkeypatch.setattr(local_whisper, "transcribe", transcribe)
    monkeypatch.setattr(segmentation, "ask", model)
    item = await ingest.add_file("m", "audio", "uzun.wav", source.read_bytes(), person, "local")
    assert item.segments[0].start == 0 and item.segments[-1].end == 1200
    assert all(a.end == b.start for a, b in zip(item.segments, item.segments[1:], strict=False))
    assert {c.title for c in item.candidates} == set(stories)
    for candidate in item.candidates:
        child = store.get_memory(candidate.memory_id)
        assert child and child.card and child.card.scene == candidate.summary


def test_upload_resumes_without_appending_duplicate_bytes(interview):
    from uuid import uuid4

    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        path = f"/api/memories/m/uploads/{uuid4()}"
        assert client.get(path).json() == 0
        part = {"file": ("part", b"abc")}
        assert client.post(path + "?offset=0", files=part).json() == 3
        assert client.post(path + "?offset=0", files=part).status_code == 409
        assert client.get(path).json() == 3
        assert client.post(path + "?offset=3", files=part).json() == 6
        params = {"digest": "wrong", "speaker": "narrator", "audio_mode": "auto"}
        assert client.post(path + "/finish", params=params).status_code == 403
        params["audio_mode"] = "local"
        assert client.post(path + "/finish", params=params).status_code == 409


async def test_invented_segment_numbers_do_not_break_upload(interview, tmp_path, monkeypatch):
    import json

    from app.pipeline import interview as segmentation

    person, _ = interview
    source = tmp_path / "orta.wav"
    with wave.open(str(source), "wb") as audio:
        audio.setparams((1, 2, 16000, 0, "NONE", ""))
        for _ in range(90):
            audio.writeframes(bytes(32000))

    async def model(mid, prompt, system, purpose, person):
        if purpose == "Görüşme bölümü özeti":
            return prompt
        cards = [
            dict(title="Gerçek", summary="Vapur", segments=[0, 99]),
            dict(title="Uydurma", summary="Yok", segments=[42]),
        ]
        return json.dumps({"cards": cards})

    monkeypatch.setattr(local_whisper, "transcribe", lambda part: "Vapur iskelesinde bekledik.")
    monkeypatch.setattr(segmentation, "ask", model)
    item = await ingest.add_file("m", "audio", "orta.wav", source.read_bytes(), person, "local")
    assert [(c.title, c.segments) for c in item.candidates] == [("Gerçek", [0])]

    async def broken(*args):
        raise RuntimeError("model düştü")

    monkeypatch.setattr(segmentation, "ask", broken)
    item = await ingest.add_file("m", "audio", "orta.wav", source.read_bytes(), person, "local")
    assert item.candidates == [] and "çıkarılamadı" in item.note
