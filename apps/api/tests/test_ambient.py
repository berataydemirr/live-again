"""Unit tests for standalone and tree-inherited ambient soundscapes (Issue #21)."""

from __future__ import annotations

import json
import wave
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from app.integrations.fal.registry import AMBIENT_AUDIO, DRAFT, REFINE, estimate
from app.pipeline import ambient, visuals
from app.schemas.models import Memory, MemoryCard, MemoryInput, Moment, Person, Sensory


def test_ambient_registry_and_estimate() -> None:
    assert AMBIENT_AUDIO.endpoint == "elevenlabs/sound-effects/v3"
    assert estimate("ambient_audio", seconds=15) == pytest.approx(0.03)


def test_fallback_ambient_plan_covers_waves_traffic_and_muffled_crowd() -> None:
    waves = ambient._fallback_ambient_plan("Kordon'da dalga sesleri ve hafif esinti vardı.")
    assert "waves" in waves.ambient_en.lower()
    assert waves.muffled_crowd is False

    kizilay = ambient._fallback_ambient_plan(
        "Kızılay'da kırmızı otobüsler, sarı taksi kornaları ve suyun altından gelen kalabalık sesleri."
    )
    assert "buses" in kizilay.ambient_en.lower()
    assert "unintelligible" in kizilay.ambient_en.lower()
    assert "no clear speech" in kizilay.ambient_en.lower()
    assert kizilay.muffled_crowd is True


def test_infer_ambient_without_explicit_sound_cues() -> None:
    coastal_card = MemoryCard(
        title="Kadıköy Sahili",
        era_year=1975,
        place="Kadıköy, İstanbul",
        season="Yaz",
        time_of_day="Öğleden sonra",
        scene="Kadıköy iskelesi kenarında yürüyorduk.",
        sensory=Sensory(
            light="sunny", weather="warm breeze", sounds="", smells="sea", colors="blue"
        ),
    )
    coastal = ambient._fallback_ambient_plan("", coastal_card)
    assert "waves" in coastal.ambient_en.lower()
    assert "seagulls" in coastal.ambient_en.lower()

    winter_home_card = MemoryCard(
        title="Evde Kış",
        era_year=1982,
        place="Çankaya, Ankara",
        season="Kış",
        time_of_day="Akşam",
        scene="Evde sobanın yanında oturuyorduk.",
        sensory=Sensory(
            light="warm lamp", weather="cold winter", sounds="", smells="wood", colors="amber"
        ),
    )
    home = ambient._fallback_ambient_plan("", winter_home_card)
    assert "indoor" in home.ambient_en.lower()
    assert "stove" in home.ambient_en.lower()

    balcony_card = MemoryCard(
        title="Balkon Akşamı",
        era_year=1988,
        place="Alsancak, İzmir",
        season="Yaz",
        time_of_day="Akşam",
        scene="Yaz akşamı balkonda çay içiyorduk.",
        sensory=Sensory(light="dusk", weather="warm", sounds="", smells="tea", colors="amber"),
    )
    balcony = ambient._fallback_ambient_plan("", balcony_card)
    assert "crickets" in balcony.ambient_en.lower()


def test_audio_changed_gate() -> None:
    assert ambient.audio_changed("kapı yeşildi") is False
    assert ambient.audio_changed("kabanı kahverengiydi") is False
    assert ambient.audio_changed("daha bulanık olsun") is False
    assert ambient.audio_changed("sarı taksi solda dursun") is False

    assert ambient.audio_changed("hafif yağmur çiseliyordu") is True
    assert ambient.audio_changed("akşam karanlığı çökmüştü") is True
    assert ambient.audio_changed("içeri mutfağa geçtik") is True
    assert ambient.audio_changed("uzaktan martı sesleri geliyordu") is True


def test_ambient_system_prompt_is_kvkk_clean() -> None:
    from app.privacy.text import assert_clean

    assert_clean(ambient.AMBIENT_SYSTEM, None)


def test_infer_setting_ignores_kar_substring_in_karsidan() -> None:
    card = MemoryCard(
        title="Kordon",
        era_year=1990,
        place="İzmir, Kordon",
        season="Yaz",
        time_of_day="Öğleden sonra",
        moments=[Moment(caption="Kordon", visual_en="izmir waterfront")],
    )
    archetype, layers_en, _, _ = ambient.infer_setting_archetype(
        "Karşıdan vapur geliyordu, karıştırıyorum, yaz günü İzmir Kordon", card
    )
    assert archetype == "coastal"
    assert "light winter breeze" not in layers_en


