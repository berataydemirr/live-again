"""Girdileri anı parçalarına çevirir. Her tür önce yerelde temizlenir.

metin  -> maskele
foto   -> EXIF sil, yüz bulanıkla -> görsel okuma (dönem ipuçları)
ses    -> (onay varsa) meta veri sil -> yazıya dök -> maskele
video  -> kareleri ve sesi yerelde ayır -> kareler foto gibi, ses ses gibi; video dışarı gitmez
"""

import asyncio
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import NAMESPACE_URL, uuid5

from app.core import objectstore, store
from app.integrations.fal import client
from app.integrations.fal.registry import STT, estimate
from app.pipeline import image_input, interview, local_whisper
from app.pipeline.llm import look
from app.privacy import media
from app.privacy.text import redact
from app.schemas.models import (
    AudioMode,
    InterviewSegment,
    Memory,
    MemoryCard,
    MemoryInput,
    Person,
    Speaker,
)

VISION_SYSTEM = (
    "Bir ailenin anı albümüne yardım eden asistansın. Fotoğraflardan sadece dönem ve ortam ipuçlarını çıkarırsın. "
    "Yüzleri tanımlamaya, kişinin kim olduğunu söylemeye çalışmazsın."
)
VISION_PROMPT = (
    "Bu görüntü(ler) bir ailenin eski fotoğrafı ya da video karesi. Kısa Türkçe paragrafla yaz: "
    "tahmini dönem (on yıl), mekân türü, mevsim, ışık, renkler, giysiler, saç modelleri, eşyalar, "
    "araçlar, mimari. Yüzler bulanık olabilir, yorum yapma. Yazı ya da isim görürsen yazma."
)


class ConsentError(Exception):
    pass


def _merge_tokens(mem_tokens: dict[str, str], new: dict[str, str]) -> None:
    for k, v in new.items():
        mem_tokens.setdefault(k, v)


async def add_text(memory_id: str, text: str, person: Person | None) -> MemoryInput:
    r = redact(text, person)
    item = MemoryInput(
        id=store.new_id(), kind="text", redacted_text=r.text, local_text=text, findings=r.findings
    )
    async with store.mutate(memory_id) as m:
        m.inputs.append(item)
        _merge_tokens(m.tokens, r.tokens)
    return item


async def _describe_images(memory_id: str, paths: list[Path], person: Person | None) -> str:
    urls = [await client.upload(p) for p in paths]
    out = await look(
        memory_id,
        urls,
        VISION_PROMPT,
        VISION_SYSTEM,
        "Fotoğraftan dönem ipuçları",
        person,
        [p.name for p in paths],
    )
    return redact(out, person).text


async def _transcribe(memory_id: str, audio: Path, person: Person | None, mode: AudioMode) -> str:
    if mode == "local":
        raw = await asyncio.to_thread(local_whisper.transcribe, audio)
    else:
        current = store.get_person(person.id) if person else None
        if not (current and current.consent.audio):
            raise ConsentError("Ses gönderimi için onay gerekli.")
        url = await client.upload(audio)
        res = await client.call(
            memory_id,
            STT,
            {"audio_url": url, "language": "tr", "task": "transcribe"},
            "Ses kaydını yazıya dökme (onaylı)",
            estimate("stt"),
            current,
            [audio.name],
        )
        raw = res.get("text", "").strip()
    if not raw:
        raise ValueError("Kayıtta konuşma algılanmadı.")
    return raw


