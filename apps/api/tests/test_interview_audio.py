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
