import asyncio
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI

from app.api.routes import router
from app.core import store
from app.core.auth import current_active_user
from app.core.config import get_settings
from app.integrations.fal import client
from app.integrations.fal.registry import TTS
from app.pipeline import film
from app.schemas.models import GenVideo, Memory, MemoryCard, Person, VoiceClip
from tests.conftest import TEST_USER, TEST_USER_ID, patch_fal


@pytest.fixture
def memory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Memory:
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    person = store.save_person(
        Person(id=store.new_id(), owner_id=str(TEST_USER_ID), display_name="Ece")
    )
    card = MemoryCard(
        title="Vapur",
        narration="Ece martıları izledi.",
        follow_up_questions=["Ece kimi gördü?", "Ortam nasıldı?"],
    )
    return store.save_memory(
        Memory(
            id=store.new_id(),
            person_id=person.id,
            owner_id=str(TEST_USER_ID),
            created_at=store.now(),
            card=card,
        )
    )


@pytest.fixture
async def api():
    app = FastAPI()
    app.dependency_overrides[current_active_user] = lambda: TEST_USER
    app.include_router(router)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as session:
        yield session


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    prompts: list[str] = []

    async def subscribe(endpoint, arguments):
        assert endpoint == TTS.endpoint
        assert arguments["language_boost"] == "Turkish"
        prompts.append(arguments["prompt"])
        await asyncio.sleep(0)
        return {"audio": {"url": "https://example.test/clip.mp3"}, "duration_ms": 1600}

    async def persist(url: str, mid: str, name: str) -> str:
        path = store.media_dir(mid) / f"{name}.mp3"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"test audio")
        return store.media_url(path)

    patch_fal(monkeypatch, subscribe)
    monkeypatch.setattr(client, "persist", persist)
    return prompts


async def test_playback_masks_logs_and_reuses_audio(
    memory: Memory, api: httpx.AsyncClient, sent: list[str]
) -> None:
    path = f"/api/memories/{memory.id}/speech"
    first, repeat, question = await asyncio.gather(
        api.post(path), api.post(path), api.post(path, params={"question_index": 0})
    )
    assert first.status_code == repeat.status_code == question.status_code == 200
    clip = VoiceClip(**first.json())
    assert clip.url.startswith(f"/media/{memory.id}/")
    assert store.media_path(clip.url).is_file()
    assert repeat.json() == first.json() and question.json()["url"] != clip.url
    assert set(sent) == {"[KİŞİ] martıları izledi.", "[KİŞİ] kimi gördü?"}
    current = store.get_memory(memory.id)
    assert current and len(current.egress) == len(sent) == 2
    assert {entry.purpose for entry in current.egress} == {"Anlatıcı sesi", "Takip sorusu"}
    assert all("Ece" not in e.preview and "[KİŞİ]" in e.preview for e in current.egress)


async def test_question_edits_and_missing_local_files(
    memory: Memory, api: httpx.AsyncClient, sent: list[str]
) -> None:
    path = f"/api/memories/{memory.id}/speech?question_index=1"
    original = (await api.post(path)).json()["url"]
    async with store.mutate(memory.id) as current:
        assert current.card
        current.card.follow_up_questions[1] = "Hava nasıldı?"
    edited = (await api.post(path)).json()["url"]
    assert edited != original
    assert (await api.post(path)).json()["url"] == edited
    store.media_path(edited).unlink()
    recovered = (await api.post(path)).json()["url"]
    assert store.media_path(recovered).is_file()
    # "Deniz" gibi aynı zamanda isim olan kelimeler yerel NER kuruluyken maskelenebilir
    assert sent == ["Ortam nasıldı?", "Hava nasıldı?", "Hava nasıldı?"]


async def test_invalid_selection_sends_nothing(
    memory: Memory, api: httpx.AsyncClient, sent: list[str]
) -> None:
    path = f"/api/memories/{memory.id}/speech"
    assert (await api.post(path, params={"question_index": 2})).status_code == 404
    assert (await api.post(path, params={"question_index": -1})).status_code == 422
    assert (await api.post("/api/memories/missing/speech")).status_code == 404
    async with store.mutate(memory.id) as current:
        assert current.card
        current.card.narration = " "
    assert (await api.post(path)).status_code == 422
    async with store.mutate(memory.id) as current:
        current.card = None
    assert (await api.post(path)).status_code == 409
    assert not sent


async def test_provider_failure_can_be_retried(
    memory: Memory, api: httpx.AsyncClient, sent: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    async def unavailable(*args, **kwargs):
        raise RuntimeError("upstream unavailable")

    path = f"/api/memories/{memory.id}/speech"
    with monkeypatch.context() as patch:
        patch_fal(patch, unavailable)
        response = await api.post(path)
    assert response.status_code == 502
    assert response.json()["detail"] == "Ses hazırlanamadı. Yeniden deneyin."
    current = store.get_memory(memory.id)
    assert current and not current.speech_clips and current.card == memory.card
    assert (await api.post(path)).status_code == 200
    assert len(sent) == 1


async def test_film_reuses_card_narration(
    memory: Memory, api: httpx.AsyncClient, sent: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    clip = VoiceClip(**(await api.post(f"/api/memories/{memory.id}/speech")).json())
    async with store.mutate(memory.id) as current:
        current.videos = [GenVideo(id="v", image_id="i", url=f"/media/{memory.id}/scene.mp4")]

    def mix(videos, narration, music, out, nar_sec):
        assert narration == str(store.media_path(clip.url))
        assert nar_sec == 1.6

    async def local(url: str):  # R2 kapalı: medya yerel yolundan okunur, dosya varlığı aranmaz
        return store.media_path(url)

    monkeypatch.setattr(film, "_mix", mix)
    monkeypatch.setattr(film.objectstore, "ensure_local", local)
    await film.make_film(memory.id, store.get_person(memory.person_id), with_music=False)
    current = store.get_memory(memory.id)
    assert current and current.film.narration_url == clip.url
    assert len(sent) == 1
