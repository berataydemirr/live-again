"""Hard edge-case & real-media regression tests across KVKK, ingest, dream, film, and tree."""

from __future__ import annotations

import io
import math
import struct
import wave
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import AsyncMock

import cv2
import numpy as np
import pytest
from PIL import Image

from app.core import objectstore, store
from app.integrations.fal.registry import DRAFT, REFINE
from app.pipeline import dream, film, ingest, llm, memory, tree, visuals
from app.privacy import media
from app.privacy.text import assert_clean, redact
from app.schemas.models import (
    Consent,
    GenImage,
    Memory,
    MemoryCard,
    MemoryInput,
    Moment,
    Person,
    Relative,
)

ALBUM_DIR = Path(__file__).resolve().parents[3] / "apps" / "web" / "public" / "album"


@pytest.fixture
def isolated_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    from app.core.config import get_settings

    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def _make_wav_bytes(duration_sec: float = 0.5, sample_rate: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        n_frames = int(duration_sec * sample_rate)
        samples = [
            int(8000 * math.sin(2 * math.pi * 440 * i / sample_rate)) for i in range(n_frames)
        ]
        wf.writeframes(struct.pack("<" + "h" * n_frames, *samples))
    return buf.getvalue()


def _make_mp4(path: Path, width: int, height: int, frames: int = 6, fps: float = 10.0) -> None:
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),  # type: ignore[attr-defined]
        fps,
        (width, height),
    )
    img = np.full((height, width, 3), 160, dtype=np.uint8)
    for x in range(0, width, 16):
        cv2.line(img, (x, 0), (x, height - 1), (30, 30, 30), 2)
    for _ in range(frames):
        writer.write(img)
    writer.release()


def test_kvkk_turkish_dotted_and_dotless_i_redaction() -> None:
    person = Person(
        id="p-tr",
        display_name="İsmail Aydın",
        relatives=[
            Relative(name="Irmak Kaya", role="kızı"),
            Relative(name="Şükrü Öztürk", role="babası"),
        ],
        sensitive_terms=["İstasyon"],
    )
    sample = (
        "Dün ismail ve İSMAİL ile buluşup irmak ve IRMAK'ın yanına gittik. "
        "şükrü de istasyon önündeydi. TC 10000000146, TR330006100519786457841326, "
        "0532 123 45 67, 14.05.1978 günü Alzheimer tanısı kondu."
    )
    red = redact(sample, person)
    low = red.text.lower()
    assert "ismail" not in low
    assert "irmak" not in low
    assert "şükrü" not in low
    assert "istasyon" not in low
    assert "10000000146" not in red.text
    assert "1978 yılı" in red.text
    assert "[SAĞLIK]" in red.text
    assert_clean(red.text, person)


def test_real_album_images_and_adversarial_dimensions(tmp_path: Path) -> None:
    for fname in ("galata.jpg", "guverte.png", "vapur.webp"):
        src = ALBUM_DIR / fname
        assert src.exists(), f"Missing album asset: {src}"
        safe = tmp_path / f"safe_{fname}.jpg"
        dream_out = tmp_path / f"dream_{fname}.jpg"
        media.sanitize_image(src, safe, blur_faces=True)
        assert safe.exists() and safe.stat().st_size > 0
        with Image.open(safe) as im:
            assert im.format == "JPEG"
            assert not im.getexif()
        report = dream.apply(safe, dream_out, style="ruya", blur_level="medium")
        assert dream_out.exists() and report.blur_level == "medium"

    # Transparent RGBA PNG must composite onto white, not black
    rgba_src = tmp_path / "alpha.png"
    rgba = Image.new("RGBA", (120, 120), (0, 0, 0, 0))
    for y in range(40, 80):
        for x in range(40, 80):
            rgba.putpixel((x, y), (200, 100, 50, 255))
    rgba.save(rgba_src, "PNG")
    rgba_safe = tmp_path / "alpha_safe.jpg"
    media.sanitize_image(rgba_src, rgba_safe, blur_faces=False)
    with Image.open(rgba_safe) as out_im:
        corner = out_im.getpixel((5, 5))
        assert (
            isinstance(corner, tuple) and corner[0] >= 245 and corner[1] >= 245 and corner[2] >= 245
        )

    # Extreme 1x1 and 1600x12 aspect ratios must not crash sanitize_image or dream.apply_array
    tiny = tmp_path / "tiny.png"
    Image.new("RGB", (1, 1), (120, 120, 120)).save(tiny)
    media.sanitize_image(tiny, tmp_path / "tiny_safe.jpg", blur_faces=True)
    out_tiny, _ = dream.apply_array(np.full((1, 1, 3), 120, dtype=np.uint8))
    assert out_tiny.shape == (1, 1, 3)

    pano = np.full((12, 1600, 3), 140, dtype=np.uint8)
    out_pano, _ = dream.apply_array(pano)
    assert out_pano.shape == (12, 1600, 3)


