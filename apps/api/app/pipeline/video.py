"""Video hattı: ağaçtan canlandırma, doğrudan video ve 3 çekimli story30 modu."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

import cv2
import imageio_ffmpeg

from app.core import ffmpeg_limits, objectstore, store
from app.integrations.fal import client
from app.integrations.fal.registry import (
    AMBIENT,
    DRAFT,
    REFINE,
    STORY_CLIP_SECONDS,
    VIDEO,
    VIDEO_SECONDS,
    estimate,
)
from app.pipeline import ambient, dream, era, image_input, memory, prompts, tree
from app.privacy.text import redact
from app.schemas.models import (
    BlurLevel,
    GenImage,
    GenVideo,
    Memory,
    MemoryCard,
    Person,
    Style,
    VideoDurationMode,
    VideoSource,
)


def _video_duration_ms(path: Path, fallback_seconds: int = VIDEO_SECONDS) -> int:
    cap = cv2.VideoCapture(str(path))
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        if fps > 0 and frames > 0:
            return int(round((frames / fps) * 1000))
    finally:
        cap.release()
    return fallback_seconds * 1000


def _clip_duration_sec(path: Path, fallback: float = float(STORY_CLIP_SECONDS)) -> float:
    cap = cv2.VideoCapture(str(path))
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 25.0)
        frames = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
        if fps > 0 and frames > 0:
            return frames / fps
    finally:
        cap.release()
    return fallback


async def _resolve_ambient_audio(
    memory_id: str,
    m: Memory,
    src: GenImage,
    person: Person | None,
    *,
    with_ambient: bool,
    extra_text: str = "",
) -> tuple[str, Path | None]:
    """Dalın mevcut ortam sesini kullanır, yoksa üretir."""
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


def _build_angle_prompt(
    shot: Literal["establishing", "closeup"],
    card: MemoryCard,
    moment: int,
    style: str,
    lineage_ctx: str,
) -> str:
    """3 çekimli hikâye için dala sadık kamera kadrajı istemi kurar."""
    safe_place = era.sanitize_place(card.place)
    m_obj = card.moments[moment] if card.moments else None
    scene_desc = m_obj.visual_en if m_obj else card.scene
    style_desc = prompts.style_text(style, card.era_year)
    negatives = era.era_negatives(card.era_year, safe_place)
    ctx_note = f" Preserve chosen branch details: {lineage_ctx}." if lineage_ctx else ""

    if shot == "establishing":
        framing = (
            "Reframe this exact memory scene as a wider grounded eye-level establishing view from "
            "first-person POV standing firmly on the same ground plane or sidewalk (never aerial, "
            "never elevated above the street, never floating, and never showing the viewer's feet "
            "or shoes): step slightly back on the ground to reveal more of the surrounding "
            "architecture, trees, street or sea, and nostalgic atmosphere while keeping the exact "
            "same weather, golden light, clothing, and companions standing or walking naturally on "
            "the ground seen from behind or soft side profile."
        )
    else:
        framing = (
            "Reframe this exact memory scene as an intimate grounded first-person POV close-up "
            "detail shot: focus closely ONLY on existing foreground objects, textures, hands, or "
            "details that already naturally belong to this exact scene (never invent unrelated "
            "furniture, tables, or props that are not in the scene, and never show the viewer's "
            "feet, shoes, or legs) with the exact same weather, warm light, and soft-focused "
            "background."
        )

    return prompts.detoken(
        f"{framing} Scene: {scene_desc}.{ctx_note} Style: {style_desc}. {negatives}"
    )[:3500]


def _stitch_story_clips(
    clips: list[Path],
    out: Path,
    audio_track: Path | None,
    fade_sec: float = 1.2,
) -> None:
    """Yumuşatılmış klipleri geçişlerle tek, kesintisiz ~28 sn filme birleştirir."""
    if not clips:
        raise ValueError("Birleştirilecek video karesi yok")

    durs = [_clip_duration_sec(c) for c in clips]
    n = len(clips)
    eff_fade = min(fade_sec, max(0.2, min(durs) * 0.4)) if n > 1 else 0.0
    total = max(1.0, sum(durs) - eff_fade * max(0, n - 1))

    exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd: list[str] = [exe, "-y", "-loglevel", "error", *ffmpeg_limits.FILTER]
    for c in clips:
        cmd += ["-i", str(c)]
    if audio_track is not None and audio_track.is_file():
        cmd += ["-stream_loop", "-1", "-i", str(audio_track)]

    filters: list[str] = []
    for idx in range(n):
        filters.append(
            f"[{idx}:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,"
            f"fps=25,format=yuv420p,setsar=1[v{idx}]"
        )

    last = "v0"
    offset = 0.0
    for idx in range(1, n):
        offset += durs[idx - 1] - eff_fade
        filters.append(
            f"[{last}][v{idx}]xfade=transition=fade:duration={eff_fade:.2f}:offset={max(0.0, offset):.2f}[x{idx}]"
        )
        last = f"x{idx}"

    fade_out_v = max(0.0, total - 1.2)
    filters.append(f"[{last}]fade=t=in:st=0:d=0.8,fade=t=out:st={fade_out_v:.2f}:d=1.2[vout]")

    if audio_track is not None and audio_track.is_file():
        fade_out_a = max(0.0, total - 1.5)
        filters.append(
            f"[{n}:a]atrim=0:{total:.2f},afade=t=in:st=0:d=0.8,"
            f"afade=t=out:st={fade_out_a:.2f}:d=1.5,volume=0.85[aout]"
        )
        cmd += [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[vout]",
            "-map",
            "[aout]",
            "-c:a",
            "aac",
            "-b:a",
            "128k",
        ]
    else:
        cmd += ["-filter_complex", ";".join(filters), "-map", "[vout]"]

    cmd += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-shortest",
        *ffmpeg_limits.THREADS,
        str(out),
    ]
    subprocess.run(cmd, check=True)


async def _generate_story30_from_image(
    memory_id: str,
    m: Memory,
    src: GenImage,
    person: Person | None,
    *,
    source: VideoSource,
    level: BlurLevel,
    lineage_ctx: str,
    clean_hint: str,
    motion_txt: str,
    with_ambient: bool,
) -> GenVideo:
    if m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    anchor_local = await objectstore.ensure_local(src.url)
    anchor_url = await client.upload(anchor_local)

    # 1) Generate 2 complementary camera angles anchored on the chosen image.
    wide_prompt = _build_angle_prompt("establishing", m.card, src.moment, m.style, lineage_ctx)
    close_prompt = _build_angle_prompt("closeup", m.card, src.moment, m.style, lineage_ctx)
    angle_results = await asyncio.gather(
        client.call(
            memory_id,
            REFINE,
            {
                "prompt": wide_prompt,
                "image_urls": [anchor_url],
                "aspect_ratio": "16:9",
                "resolution": "1K",
                "output_format": "jpeg",
            },
            "Anı klibi geniş açı karesi",
            estimate("refine"),
            person,
        ),
        client.call(
            memory_id,
            REFINE,
            {
                "prompt": close_prompt,
                "image_urls": [anchor_url],
                "aspect_ratio": "16:9",
                "resolution": "1K",
                "output_format": "jpeg",
            },
            "Anı klibi yakın plan karesi",
            estimate("refine"),
            person,
        ),
    )

    with TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        shot_urls: list[str] = []
        shot_prompts: list[str] = []

        # Apply matching Pro-Mist dreamy filter to generated angle frames before I2V.
        wide_imgs = angle_results[0].get("images") or []
        if wide_imgs:
            wide_raw_url = await client.persist(
                wide_imgs[0]["url"], memory_id, f"story_wide_{src.id}_ham", archive=False
            )
            wide_raw_path = await objectstore.ensure_local(wide_raw_url)
            wide_dream = tmp_dir / "wide_dream.jpg"
            await asyncio.to_thread(dream.apply, wide_raw_path, wide_dream, m.style, level)
            shot_urls.append(await client.upload(wide_dream))
            shot_prompts.append(
                prompts.motion_prompt(
                    m.card,
                    src.moment,
                    lineage_context=lineage_ctx,
                    motion_hint="grounded slow establishing pan at human eye level",
                    shot_override=(
                        "Steady grounded eye-level wide shot with very subtle handheld breathing; "
                        "passersby walk naturally with real footsteps on the ground, vehicles roll "
                        "smoothly on wheels, smoke and leaves drift gently in the breeze"
                    ),
                )
            )

        shot_urls.append(anchor_url)
        shot_prompts.append(motion_txt)

        close_imgs = angle_results[1].get("images") or []
        if close_imgs:
            close_raw_url = await client.persist(
                close_imgs[0]["url"], memory_id, f"story_close_{src.id}_ham", archive=False
            )
            close_raw_path = await objectstore.ensure_local(close_raw_url)
            close_dream = tmp_dir / "close_dream.jpg"
            await asyncio.to_thread(dream.apply, close_raw_path, close_dream, m.style, level)
            shot_urls.append(await client.upload(close_dream))
            shot_prompts.append(
                prompts.motion_prompt(
                    m.card,
                    src.moment,
                    lineage_context=lineage_ctx,
                    motion_hint="subtle natural ambient motion on existing foreground details",
                    shot_override=(
                        "Steady grounded close-up detail shot anchored naturally in place; subtle "
                        "shimmer of light, rising steam, gentle fabric and background movement "
                        "without walking or floating"
                    ),
                )
            )

        # 2) Animate all keyframes with 10s I2V clips (paced by fal_max_concurrency semaphore).
        video_results = await asyncio.gather(
            *[
                client.call(
                    memory_id,
                    VIDEO,
                    {
                        "prompt": p_txt,
                        "image_url": u_str,
                        "duration": STORY_CLIP_SECONDS,
                        "resolution": "768P",
                        "prompt_expansion_mode": "disabled",
                    },
                    f"Anı klibi çekimi {idx + 1}/{len(shot_urls)}",
                    estimate("video", seconds=STORY_CLIP_SECONDS),
                    person,
                )
                for idx, (u_str, p_txt) in enumerate(zip(shot_urls, shot_prompts, strict=True))
            ]
        )

        # 3) Fast dream softening pass per clip (~5-6s each).
        soft_clips: list[Path] = []
        last_remote_url = ""
        for idx, v_res in enumerate(video_results):
            last_remote_url = v_res["video"]["url"]
            raw_v_url = await client.persist(
                last_remote_url, memory_id, f"story_clip_{idx}_ham", archive=False
            )
            raw_v_path = await objectstore.ensure_local(raw_v_url)
            soft_v_path = tmp_dir / f"soft_{idx}.mp4"
            await asyncio.to_thread(dream.soften_video, raw_v_path, soft_v_path, m.style, level)
            soft_clips.append(soft_v_path)

        # 4) Reuse/ensure continuous ambient sound ONCE ($0 local mux) and stitch ~28s MP4.
        extra_audio = " ".join(part for part in (lineage_ctx, clean_hint) if part)
        resolved_ambient_id, ambient_path = await _resolve_ambient_audio(
            memory_id,
            m,
            src,
            person,
            with_ambient=with_ambient,
            extra_text=extra_audio,
        )

        vid = store.new_id()
        out_path = store.media_dir(memory_id) / f"video_{vid}.mp4"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(_stitch_story_clips, soft_clips, out_path, ambient_path)

    duration_ms = _video_duration_ms(out_path, fallback_seconds=28)
    uploaded = await objectstore.upload(out_path, memory_id, "Anı klibi arşivi")
    local = uploaded or store.media_url(out_path)
    gen = GenVideo(
        id=vid,
        image_id=src.id,
        moment=src.moment,
        source=source,
        duration_mode="story30",
        ambient_id=resolved_ambient_id,
        prompt=motion_txt,
        url=local,
        remote_url=last_remote_url,
        duration_ms=duration_ms,
    )
    async with store.mutate(memory_id) as mm:
        mm.videos.append(gen)
        if source == "direct":
            mm.selected.setdefault(src.moment, src.id)
    return gen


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
    duration_mode: VideoDurationMode = "short",
) -> GenVideo:
    if m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    level: BlurLevel = blur_level or m.blur_level
    clean_hint = redact(motion_hint.strip(), person).text if motion_hint.strip() else ""
    lineage_ctx = tree.branch_context(m, src.id, person) if source == "tree" else ""
    motion_txt = prompts.motion_prompt(
        m.card,
        src.moment,
        lineage_context=lineage_ctx,
        motion_hint=clean_hint,
    )

    if duration_mode == "story30":
        return await _generate_story30_from_image(
            memory_id,
            m,
            src,
            person,
            source=source,
            level=level,
            lineage_ctx=lineage_ctx,
            clean_hint=clean_hint,
            motion_txt=motion_txt,
            with_ambient=with_ambient,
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
    raw_local = await client.persist(video_url, memory_id, f"video_{vid}_ham", archive=False)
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
        duration_mode="short",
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
    duration_mode: VideoDurationMode = "short",
) -> GenVideo:
    """Anı ağacındaki seçili dalı (ya da verilen düğümü) canlandırır."""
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
        duration_mode=duration_mode,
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
    duration_mode: VideoDurationMode = "short",
) -> GenVideo:
    """Önceden bulanıklaştırılmış tek çapa kareyle girdilerden doğrudan rüyamsı video üretir."""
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
    if updated is None:
        raise ValueError("Anı bulunamadı")
    return await _generate_video_from_image(
        memory_id,
        updated,
        anchor,
        person,
        source="direct",
        motion_hint=motion_hint,
        blur_level=blur_level,
        with_ambient=with_ambient,
        duration_mode=duration_mode,
    )