async def add_file(
    memory_id: str,
    kind: str,
    filename: str,
    data: bytes,
    person: Person | None,
    audio_mode: AudioMode = "auto",
    speaker: Speaker = "narrator",
    caption: str = "",
    *,
    input_id: str | None = None,
) -> MemoryInput:
    if kind == "image":
        return await image_input.ingest_image(memory_id, filename, data, person, caption=caption)

    if kind == "audio" and (not person or (audio_mode != "local" and not person.consent.audio)):
        raise ConsentError("Yerel dökümü seçin veya ses gönderimine onay verin.")

    d = store.media_dir(memory_id)
    d.mkdir(parents=True, exist_ok=True)
    iid = input_id or store.new_id()
    src = d / f"girdi_{iid}{Path(filename).suffix.lower() or '.bin'}"
    if kind != "audio":
        src.write_bytes(data)
    blur = not (person and person.consent.likeness)
    item = MemoryInput(id=iid, kind=kind, file=store.media_url(src))  # type: ignore[arg-type]
    notes: list[str] = []
    local: list[str] = []

    if kind == "audio":
        with TemporaryDirectory() as tmp:
            original = Path(tmp) / "girdi"
            original.write_bytes(data)
            clean = Path(tmp) / "konusma.wav"
            if not await asyncio.to_thread(media.clean_audio, original, clean):
                raise ValueError("Ses okunamadı")
            started = time.monotonic()
            transcripts = []
            for start, end, part in interview.split_audio(clean):
                try:
                    words = await _transcribe(memory_id, part, person, audio_mode)
                except ValueError as exc:
                    if str(exc) == "Kayıtta konuşma algılanmadı." and part != clean:
                        continue
                    raise
                transcripts.append(words)
                item.segments.append(
                    InterviewSegment(start=start, end=end, text=redact(words, person).text)
                )
            if not transcripts:
                raise ValueError("Kayıtta konuşma algılanmadı.")
            raw = "\n".join(transcripts)
            if len(item.segments) > 1 and speaker == "narrator":
                try:
                    item.candidates = await interview.candidates(memory_id, item.segments, person)
                except Exception:
                    # Aday çıkarma isteğe bağlı; döküm yine kaydedilir
                    notes.append("Anı adayları çıkarılamadı")
            item.processing_seconds = time.monotonic() - started
        src.write_bytes(data)
        item.speaker = speaker
        notes.append("Gürültü azaltıldı ve ses seviyesi dengelendi")
        notes.append("Yerel Whisper" if audio_mode == "local" else "Wizper")
        local.append(raw)

    elif kind == "video":
        frames = media.extract_frames(src, d, 3)
        if not frames:
            src.unlink(missing_ok=True)
            raise ValueError("Video okunamadı veya geçerli kare bulunamadı.")
        safe_frames = []
        faces = 0
        first_url = ""
        for f in frames:
            s = f.with_name("temiz_" + f.name)
            faces += media.sanitize_image(f, s, blur_faces=blur)
            safe_frames.append(s)
            u = await objectstore.upload(s, memory_id, "Temizlenmiş video karesi arşivi")
            if not first_url:
                first_url = u or store.media_url(s)
        if safe_frames:
            item.safe_file = first_url
            desc = await _describe_images(memory_id, safe_frames, person)
            local.append("Video kareleri: " + desc)
        notes.append(f"Video dışarı gönderilmedi; {len(safe_frames)} kare, {faces} yüz bulanık")
        local_ok = audio_mode == "local" and local_whisper.available()
        if person and (person.consent.audio or local_ok):
            # Yerel döküm kuruluysa ve seçildiyse yerel, değilse (onaylı) bulut
            audio_mode = "local" if local_ok else "auto"
            clean = d / f"temiz_{iid}.wav"
            if await asyncio.to_thread(media.clean_audio, src, clean):
                try:
                    raw = await _transcribe(memory_id, clean, person, audio_mode)
                    local.append("Videodaki konuşma: " + raw)
                except (ValueError, ConsentError):
                    notes.append("Videoda konuşma algılanmadı")
        else:
            notes.append("Ses onayı yok, videodaki konuşma işlenmedi")

    # Jetonlar ham metinden çıkar ki arayüz gerçek isimleri yerelde geri açabilsin
    r = redact("\n".join(local), person)
    item.redacted_text = r.text
    item.local_text = "\n".join(local)
    item.findings = r.findings
    item.note = "; ".join(notes)
    async with store.mutate(memory_id) as m:
        for index, candidate in enumerate(item.candidates):
            child_id = uuid5(NAMESPACE_URL, f"{memory_id}/{iid}/{index}").hex
            candidate.memory_id = child_id
            if not store.get_memory(child_id):
                store.save_memory(
                    Memory(
                        id=child_id,
                        person_id=m.person_id,
                        created_at=store.now(),
                        title=candidate.title,
                        inputs=[
                            MemoryInput(
                                id=store.new_id(),
                                kind="text",
                                local_text=candidate.summary,
                                redacted_text=candidate.summary,
                            )
                        ],
                        card=MemoryCard(title=candidate.title, scene=candidate.summary),
                    )
                )
        m.inputs.append(item)
        _merge_tokens(m.tokens, r.tokens)
    return item
