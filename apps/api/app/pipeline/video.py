"""Video generation pipeline: tree-based animation and direct-to-video with ambient audio."""

from __future__ import annotations

import asyncio
from pathlib import Path

import cv2

from app.core import objectstore, store
from app.integrations.fal import client
from app.integrations.fal.registry import AMBIENT, DRAFT, REFINE, VIDEO, VIDEO_SECONDS, estimate
from app.pipeline import ambient, dream, image_input, memory, prompts, tree
from app.privacy.text import redact
from app.schemas.models import (
    BlurLevel,
    GenImage,
    GenVideo,
    Memory,
    Person,
    Style,
    VideoSource,
)


def _video_duration_ms(path: Path) -> int:
    cap = cv2.VideoCapture(str(path))
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        if fps > 0 and frames > 0:
            return int(round((frames / fps) * 1000))
    finally:
        cap.release()
    return VIDEO_SECONDS * 1000


async def _resolve_ambient_audio(
    memory_id: str,
    m: Memory,
    src: GenImage,
    person: Person | None,
    *,
    with_ambient: bool,
    extra_text: str = "",
) -> tuple[str, Path | None]:
    """Reuse an existing branch ambient track locally or generate one if missing."""
    if not with_ambient:
        return "", None

    if src.ambient_id:
        sound = next((s for s in m.ambient_sounds if s.id == src.ambient_id), None)
        if sound is not None:
            try:
                return sound.id, await objectstore.ensure_local(sound.url)
            except Exception:
                pass

    if m.card is not None:
        try:
            sound = await ambient.ensure_ambient_for_scene(
                memory_id, m.card, person, extra_text=extra_text
            )
            if sound is not None:
                return sound.id, await objectstore.ensure_local(sound.url)
        except Exception:
            pass

    return "", None


async def _generate_video_from_image(
    memory_id: str,
    m: Memory,
    src: GenImage,
    person: Person | None,
    *,
    source: VideoSource,
    motion_hint: str = "",
    blur_level: BlurLevel | None = None,
    with_ambient: bool = True,
) -> GenVideo:
    assert m.card is not None
    level: BlurLevel = blur_level or m.blur_level
    clean_hint = redact(motion_hint.strip(), person).text if motion_hint.strip() else ""
    lineage_ctx = tree.branch_context(m, src.id, person) if source == "tree" else ""
    motion_txt = prompts.motion_prompt(
        m.card,
        src.moment,
        lineage_context=lineage_ctx,
        motion_hint=clean_hint,
    )

    url = await client.upload(await objectstore.ensure_local(src.url))
    res = await client.call(
        memory_id,
        VIDEO,
        {
            "prompt": motion_txt,
            "image_url": url,
            "duration": VIDEO_SECONDS,
            "resolution": "768P",
            "prompt_expansion_mode": "disabled",
        },
        f"Canlandırma (an {src.moment + 1})",
        estimate("video"),
        person,
    )
    video_url = res["video"]["url"]

    extra_audio_text = " ".join(part for part in (lineage_ctx, clean_hint) if part)
    resolved_ambient_id, ambient_path = await _resolve_ambient_audio(
        memory_id,
        m,
        src,
        person,
        with_ambient=with_ambient,
        extra_text=extra_audio_text,
    )

    if ambient_path is None and with_ambient and m.card.ambient_en:
        try:
            amb = await client.call(
                memory_id,
                AMBIENT,
                {
                    "video_url": video_url,
                    "prompt": m.card.ambient_en + ", soft, distant, nostalgic",
                    "negative_prompt": "music, speech, voices, loud",
                    "duration": VIDEO_SECONDS + 1,
                },
                "Ortam sesi",
                estimate("ambient"),
                person,
            )
            video_url = amb["video"]["url"]
        except Exception:
            pass

    vid = store.new_id()
    raw_local = await client.persist(video_url, memory_id, f"video_{vid}_ham")
    raw_path = await objectstore.ensure_local(raw_local)
    out_path = raw_path.with_name(f"video_{vid}.mp4")
    if ambient_path is not None:
        await asyncio.to_thread(
            dream.soften_video,
            raw_path,
            out_path,
            m.style,
            level,
            audio_track=ambient_path,
        )
    else:
        await asyncio.to_thread(dream.soften_video, raw_path, out_path, m.style, level)
    duration_ms = _video_duration_ms(out_path)
    uploaded = await objectstore.upload(out_path, memory_id, "Yumuşatılmış video arşivi")
    local = uploaded or store.media_url(out_path)

    gen = GenVideo(
        id=vid,
        image_id=src.id,
        moment=src.moment,
        source=source,
        ambient_id=resolved_ambient_id,
        prompt=motion_txt,
        url=local,
        remote_url=video_url,
        duration_ms=duration_ms,
    )
    async with store.mutate(memory_id) as mm:
        mm.videos.append(gen)
        if source == "direct":
            mm.selected.setdefault(src.moment, src.id)
    return gen