def test_real_album_audio_and_corrupt_audio(tmp_path: Path) -> None:
    mp3 = ALBUM_DIR / "vapur.mp3"
    assert mp3.exists()
    wav_out = tmp_path / "clean.wav"
    assert media.clean_audio(mp3, wav_out) is True
    assert wav_out.exists() and wav_out.stat().st_size > 1000

    bad_audio = tmp_path / "bad.mp3"
    bad_audio.write_bytes(b"not-valid-audio-bytes")
    assert media.clean_audio(bad_audio, tmp_path / "bad.wav") is False


async def test_real_album_video_ingest_and_corrupt_video(
    isolated_data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = isolated_data
    person = Person(
        id="p-vid",
        display_name="İsmail Yılmaz",
        consent=Consent(audio=True, likeness=False, research=True),
    )
    mem = Memory(id="m-vid", person_id="p-vid", created_at="2026-11-28T00:00:00Z")
    store.save_person(person)
    store.save_memory(mem)

    monkeypatch.setattr(objectstore, "upload", AsyncMock(return_value=None))
    monkeypatch.setattr(
        ingest.client, "upload", AsyncMock(return_value="https://fal.invalid/frame.jpg")
    )
    monkeypatch.setattr(
        ingest, "look", AsyncMock(return_value="1970'ler Boğaz vapuru, güneşli gün.")
    )
    # Ambient-only video has no speech: _transcribe raises ValueError -> must NOT crash video ingest!
    monkeypatch.setattr(
        ingest, "_transcribe", AsyncMock(side_effect=ValueError("Kayıtta konuşma algılanmadı."))
    )

    vapur_bytes = (ALBUM_DIR / "vapur.mp4").read_bytes()
    item = await ingest.add_file("m-vid", "video", "vapur.mp4", vapur_bytes, person)
    assert item.kind == "video"
    assert item.safe_file
    assert "Boğaz vapuru" in item.redacted_text
    assert "Videoda konuşma algılanmadı" in item.note

    # Corrupt video bytes must fail cleanly with ValueError instead of saving broken empty input
    with pytest.raises(ValueError, match="Video okunamadı"):
        await ingest.add_file("m-vid", "video", "broken.mp4", b"corrupt-mp4-data", person)


def test_odd_dimension_video_softening_and_short_film_mix(tmp_path: Path) -> None:
    odd_src = tmp_path / "odd.mp4"
    odd_dst = tmp_path / "odd_soft.mp4"
    _make_mp4(odd_src, 321, 241, frames=5, fps=10.0)

    dream.soften_video(odd_src, odd_dst, style="ruya", blur_level="heavy")
    cap = cv2.VideoCapture(str(odd_dst))
    count = 0
    w_out = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h_out = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    while cap.read()[0]:
        count += 1
    cap.release()
    assert count == 5
    assert (w_out, h_out) == (320, 240)

    # Short 0.6s clips (< FADE=1.0s) must mix cleanly without negative xfade offset
    c1 = tmp_path / "c1.mp4"
    c2 = tmp_path / "c2.mp4"
    nar = tmp_path / "nar.wav"
    out_film = tmp_path / "film.mp4"
    _make_mp4(c1, 320, 240, frames=6, fps=10.0)
    _make_mp4(c2, 320, 240, frames=6, fps=10.0)
    nar.write_bytes(_make_wav_bytes(0.4))

    film._mix([str(c1), str(c2)], str(nar), None, str(out_film), nar_sec=0.4)
    assert out_film.exists() and out_film.stat().st_size > 1000


async def test_llm_parse_json_and_build_card_coercion(
    isolated_data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = isolated_data
    parsed = llm.parse_json('```json\n{"a": 1, "b": "ok"}\n```\nNot: {bu json değil}')
    assert parsed == {"a": 1, "b": "ok"}

    person = Person(id="p-card", display_name="Ahmet Demir")
    mem = Memory(
        id="m-card",
        person_id="p-card",
        created_at="2026-11-28T00:00:00Z",
        inputs=[MemoryInput(id="in1", kind="text", redacted_text="1974 Kadıköy iskelesi.")],
    )
    store.save_person(person)
    store.save_memory(mem)

    monkeypatch.setattr(
        memory,
        "ask",
        AsyncMock(
            return_value='{"title": "İskele", "era_year": "1974", "place": null, "sensory": null, "moments": []}'
        ),
    )
    card = await memory.build_card("m-card", person)
    assert isinstance(card, MemoryCard)
    assert card.era_year == 1974
    assert len(card.moments) == 1


async def test_tree_cycle_guard_and_single_ref_draft(
    isolated_data: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ = isolated_data
    media_dir = store.media_dir("m-edge")
    media_dir.mkdir(parents=True, exist_ok=True)
    ref_file = media_dir / "ref.jpg"
    Image.new("RGB", (64, 64), (100, 140, 180)).save(ref_file)

    mem = Memory(
        id="m-edge",
        person_id="p1",
        created_at="2026-11-28T00:00:00Z",
        card=MemoryCard(
            title="Test",
            moments=[Moment(caption="An 1", visual_en="sunny pier", motion_en="waves")],
        ),
        inputs=[
            MemoryInput(
                id="in-ref",
                kind="image",
                safe_file=store.media_url(ref_file),
                caption_redacted="Eski iskele",
            )
        ],
        images=[
            GenImage(id="a", kind="draft", moment=0, parent_id="b", url="/media/m-edge/a.jpg"),
            GenImage(id="b", kind="refine", moment=0, parent_id="a", url="/media/m-edge/b.jpg"),
        ],
    )
    store.save_memory(mem)

    # Cycle guard must terminate cleanly
    lineage = tree.get_lineage(mem, "a")
    assert [n.id for n in lineage] == ["b", "a"]

    calls: list[str] = []

    async def fake_call(_mid, model, _args, _purpose, _cost, _person=None, _files=None):
        calls.append(model.endpoint)
        return {"images": [{"url": "https://fal.invalid/out.jpg"}]}

    async def fake_keep(_url, mid, name, _style, _blur="medium"):
        return f"/media/{mid}/{name}.jpg", f"/media/{mid}/{name}_ham.jpg"

    monkeypatch.setattr(visuals.client, "call", fake_call)
    monkeypatch.setattr(
        visuals.client, "upload", AsyncMock(return_value="https://fal.invalid/r.jpg")
    )
    monkeypatch.setattr(visuals, "_keep", fake_keep)
    monkeypatch.setattr(objectstore, "ensure_local", AsyncMock(return_value=ref_file))

    # count=1 with 1 valid ref must call ONLY REFINE (1 image total), and deleted ref falls back to DRAFT
    calls.clear()
    await visuals.drafts("m-edge", 0, "ruya", 1, None, with_ambient=False, ref_input_ids=["in-ref"])
    assert calls == [REFINE.endpoint]

    calls.clear()
    await visuals.drafts(
        "m-edge", 0, "ruya", 1, None, with_ambient=False, ref_input_ids=["deleted-id"]
    )
    assert calls == [DRAFT.endpoint]
