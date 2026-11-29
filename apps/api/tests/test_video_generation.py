import asyncio
import io
import subprocess
import wave
from pathlib import Path
from unittest.mock import AsyncMock

import cv2
import imageio_ffmpeg
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.core import objectstore, store
from app.core.config import get_settings
from app.main import app
from app.pipeline import dream, prompts, video
from app.privacy.text import assert_clean
from app.schemas.models import (
    AmbientSound,
    Consent,
    GenImage,
    Memory,
    MemoryCard,
    MemoryInput,
    Moment,
    Person,
    Relative,
)


def _make_jpeg_bytes(size: tuple[int, int] = (160, 90)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, (170, 140, 110)).save(buf, format="JPEG")
    return buf.getvalue()


def _make_mp4(path: Path, frames: int = 8, size: tuple[int, int] = (160, 96)) -> None:
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),  # type: ignore[attr-defined]
        8.0,
        size,
    )
    try:
        for idx in range(frames):
            frame = np.full((size[1], size[0], 3), 120 + idx * 5, dtype=np.uint8)
            writer.write(frame)
    finally:
        writer.release()


def _make_wav(path: Path, seconds: float = 1.0) -> None:
    rate = 16000
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(b"\x00\x00" * int(rate * seconds))


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Person, Memory]:
    from tests.conftest import TEST_USER_ID

    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    p = store.save_person(
        Person(
            id="p_vid",
            owner_id=str(TEST_USER_ID),
            display_name="Hasan",
            birth_year=1950,
            hometown="İzmir",
            relatives=[Relative(name="Mehmet", role="arkadaşı")],
            sensitive_terms=["Moda Caddesi"],
            consent=Consent(audio=False, likeness=False, research=False),
        )
    )
    m = store.save_memory(
        Memory(
            id="m_vid",
            person_id=p.id,
            owner_id=str(TEST_USER_ID),
            created_at=store.now(),
            card=MemoryCard(
                title="Kordon",
                era_year=1988,
                place="İzmir, Kordon",
                scene="Deniz kenarında çay keyfi.",
                ambient_en="gentle sea waves, distant seagulls",
                moments=[
                    Moment(
                        caption="An 1",
                        visual_en="1988 Izmir seafront at sunset",
                        motion_en="gentle sea breeze and shimmering water",
                    )
                ],
            ),
        )
    )
    return p, m


def test_motion_prompt_flux_lineage_and_kvkk(env: tuple[Person, Memory]) -> None:
    p, m = env
    assert m.card is not None
    txt = prompts.motion_prompt(
        m.card,
        0,
        lineage_context="Fırtınalı Akşamüstü -> Çay Bardağı",
        motion_hint="rüzgar hafifçe essin",
    )
    assert "fluid" in txt.lower()
    assert "Fırtınalı Akşamüstü" in txt
    assert "rüzgar hafifçe essin" in txt
    assert_clean(txt, p)


def test_dream_soften_video_flux_and_external_audio_mux(tmp_path: Path) -> None:
    assert dream._flux_vf("ruya", "medium") == ""
    assert dream._flux_vf("ruya", "heavy") == "vignette=angle=PI/7"
    assert dream._flux_vf("ruya", "light") == ""
    assert dream._flux_vf("analog", "heavy") == ""

    src = tmp_path / "src.mp4"
    wav = tmp_path / "amb.wav"
    dst = tmp_path / "dst.mp4"
    _make_mp4(src)
    _make_wav(wav)

    dream.soften_video(src, dst, style="ruya", blur_level="medium", audio_track=wav)
    assert dst.is_file()
    assert not dst.with_name(f"{dst.stem}_tmp_silent.mp4").exists()

    exe = imageio_ffmpeg.get_ffmpeg_exe()
    probe = subprocess.run(
        [exe, "-i", str(dst)], capture_output=True, text=True, encoding="utf-8", errors="ignore"
    )
    assert "Audio:" in probe.stderr


