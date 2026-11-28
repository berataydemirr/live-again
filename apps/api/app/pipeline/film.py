"""Anı filmi: canlandırılmış anlar + anlatıcı + dönem müziği.

Ses ve müzik fal'da üretilir; birleştirme yerelde (paketli ffmpeg) yapılır. Böylece kareler
arasında yumuşak geçiş ve ses dengesi (müzik kısık, anlatım önde) kurulur, son film dışarı çıkmaz.
"""

import asyncio
import logging
import subprocess

import cv2
import imageio_ffmpeg

from app.core import objectstore, store
from app.integrations.fal import client
from app.integrations.fal.registry import MUSIC, MUSIC_FALLBACK, TTS, estimate
from app.privacy.text import redact
from app.schemas.models import Person

log = logging.getLogger("live-again")
FADE = 1.0  # sn, kareler arası çözülme


def _duration(path: str) -> float:
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 25
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or fps * 6
    cap.release()
    return frames / fps


def _has_audio(path: str) -> bool:
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    p = subprocess.run(
        [exe, "-i", path], capture_output=True, text=True, encoding="utf-8", errors="ignore"
    )
    return "Audio:" in p.stderr


def _mix(
    videos: list[str], narration: str | None, music: str | None, out: str, nar_sec: float = 0
) -> None:
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    args = [exe, "-y", "-loglevel", "error"]
    for v in videos:
        args += ["-i", v]
    n = len(videos)
    if narration:
        args += ["-i", narration]
    if music:
        args += ["-i", music]

    durs = [_duration(v) for v in videos]
    video_total = sum(durs) - FADE * (n - 1)
    # Anlatım videodan uzunsa son kare yavaşça bekletilir
    total = max(video_total, nar_sec + 1.2 + 1.5)
    f: list[str] = []
    for i in range(n):
        f.append(
            f"[{i}:v]scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,"
            f"fps=25,format=yuv420p,setsar=1[v{i}]"
        )
    # görüntü: çözülerek geçiş
    last, offset = "v0", 0.0
    for i in range(1, n):
        offset += durs[i - 1] - FADE
        f.append(f"[{last}][v{i}]xfade=transition=fade:duration={FADE}:offset={offset:.2f}[x{i}]")
        last = f"x{i}"
    hold = (
        f"tpad=stop_mode=clone:stop_duration={total - video_total:.2f},"
        if total > video_total
        else ""
    )
    f.append(
        f"[{last}]{hold}fade=t=in:st=0:d=1,fade=t=out:st={max(0, total - 1.5):.2f}:d=1.5[vout]"
    )

    # ses: ortam sesleri (videodan), anlatım, müzik
    audio: list[str] = []
    amb = [i for i, v in enumerate(videos) if _has_audio(v)]
    t = 0.0
    starts = []
    for d in durs:
        starts.append(t)
        t += d - FADE
    for i in amb:
        ms = int(starts[i] * 1000)
        f.append(f"[{i}:a]volume=0.55,adelay={ms}|{ms}[a{i}]")
        audio.append(f"[a{i}]")
    idx = n
    if narration:
        f.append(f"[{idx}:a]volume=1.0,adelay=1200|1200[nar]")
        audio.append("[nar]")
        idx += 1
    if music:
        f.append(
            f"[{idx}:a]volume=0.22,atrim=0:{total:.2f},afade=t=in:d=2,"
            f"afade=t=out:st={max(0, total - 3):.2f}:d=3[mus]"
        )
        audio.append("[mus]")
    if audio:
        f.append(
            f"{''.join(audio)}amix=inputs={len(audio)}:normalize=0:duration=longest,"
            f"atrim=0:{total:.2f}[aout]"
        )
        args += ["-filter_complex", ";".join(f), "-map", "[vout]", "-map", "[aout]"]
    else:
        args += ["-filter_complex", ";".join(f), "-map", "[vout]"]
    args += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "20",
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-movflags",
        "+faststart",
        out,
    ]
    subprocess.run(args, check=True)


async def _music(memory_id: str, desc: str, person: Person | None) -> str | None:
    """Önce MiniMax, olmazsa Stable Audio; ikisi de olmazsa film müziksiz çıkar."""
    prompt = f"{desc}, instrumental, gentle, nostalgic, soft dynamics, no vocals"[:2000]
    tries = [
        (MUSIC, {"prompt": prompt, "is_instrumental": True}, estimate("music")),
        (MUSIC_FALLBACK, {"prompt": prompt, "seconds_total": 45}, estimate("music_fallback")),
    ]
    for model, args, cost in tries:
        try:
            res = await client.call(memory_id, model, args, "Dönem müziği", cost, person)
            return res["audio"]["url"]
        except Exception as e:  # sağlayıcı kesintisi filmi durdurmaz
            log.warning("müzik modeli başarısız (%s): %s", model.endpoint, e)
    return None


async def make_film(memory_id: str, person: Person | None, with_music: bool = True) -> None:
    m = store.get_memory(memory_id)
    if m is None or m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    # Her an için seçili görselin en son videosu, an sırasıyla
    by_image = {v.image_id: v for v in m.videos}
    ordered = []
    for moment in sorted({i.moment for i in m.images}):
        img_id = m.selected.get(moment)
        vids = [v for v in m.videos if v.image_id == img_id] if img_id else []
        if not vids:
            vids = [
                v
                for v in m.videos
                if next((i for i in m.images if i.id == v.image_id and i.moment == moment), None)
            ]
        if vids:
            ordered.append(vids[-1])
    if not ordered:
        ordered = list(by_image.values())
    if not ordered:
        raise ValueError("Önce en az bir anı canlandırın")

    narration_text = redact(m.card.narration, person).text
    tts = client.call(
        memory_id,
        TTS,
        {
            "prompt": narration_text,
            "output_format": "url",
            "language_boost": "Turkish",
            "voice_setting": {"voice_id": "Calm_Woman", "speed": 0.9, "emotion": "neutral"},
        },
        "Anlatıcı sesi",
        estimate("tts", chars=len(narration_text)),
        person,
    )
    music = _music(memory_id, m.card.music_en, person) if with_music and m.card.music_en else None
    nar, mus_url = await asyncio.gather(tts, music or asyncio.sleep(0, result=None))

    fid = store.new_id()
    nar_local = await client.persist(nar["audio"]["url"], memory_id, f"anlatim_{fid}")
    mus_local = await client.persist(mus_url, memory_id, f"muzik_{fid}") if mus_url else ""

    out = store.media_dir(memory_id) / f"film_{fid}.mp4"
    videos = [str(await objectstore.ensure_local(v.url)) for v in ordered]
    await asyncio.to_thread(
        _mix,
        videos,
        str(await objectstore.ensure_local(nar_local)),
        str(await objectstore.ensure_local(mus_local)) if mus_local else None,
        str(out),
        (nar.get("duration_ms") or 0) / 1000,
    )
    film_url = await objectstore.upload(out, memory_id, "Anı filmi arşivi") or store.media_url(out)
    async with store.mutate(memory_id) as mm:
        mm.film.url = film_url
        mm.film.narration_url = nar_local
        mm.film.music_url = mus_local
