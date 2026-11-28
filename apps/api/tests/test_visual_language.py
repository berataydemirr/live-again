"""Tests for Issue #5: true full-frame softening, face blur + sharpness gate, video softening, and framing."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

import cv2
import numpy as np
import pytest

from app.pipeline import anachronism, dream, prompts, visuals
from app.schemas.models import Memory, MemoryCard, Moment, PersonSketch


def _high_freq_scene(w: int = 480, h: int = 320) -> np.ndarray:
    """Create a synthetic scene with crisp high-frequency edges in the center."""
    img = np.full((h, w, 3), 180, dtype=np.uint8)
    for x in range(80, w - 80, 10):
        cv2.line(img, (x, 40), (x, h - 40), (20, 20, 20), 2)
    for y in range(60, h - 60, 12):
        cv2.line(img, (80, y), (w - 80, y), (40, 40, 40), 2)
    return img


def test_full_frame_softening_affects_center_and_monotonic_levels() -> None:
    raw = _high_freq_scene()
    h, w = raw.shape[:2]
    cy0, cy1, cx0, cx1 = h // 4, 3 * h // 4, w // 4, 3 * w // 4
    raw_center_var = dream.laplacian_variance(raw[cy0:cy1, cx0:cx1])

    light_img, light_rep = dream.apply_array(raw, style="ruya", blur_level="light")
    med_img, med_rep = dream.apply_array(raw, style="ruya", blur_level="medium")
    heavy_img, heavy_rep = dream.apply_array(raw, style="ruya", blur_level="heavy")

    med_center_var = dream.laplacian_variance(med_img[cy0:cy1, cx0:cx1])
    assert med_center_var < raw_center_var * 0.55

    assert light_rep.global_sharpness <= dream.BLUR_PRESETS["light"].global_sharpness_max
    assert med_rep.global_sharpness <= dream.BLUR_PRESETS["medium"].global_sharpness_max
    assert heavy_rep.global_sharpness <= dream.BLUR_PRESETS["heavy"].global_sharpness_max
    assert light_rep.global_sharpness >= med_rep.global_sharpness >= heavy_rep.global_sharpness
    assert light_img.shape == med_img.shape == heavy_img.shape == raw.shape


def test_face_sharpness_gate_applies_across_all_styles() -> None:
    raw = _high_freq_scene(480, 320)
    face_box = (170, 90, 120, 120)
    x, y, w, h = face_box
    raw_face_var = dream.laplacian_variance(raw[y : y + h, x : x + w])
    assert raw_face_var > 500.0

    for style in ("ruya", "analog", "suluboya"):
        out, report = dream.apply_array(
            raw, style=style, blur_level="medium", extra_boxes=[face_box]
        )
        out_face_var = dream.laplacian_variance(out[y : y + h, x : x + w])
        assert report.faces_blurred >= 1
        assert out_face_var < raw_face_var * 0.10
        assert report.max_face_sharpness <= dream.BLUR_PRESETS["medium"].face_sharpness_max


def test_soften_video_processes_all_frames(tmp_path: Path) -> None:
    src = tmp_path / "raw.mp4"
    dst = tmp_path / "soft.mp4"
    w, h = 320, 240
    writer = cv2.VideoWriter(
        str(src),
        cv2.VideoWriter_fourcc(*"mp4v"),  # type: ignore[attr-defined]
        10.0,
        (w, h),
    )
    frame = _high_freq_scene(w, h)
    for _ in range(5):
        writer.write(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
    writer.release()

    dream.soften_video(src, dst, style="ruya", blur_level="heavy")
    assert dst.exists() and dst.stat().st_size > 0

    cap = cv2.VideoCapture(str(dst))
    frames_read = 0
    last_var = 0.0
    while True:
        ok, bgr = cap.read()
        if not ok:
            break
        frames_read += 1
        last_var = dream.laplacian_variance(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    cap.release()
    assert frames_read == 5
    assert last_var <= dream.BLUR_PRESETS["heavy"].global_sharpness_max * 1.5


def test_prompts_enforce_back_side_distant_framing_and_object_focus() -> None:
    card = MemoryCard(
        title="1980s Tea",
        era_year=1985,
        place="Kadıköy, İstanbul",
        people=[PersonSketch(role="babası", look="wool coat")],
        moments=[
            Moment(caption="Çay", visual_en="tea glasses on a wooden table", motion_en="steam")
        ],
    )
    for style in ("ruya", "analog", "suluboya"):
        p = prompts.image_prompt(card, 0, style, None)
        assert "First-person POV" in p
        assert "from behind" in p
        assert "hands, everyday objects" in p
        assert "faces never sharp" in p or "soft and indistinct" in p or "few soft washes" in p


async def test_visuals_propagates_blur_level_to_drafts_and_refine(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mem = Memory(
        id="m-blur",
        person_id="p1",
        created_at="2026-11-28T00:00:00Z",
        card=MemoryCard(
            title="1990s Ferry",
            era_year=1993,
            place="Kadıköy, İstanbul",
            moments=[Moment(caption="Vapur", visual_en="ferry deck", motion_en="gentle waves")],
        ),
    )
    applied: list[tuple[str, str]] = []

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    async def fake_call(_mid, _model, _args, _purpose, _cost, _person=None, _files=None):
        return {"images": [{"url": "https://fal.media/x.jpg"}]}

    async def fake_persist(_url: str, _mid: str, name: str) -> str:
        p = tmp_path / f"{name}.jpg"
        p.write_bytes(b"raw")
        return f"/media/m-blur/{p.name}"

    def fake_apply(_src: Path, dst: Path, style: str = "ruya", blur_level: str = "medium"):
        applied.append((style, blur_level))
        dst.write_bytes(b"dream")
        return dream.DreamReport(0, 0.0, 50.0, blur_level)

    monkeypatch.setattr(visuals.store, "get_memory", lambda _mid: mem)
    monkeypatch.setattr(visuals.store, "mutate", fake_mutate)
    monkeypatch.setattr(visuals.store, "media_path", lambda url: tmp_path / Path(url).name)
    monkeypatch.setattr(visuals.store, "media_url", lambda p: f"/media/m-blur/{p.name}")
    monkeypatch.setattr(visuals.dream, "apply", fake_apply)
    monkeypatch.setattr(visuals.client, "call", fake_call)
    monkeypatch.setattr(visuals.client, "persist", fake_persist)

    await visuals.drafts(
        "m-blur",
        0,
        "analog",
        1,
        None,
        check_anachronisms=False,
        blur_level="heavy",
        with_ambient=False,
    )
    assert mem.blur_level == "heavy"
    assert applied[-1] == ("analog", "heavy")

    img_id = mem.images[0].id
    await visuals.refine(
        "m-blur",
        img_id,
        "ışığı biraz daha sıcak yap",
        None,
        check_anachronisms=False,
        with_ambient=False,
    )
    assert applied[-1] == ("analog", "heavy")


def test_selective_blur_keeps_anchors_clearer_than_signs_and_faces() -> None:
    raw = _high_freq_scene(480, 320)
    anchor_box = (40, 180, 120, 100)
    sign_box = (310, 40, 120, 60)
    face_box = (110, 200, 60, 60)  # overlaps anchor right edge; face safety must win

    raw_anchor_var = dream.laplacian_variance(raw[180:270, 40:100])
    out, report = dream.apply_array(
        raw,
        style="ruya",
        blur_level="medium",
        extra_boxes=[face_box],
        blur_more_boxes=[sign_box],
        keep_clearer_boxes=[anchor_box],
    )
    anchor_var = dream.laplacian_variance(out[180:270, 40:100])
    sign_var = dream.laplacian_variance(out[40:100, 310:430])

    assert anchor_var < raw_anchor_var
    assert anchor_var > sign_var * 1.5
    assert report.faces_blurred >= 1
    assert report.max_face_sharpness <= dream.BLUR_PRESETS["medium"].face_sharpness_max


async def test_anachronism_parses_semantic_focus_boxes(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_look(*_args, **_kwargs) -> str:
        return (
            '{"has_anachronism": false, "issues": [], "fix_prompt_tr": "", '
            '"blur_more": [[10, 20, 100, 200], [500, 500, 400, 600], [10, 20]], '
            '"keep_clearer": [[-10, 300, 1200, 700]]}'
        )

    monkeypatch.setattr(anachronism.llm, "look", fake_look)
    card = MemoryCard(
        title="1990s Kızılay",
        era_year=1995,
        place="Kızılay, Ankara",
        objects=["sarı taksi", "EGO otobüsü"],
    )
    rep = await anachronism.inspect_image("m1", "https://fal.media/x.jpg", card, None, ["x.jpg"])
    assert rep.has_anachronism is False
    assert rep.blur_more_boxes == [(10, 20, 100, 200)]
    assert rep.keep_clearer_boxes == [(0, 300, 1000, 700)]


def test_large_rooftop_sign_dissolves_scale_adaptively() -> None:
    raw = np.full((540, 960, 3), 230, dtype=np.uint8)
    cv2.putText(
        raw,
        "KIZILAY GAMA",
        (360, 130),
        cv2.FONT_HERSHEY_SIMPLEX,
        2.2,
        (20, 20, 20),
        5,
        cv2.LINE_AA,
    )
    sign_box = (350, 60, 520, 95)
    x, y, bw, bh = sign_box
    raw_var = dream.laplacian_variance(raw[y : y + bh, x : x + bw])

    out, _ = dream.apply_array(
        raw,
        style="ruya",
        blur_level="medium",
        blur_more_boxes=[sign_box],
    )
    out_var = dream.laplacian_variance(out[y : y + bh, x : x + bw])
    assert out_var < raw_var * 0.05
    assert out_var <= dream.BLUR_PRESETS["medium"].face_sharpness_max * 2.0


def test_face_softening_has_no_rectangular_border_seam() -> None:
    raw = _high_freq_scene(480, 320)
    x, y, w, h = (180, 100, 80, 80)
    out, _ = dream._soften_face_regions(raw, [(x, y, w, h)], dream.BLUR_PRESETS["medium"])
    pad = max(12, int(0.45 * max(w, h)))
    x0, y0 = x - pad, y - pad
    x1, y1 = x + w + pad, y + h + pad
    # Outer ROI border pixels must match raw image exactly (zero rectangular seam).
    assert np.array_equal(out[y0, x0:x1], raw[y0, x0:x1])
    assert np.array_equal(out[y1 - 1, x0:x1], raw[y1 - 1, x0:x1])
    assert np.array_equal(out[y0:y1, x0], raw[y0:y1, x0])
    assert np.array_equal(out[y0:y1, x1 - 1], raw[y0:y1, x1 - 1])
    # Inner face center is still softened.
    assert dream.laplacian_variance(out[y : y + h, x : x + w]) < dream.laplacian_variance(
        raw[y : y + h, x : x + w]
    )


def test_non_skin_tree_texture_has_no_false_positive_face_boxes() -> None:
    foliage = np.full((120, 120, 3), (38, 72, 34), dtype=np.uint8)
    # Place white lifebuoy on a blue sea background so the whole image is color, not grayscale.
    lifebuoy_scene = np.full((120, 120, 3), (40, 110, 175), dtype=np.uint8)
    lifebuoy_scene[10:90, 10:90] = (240, 240, 240)
    assert dream._has_skin_tone(foliage, (10, 10, 80, 80)) is False
    assert dream._has_skin_tone(lifebuoy_scene, (10, 10, 80, 80)) is False

    skin_patch = np.full((120, 120, 3), (205, 155, 130), dtype=np.uint8)
    assert dream._has_skin_tone(skin_patch, (10, 10, 80, 80)) is True


def test_video_detect_every_and_false_positive_blur_guards() -> None:
    assert dream.DETECT_EVERY <= 6

    dark_coat = np.full((80, 80, 3), (35, 22, 18), dtype=np.uint8)
    assert dream._has_skin_tone(dark_coat, (5, 5, 60, 60)) is False

    # Oversized hallucinated sign box (>8% frame area) must be skipped by _soften_sign_regions.
    scene = _high_freq_scene(300, 200)
    out = dream._soften_sign_regions(scene, [(10, 10, 200, 100)], dream.BLUR_PRESETS["medium"])
    assert np.array_equal(out, scene)