async def test_animate_from_tree_reuses_branch_ambient_and_lineage(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    p, m = env
    d = store.media_dir("m_vid")
    d.mkdir(parents=True, exist_ok=True)
    img_path = d / "b1.jpg"
    img_path.write_bytes(_make_jpeg_bytes())
    amb_path = d / "amb_1.wav"
    _make_wav(amb_path)
    raw_vid = d / "raw.mp4"
    _make_mp4(raw_vid)

    m.ambient_sounds = [
        AmbientSound(
            id="amb1",
            url=store.media_url(amb_path),
            prompt="sea waves",
            description_tr="Deniz dalgası",
        )
    ]
    m.images = [
        GenImage(id="root", kind="draft", moment=0, depth=0, url="/media/m_vid/root.jpg"),
        GenImage(
            id="b1",
            kind="refine",
            moment=0,
            parent_id="root",
            round_id="r1",
            branch_label="Fırtınalı",
            feedback="Mehmet ile Moda Caddesi yakınında yağmur yağsın",
            depth=1,
            url=store.media_url(img_path),
            ambient_id="amb1",
        ),
    ]
    m.selected = {0: "b1"}
    store.save_memory(m)

    calls: list[tuple[str, dict]] = []

    async def fake_call(mid, model, args, purpose, cost, person, files=None):
        calls.append((model.endpoint, args))
        return {"video": {"url": "https://fal.invalid/v.mp4"}}

    monkeypatch.setattr(
        video.client, "upload", AsyncMock(return_value="https://fal.invalid/b1.jpg")
    )
    monkeypatch.setattr(video.client, "call", fake_call)
    monkeypatch.setattr(
        video.client,
        "persist",
        AsyncMock(return_value=store.media_url(raw_vid)),
    )
    monkeypatch.setattr(objectstore, "upload", AsyncMock(return_value=None))

    gen = await video.animate_from_tree(
        "m_vid",
        None,
        p,
        moment=0,
        motion_hint="Mehmet el sallasın, martılar uçsun",
    )
    assert len(calls) == 1
    assert calls[0][0] == video.VIDEO.endpoint
    assert "Fırtınalı" in calls[0][1]["prompt"]
    assert "Mehmet" not in calls[0][1]["prompt"]
    assert "Moda Caddesi" not in calls[0][1]["prompt"]
    assert gen.source == "tree"
    assert gen.image_id == "b1"
    assert gen.ambient_id == "amb1"
    assert gen.duration_ms > 0

    exe = imageio_ffmpeg.get_ffmpeg_exe()
    probe = await asyncio.to_thread(
        subprocess.run,
        [exe, "-i", str(store.media_path(gen.url))],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
    )
    assert "Audio:" in probe.stderr


async def test_generate_direct_video_auto_card_and_ref_anchor(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch
) -> None:
    p, m = env
    m.card = None
    d = store.media_dir("m_vid")
    d.mkdir(parents=True, exist_ok=True)
    ref_img = d / "temiz_ref.jpg"
    ref_img.write_bytes(_make_jpeg_bytes())
    raw_anchor = d / "anchor_raw.jpg"
    raw_anchor.write_bytes(_make_jpeg_bytes((320, 180)))
    amb_path = d / "amb_direct.wav"
    _make_wav(amb_path)
    raw_vid = d / "raw_direct.mp4"
    _make_mp4(raw_vid)

    m.inputs = [
        MemoryInput(
            id="in_img",
            kind="image",
            safe_file=store.media_url(ref_img),
            redacted_text="1988 sahil fotoğrafı",
            caption_redacted="Deniz kenarı",
            image_role="place",
        ),
        MemoryInput(
            id="in_txt",
            kind="text",
            redacted_text="1988 yazında sahilde çay içerdik.",
        ),
    ]
    store.save_memory(m)

    async def fake_build_card(mid: str, person: Person | None) -> MemoryCard:
        card = MemoryCard(
            title="Sahil",
            era_year=1988,
            place="İzmir",
            scene="Sahilde çay.",
            ambient_en="waves",
            moments=[Moment(caption="An", visual_en="1988 seafront", motion_en="waves")],
        )
        async with store.mutate(mid) as mm:
            mm.card = card
        return card

    monkeypatch.setattr(video.memory, "build_card", fake_build_card)
    monkeypatch.setattr(
        video.ambient,
        "ensure_ambient_for_scene",
        AsyncMock(
            return_value=AmbientSound(
                id="amb_d",
                url=store.media_url(amb_path),
                prompt="waves",
                description_tr="Dalgalar",
            )
        ),
    )

    calls: list[str] = []

    async def fake_call(mid, model, args, purpose, cost, person, files=None):
        calls.append(model.endpoint)
        if model.endpoint in (video.DRAFT.endpoint, video.REFINE.endpoint):
            return {"images": [{"url": "https://fal.invalid/anchor.jpg"}]}
        return {"video": {"url": "https://fal.invalid/direct.mp4"}}

    async def fake_persist(remote: str, mid: str, name: str, **_kwargs: object) -> str:
        if "taslak_" in name:
            return store.media_url(raw_anchor)
        return store.media_url(raw_vid)

    monkeypatch.setattr(video.client, "upload", AsyncMock(return_value="https://fal.invalid/u"))
    monkeypatch.setattr(video.client, "call", fake_call)
    monkeypatch.setattr(video.client, "persist", fake_persist)
    monkeypatch.setattr(objectstore, "upload", AsyncMock(return_value=None))

    gen = await video.generate_direct_video("m_vid", p, style="ruya", blur_level="medium")
    assert calls == [video.REFINE.endpoint, video.VIDEO.endpoint]
    assert gen.source == "direct"
    assert gen.ambient_id == "amb_d"
    saved = store.get_memory("m_vid")
    assert saved is not None
    assert len(saved.images) == 1 and saved.images[0].id == gen.image_id
    assert len(saved.videos) == 1


def test_video_routes_validation_and_dispatch(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, m = env
    m.images = [
        GenImage(id="r1a", kind="refine", moment=0, round_id="r1", url="/media/m_vid/a.jpg"),
        GenImage(id="r1b", kind="refine", moment=0, round_id="r1", url="/media/m_vid/b.jpg"),
    ]
    store.save_memory(m)

    with TestClient(app) as tc:
        blocked = tc.post("/api/memories/m_vid/animate", json={"moment": 0})
        assert blocked.status_code == 400

        assert tc.post("/api/memories/m_vid/select/0", json={"image_id": "r1b"}).status_code == 200
        monkeypatch.setattr(video, "animate_from_tree", AsyncMock(return_value=None))
        ok_tree = tc.post(
            "/api/memories/m_vid/animate",
            json={"moment": 0, "motion_hint": "hafif rüzgar"},
        )
        assert ok_tree.status_code == 200

        from tests.conftest import TEST_USER_ID

        m_empty = store.save_memory(
            Memory(
                id="m_empty",
                person_id="p_vid",
                owner_id=str(TEST_USER_ID),
                created_at=store.now(),
            )
        )
        bad_direct = tc.post(f"/api/memories/{m_empty.id}/videos/direct", json={})
        assert bad_direct.status_code == 400

        monkeypatch.setattr(video, "generate_direct_video", AsyncMock(return_value=None))
        ok_direct = tc.post("/api/memories/m_vid/videos/direct", json={"motion_hint": "dalga"})
        assert ok_direct.status_code == 200


def test_stitch_story_clips_crossfades_and_muxes_audio(tmp_path: Path) -> None:
    clips = [tmp_path / f"c{i}.mp4" for i in range(3)]
    for c in clips:
        _make_mp4(c, frames=16)  # 2.0s each at 8 fps
    wav = tmp_path / "amb.wav"
    _make_wav(wav, seconds=6.0)
    out = tmp_path / "story.mp4"

    video._stitch_story_clips(clips, out, wav, fade_sec=0.5)
    assert out.is_file()
    dur_ms = video._video_duration_ms(out)
    # 3 * 2.0s - 2 * 0.5s = ~5.0s
    assert 4200 <= dur_ms <= 5800

    exe = imageio_ffmpeg.get_ffmpeg_exe()
    probe = subprocess.run(
        [exe, "-i", str(out)], capture_output=True, text=True, encoding="utf-8", errors="ignore"
    )
    assert "Audio:" in probe.stderr


async def test_animate_from_tree_story30_generates_3_angles_and_10s_clips(
    env: tuple[Person, Memory], monkeypatch: pytest.MonkeyPatch
) -> None:
    p, m = env
    d = store.media_dir("m_vid")
    d.mkdir(parents=True, exist_ok=True)
    img_path = d / "b1.jpg"
    img_path.write_bytes(_make_jpeg_bytes())
    raw_angle = d / "angle_raw.jpg"
    raw_angle.write_bytes(_make_jpeg_bytes((320, 180)))
    amb_path = d / "amb_story.wav"
    _make_wav(amb_path, seconds=4.0)
    raw_vid = d / "raw_story.mp4"
    _make_mp4(raw_vid, frames=16)

    m.ambient_sounds = [
        AmbientSound(
            id="amb_s",
            url=store.media_url(amb_path),
            prompt="sea waves",
            description_tr="Deniz dalgası",
        )
    ]
    m.images = [
        GenImage(
            id="b1",
            kind="refine",
            moment=0,
            branch_label="Güneşli",
            depth=1,
            url=store.media_url(img_path),
            ambient_id="amb_s",
        )
    ]
    m.selected = {0: "b1"}
    store.save_memory(m)

    calls: list[tuple[str, dict]] = []

    async def fake_call(mid, model, args, purpose, cost, person, files=None):
        calls.append((model.endpoint, args))
        if model.endpoint == video.REFINE.endpoint:
            return {"images": [{"url": "https://fal.invalid/angle.jpg"}]}
        return {"video": {"url": "https://fal.invalid/clip.mp4"}}

    async def fake_persist(remote: str, mid: str, name: str, **_kwargs: object) -> str:
        if "story_wide_" in name or "story_close_" in name:
            return store.media_url(raw_angle)
        return store.media_url(raw_vid)

    monkeypatch.setattr(video.client, "upload", AsyncMock(return_value="https://fal.invalid/u"))
    monkeypatch.setattr(video.client, "call", fake_call)
    monkeypatch.setattr(video.client, "persist", fake_persist)
    monkeypatch.setattr(objectstore, "upload", AsyncMock(return_value=None))

    gen = await video.animate_from_tree(
        "m_vid",
        None,
        p,
        moment=0,
        duration_mode="story30",
    )
    refine_calls = [c for c in calls if c[0] == video.REFINE.endpoint]
    video_calls = [c for c in calls if c[0] == video.VIDEO.endpoint]
    mmaudio_calls = [c for c in calls if "mmaudio" in c[0]]
    assert len(refine_calls) == 2
    assert len(video_calls) == 3
    assert all(c[1]["duration"] == video.STORY_CLIP_SECONDS for c in video_calls)
    assert len(mmaudio_calls) == 0
    assert gen.duration_mode == "story30"
    assert gen.ambient_id == "amb_s"


def test_motion_and_angle_prompts_enforce_grounded_physics() -> None:
    card = MemoryCard(
        title="Taksim",
        era_year=1976,
        place="Taksim, İstanbul",
        scene="Islak kaldırımda yürüyüş.",
        moments=[
            Moment(
                caption="Yürüyüş",
                visual_en="wet street with trolleybuses and a companion walking ahead",
                motion_en="Slowly walking forward along the wet street",
            )
        ],
    )
    base = prompts.motion_prompt(card, 0)
    assert "natural gravity" in base
    assert "never floating" in base
    assert "feet firmly planted" in base
    assert "floating drift" not in base
    assert "Slowly walking forward" in base

    over = prompts.motion_prompt(card, 0, shot_override="Steady grounded close-up")
    assert "Steady grounded close-up" in over
    assert "Slowly walking forward" not in over

    assert "feet, shoes" in prompts.POV_DIRECTIVE

    wide = video._build_angle_prompt("establishing", card, 0, "ruya", "")
    assert "never aerial" in wide
    assert "never floating" in wide

    close = video._build_angle_prompt("closeup", card, 0, "ruya", "")
    assert "never invent unrelated furniture" in close
    assert "tea glasses" not in close