async def animate_from_tree(
    memory_id: str,
    image_id: str | None,
    person: Person | None,
    *,
    moment: int = 0,
    motion_hint: str = "",
    blur_level: BlurLevel | None = None,
    with_ambient: bool = True,
) -> GenVideo:
    """Animate a selected branch (or explicit node) from the memory image tree."""
    m = store.get_memory(memory_id)
    if m is None or m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    src = tree.resolve_target_image(m, image_id, moment)
    return await _generate_video_from_image(
        memory_id,
        m,
        src,
        person,
        source="tree",
        motion_hint=motion_hint,
        blur_level=blur_level,
        with_ambient=with_ambient,
    )


async def generate_direct_video(
    memory_id: str,
    person: Person | None,
    *,
    moment: int = 0,
    style: Style = "ruya",
    blur_level: BlurLevel = "medium",
    motion_hint: str = "",
    ref_input_ids: list[str] | None = None,
    with_ambient: bool = True,
) -> GenVideo:
    """Generate a dreamy video directly from memory inputs via a single pre-blurred anchor frame."""
    m = store.get_memory(memory_id)
    if m is None:
        raise ValueError("Anı bulunamadı")
    if m.card is None:
        await memory.build_card(memory_id, person)
        m = store.get_memory(memory_id)
        if m is None or m.card is None:
            raise ValueError("Önce anı kartını oluşturun")

    moment_idx = min(moment, max(0, len(m.card.moments) - 1))
    base_prompt = prompts.image_prompt(m.card, moment_idx, style, m.research)
    refs = image_input.resolve_reference_images(m, ref_input_ids, default_all_images=True)

    if refs:
        ref_urls = [
            await client.upload(await objectstore.ensure_local(r.safe_file))
            for r in refs
            if r.safe_file
        ]
        used_model = REFINE
        ref_prompt = image_input.build_draft_ref_prompt(refs, base_prompt)
        res = await client.call(
            memory_id,
            REFINE,
            {
                "prompt": ref_prompt,
                "image_urls": ref_urls,
                "aspect_ratio": "16:9",
                "resolution": "1K",
                "output_format": "jpeg",
            },
            "Doğrudan video için referanslı kare",
            estimate("refine"),
            person,
            [r.safe_file.rsplit("/", 1)[-1] for r in refs if r.safe_file],
        )
    else:
        used_model = DRAFT
        res = await client.call(
            memory_id,
            DRAFT,
            {
                "prompt": base_prompt,
                "num_images": 1,
                "aspect_ratio": "16:9",
                "resolution": "1K",
                "output_format": "jpeg",
            },
            "Doğrudan video için başlangıç karesi",
            estimate("draft", count=1),
            person,
        )

    images = res.get("images") or []
    if not images:
        raise ValueError("Başlangıç karesi üretilemedi")
    remote_img_url = images[0]["url"]

    aid = store.new_id()
    anchor_raw = await client.persist(remote_img_url, memory_id, f"taslak_{aid}_ham")
    raw_path = await objectstore.ensure_local(anchor_raw)
    out_path = raw_path.with_name(f"taslak_{aid}.jpg")
    await asyncio.to_thread(dream.apply, raw_path, out_path, style, blur_level)
    anchor_url = await objectstore.upload(
        out_path, memory_id, "Rüya filtresi görseli arşivi"
    ) or store.media_url(out_path)

    ambient_id = ""
    if with_ambient:
        try:
            sound = await ambient.ensure_ambient_for_scene(memory_id, m.card, person)
            ambient_id = sound.id if sound else ""
        except Exception:
            ambient_id = ""

    anchor = GenImage(
        id=aid,
        kind="draft",
        moment=moment_idx,
        round_id=store.new_id(),
        depth=0,
        prompt=base_prompt,
        url=anchor_url,
        raw_url=anchor_raw,
        remote_url=remote_img_url,
        model=used_model.endpoint,
        ambient_id=ambient_id,
    )
    async with store.mutate(memory_id) as mm:
        mm.style = style
        mm.blur_level = blur_level
        mm.images.append(anchor)
        mm.selected.setdefault(moment_idx, aid)

    updated = store.get_memory(memory_id)
    assert updated is not None
    return await _generate_video_from_image(
        memory_id,
        updated,
        anchor,
        person,
        source="direct",
        motion_hint=motion_hint,
        blur_level=blur_level,
        with_ambient=with_ambient,
    )