async def test_generate_ambient_image_free_and_kvkk_clean(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    person = Person(id="p1", display_name="Ahmet Demir", birth_year=1950, hometown="Ankara")
    mem = Memory(
        id="m-amb-1",
        person_id="p1",
        created_at="2026-11-28T00:00:00Z",
        inputs=[
            MemoryInput(
                id="i1",
                kind="text",
                redacted_text="[KİŞİ] Kızılay'da duruyordu, korna ve kalabalık sesleri suyun altından geliyordu.",
                local_text="Ahmet Demir Kızılay'da duruyordu.",
            )
        ],
    )
    calls: list[tuple[str, dict[str, Any]]] = []

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    async def fake_ask(*_args, **_kwargs) -> str:
        return json.dumps(
            {
                "ambient_en": "Realistic outdoor field recording of 1990s city buses passing, distant taxi horns",
                "ambient_tr": "Geçen şehir otobüsleri, uzak taksi kornaları ve anlaşılmaz kalabalık.",
                "layers": ["otobüsler", "uzak kornalar", "anlaşılmaz kalabalık"],
                "muffled_crowd": True,
            }
        )

    async def fake_call(_mid, model, args, _purpose, _cost, _person=None, _files=None):
        calls.append((model.endpoint, args))
        return {"audio": {"url": "https://fal.media/ambient_raw.mp3"}}

    async def fake_persist(_url: str, _mid: str, name: str, _purpose: str = "") -> str:
        p = tmp_path / f"{name}.mp3"
        p.write_bytes(b"ID3")
        return f"/media/m-amb-1/{p.name}"

    monkeypatch.setattr(ambient.store, "get_memory", lambda _mid: mem)
    monkeypatch.setattr(ambient.store, "mutate", fake_mutate)
    monkeypatch.setattr(ambient.store, "media_path", lambda url: tmp_path / Path(url).name)
    monkeypatch.setattr(ambient.store, "media_url", lambda p: f"/media/m-amb-1/{p.name}")
    monkeypatch.setattr(ambient, "ask", fake_ask)
    monkeypatch.setattr(ambient.client, "call", fake_call)
    monkeypatch.setattr(ambient.client, "persist", fake_persist)
    monkeypatch.setattr(
        ambient, "apply_dream_eq", lambda _src, dst, _muffled, _dur: dst.write_bytes(b"ID3")
    )

    sound = await ambient.generate_ambient("m-amb-1", person, duration=15, muffled=True)
    assert len(calls) == 1
    ep, args = calls[0]
    assert ep == "elevenlabs/sound-effects/v3"
    assert args["loop"] is True
    assert args["duration_seconds"] == pytest.approx(15.0)
    assert "unintelligible" in args["text"].lower()
    assert "no clear speech" in args["text"].lower()
    assert "Ahmet" not in args["text"]
    assert sound.url.endswith(".mp3")
    assert len(mem.ambient_sounds) == 1
    assert len(mem.images) == 0


async def test_drafts_share_ambient_and_visual_refine_inherits_zero_cost(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mem = Memory(
        id="m-inh-1",
        person_id="p1",
        created_at="2026-11-28T00:00:00Z",
        card=MemoryCard(
            title="1990s Kızılay",
            era_year=1995,
            place="Kızılay, Ankara",
            season="Kış",
            time_of_day="Gündüz",
            scene="Kızılay meydanında duruyorduk.",
            moments=[Moment(caption="Meydan", visual_en="1990s city square")],
        ),
    )
    audio_calls = 0

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    async def fake_call(_mid, model, args, _purpose, _cost, _person=None, _files=None):
        nonlocal audio_calls
        if model.endpoint == AMBIENT_AUDIO.endpoint:
            audio_calls += 1
            return {"audio": {"url": f"https://fal.media/amb_{audio_calls}.mp3"}}
        n = int(args.get("num_images", 1))
        return {"images": [{"url": f"https://fal.media/img_{i}.jpg"} for i in range(n)]}

    async def fake_persist(_url: str, _mid: str, name: str, _purpose: str = "") -> str:
        ext = ".mp3" if "ortam" in name else ".jpg"
        p = tmp_path / f"{name}{ext}"
        p.write_bytes(b"data")
        return f"/media/m-inh-1/{p.name}"

    async def fake_upload(_path: Path) -> str:
        return "https://fal.media/up.jpg"

    async def fake_ask(*_args, **_kwargs) -> str:
        return json.dumps(
            {
                "ambient_en": "Realistic outdoor field recording of city buses and distant chatter",
                "ambient_tr": "Otobüsler ve uzak kalabalık.",
                "layers": ["otobüsler"],
                "muffled_crowd": True,
            }
        )

    monkeypatch.setattr(visuals.store, "get_memory", lambda _mid: mem)
    monkeypatch.setattr(visuals.store, "mutate", fake_mutate)
    monkeypatch.setattr(visuals.store, "media_path", lambda url: tmp_path / Path(url).name)
    monkeypatch.setattr(visuals.store, "media_url", lambda p: f"/media/m-inh-1/{p.name}")
    monkeypatch.setattr(visuals.dream, "apply", lambda _src, dst, *_a, **_kw: dst.write_bytes(b"d"))
    monkeypatch.setattr(visuals.client, "call", fake_call)
    monkeypatch.setattr(visuals.client, "persist", fake_persist)
    monkeypatch.setattr(visuals.client, "upload", fake_upload)
    monkeypatch.setattr(ambient.store, "get_memory", lambda _mid: mem)
    monkeypatch.setattr(ambient.store, "mutate", fake_mutate)
    monkeypatch.setattr(ambient.store, "media_path", lambda url: tmp_path / Path(url).name)
    monkeypatch.setattr(ambient.store, "media_url", lambda p: f"/media/m-inh-1/{p.name}")
    monkeypatch.setattr(ambient, "ask", fake_ask)
    monkeypatch.setattr(ambient.client, "call", fake_call)
    monkeypatch.setattr(ambient.client, "persist", fake_persist)
    monkeypatch.setattr(
        ambient, "apply_dream_eq", lambda _src, dst, _muffled, _dur: dst.write_bytes(b"ID3")
    )

    # 1. Generate 3 drafts -> only 1 shared ambient track generated.
    await visuals.drafts("m-inh-1", 0, "ruya", 3, None, check_anachronisms=False, with_ambient=True)
    assert audio_calls == 1
    assert len(mem.images) == 3
    root_amb = mem.images[0].ambient_id
    assert root_amb != ""
    assert all(img.ambient_id == root_amb for img in mem.images)

    # 2. Purely visual refine -> 0 new audio calls, child inherits root ambient_id.
    await visuals.refine(
        "m-inh-1",
        mem.images[0].id,
        "kapı yeşildi",
        None,
        check_anachronisms=False,
        with_ambient=True,
    )
    assert audio_calls == 1
    visual_child = mem.images[-1]
    assert visual_child.ambient_id == root_amb

    # 3. Acoustic/weather shift refine -> 1 new audio call, new ambient_id.
    await visuals.refine(
        "m-inh-1",
        visual_child.id,
        "hafif yağmur yağmaya başladı",
        None,
        check_anachronisms=False,
        with_ambient=True,
    )
    assert audio_calls == 2
    rain_child = mem.images[-1]
    assert rain_child.ambient_id != ""
    assert rain_child.ambient_id != root_amb

    # 4. Re-forking with the same rainy signature reuses cached AmbientSound ($0.00).
    await visuals.refine(
        "m-inh-1",
        visual_child.id,
        "hafif yağmur yağmaya başladı",
        None,
        check_anachronisms=False,
        with_ambient=True,
    )
    assert audio_calls == 2
    assert mem.images[-1].ambient_id == rain_child.ambient_id
    assert DRAFT.endpoint and REFINE.endpoint


def test_apply_dream_eq_produces_valid_mp3(tmp_path: Path) -> None:
    src = tmp_path / "tone.wav"
    dst = tmp_path / "dream.mp3"
    sr = 16000
    t = np.linspace(0, 3.0, int(sr * 3.0), endpoint=False)
    samples = (np.sin(2 * np.pi * 220 * t) * 8000).astype(np.int16)
    with wave.open(str(src), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())

    ambient.apply_dream_eq(src, dst, muffled=True, duration_sec=3.0)
    assert dst.exists() and dst.stat().st_size > 1000


def test_r2_proxy_sets_audio_mime_and_range_headers(monkeypatch: pytest.MonkeyPatch) -> None:
    import io

    from fastapi.testclient import TestClient

    from app.core import objectstore
    from app.main import app

    assert objectstore._guess_content_type("media/m1/ortam_1.mp3", "application/octet-stream") == (
        "audio/mpeg"
    )
    payload = b"0123456789" * 10

    class FakeBody:
        def __init__(self, data: bytes) -> None:
            self._buf = io.BytesIO(data)

        def iter_chunks(self, size: int = 65536):
            while chunk := self._buf.read(size):
                yield chunk

    def fake_open(key: str, byte_range: str | None = None):
        assert key == "media/m1/ortam_1.mp3"
        if byte_range == "bytes=0-9":
            return FakeBody(payload[:10]), "audio/mpeg", 10, "bytes 0-9/100"
        return FakeBody(payload), "audio/mpeg", 100, None

    monkeypatch.setattr(objectstore, "open_object", fake_open)
    client_http = TestClient(app)

    r_full = client_http.get("/api/r2/media/m1/ortam_1.mp3")
    assert r_full.status_code == 200
    assert r_full.headers["content-type"].startswith("audio/mpeg")
    assert r_full.headers["accept-ranges"] == "bytes"
    assert r_full.content == payload

    r_part = client_http.get("/api/r2/media/m1/ortam_1.mp3", headers={"Range": "bytes=0-9"})
    assert r_part.status_code == 206
    assert r_part.headers["content-type"].startswith("audio/mpeg")
    assert r_part.headers["content-range"] == "bytes 0-9/100"
    assert r_part.content == payload[:10]
