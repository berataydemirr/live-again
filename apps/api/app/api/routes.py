import asyncio
import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import StreamingResponse

from app.core import objectstore, store
from app.core.config import get_settings
from app.core.security import media_token
from app.integrations.fal.registry import ALL
from app.pipeline import (
    ambient,
    film,
    image_input,
    ingest,
    jobs,
    local_whisper,
    memory,
    prompt_strength,
    speech,
    tree,
    video,
    visuals,
    voice_interview,
)
from app.pipeline.dream import BLUR_LABELS
from app.pipeline.prompts import STYLE_LABELS
from app.privacy.text import redact, restore
from app.schemas.models import (
    AmbientRequest,
    AnimateRequest,
    AudioMode,
    Config,
    DirectVideoRequest,
    DraftRequest,
    ImageRole,
    InterviewReplyResponse,
    Memory,
    MemoryCreate,
    MemoryInput,
    MemoryTreeResponse,
    ModelInfo,
    Person,
    PersonIn,
    PromptAnswerRequest,
    PromptStrengthResponse,
    RedactPreview,
    RefineRequest,
    SelectRequest,
    Speaker,
    TextInput,
    VoiceClip,
)

router = APIRouter(prefix="/api")


def _memory(mid: str) -> Memory:
    m = store.get_memory(mid)
    if m is None:
        raise HTTPException(404, "Anı bulunamadı")
    return m


async def _start(mid: str, name: str, fn) -> Memory:  # noqa: ANN001
    try:
        await jobs.start(mid, name, fn)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    return _memory(mid)


@router.get("/session")
def session() -> dict[str, str]:
    """Anahtar doğruysa (ara katman denetler) medya bağlantıları için okuma jetonunu döner."""
    s = get_settings()
    return {"media_token": media_token(s.access_key) if s.access_key else ""}


@router.get("/config")
def config() -> Config:
    return Config(
        styles=STYLE_LABELS,
        blur_levels=BLUR_LABELS,
        models=[ModelInfo(role=m.role, endpoint=m.endpoint, why=m.why, price=m.price) for m in ALL],
    )


# ---------- kişi kasası ----------


@router.get("/persons")
def persons() -> list[Person]:
    return store.list_persons()


@router.post("/persons")
def create_person(body: PersonIn) -> Person:
    return store.save_person(Person(id=store.new_id(), **body.model_dump()))


@router.delete("/persons/{pid}")
def delete_person(pid: str) -> dict[str, int]:
    """Kişiyi ve tüm anılarını kalıcı olarak siler (geri alınamaz)."""
    if store.get_person(pid) is None:
        raise HTTPException(404, "Kişi bulunamadı")
    if any(j.status == "running" for m in store.list_memories(pid) for j in m.jobs.values()):
        raise HTTPException(409, "Devam eden bir işlem var; bitince tekrar deneyin.")
    return {"deleted_memories": store.delete_person(pid)}


@router.delete("/memories/{mid}")
def delete_memory(mid: str) -> dict[str, bool]:
    """Anıyı, medyasını ve yedeğini kalıcı olarak siler (geri alınamaz)."""
    m = _memory(mid)
    if any(j.status == "running" for j in m.jobs.values()):
        raise HTTPException(409, "Devam eden bir işlem var; bitince tekrar deneyin.")
    return {"deleted": store.delete_memory(mid)}


@router.put("/persons/{pid}")
def update_person(pid: str, body: PersonIn) -> Person:
    if store.get_person(pid) is None:
        raise HTTPException(404, "Kişi bulunamadı")
    return store.save_person(Person(id=pid, **body.model_dump()))


@router.post("/persons/{pid}/redact-preview")
def redact_preview(pid: str, body: TextInput) -> RedactPreview:
    """Hiçbir şey göndermeden, metnin dışarıya nasıl gideceğini gösterir."""
    r = redact(body.text, store.get_person(pid))
    return RedactPreview(
        redacted_text=r.text, local_text=restore(r.text, r.tokens), findings=r.findings
    )


# ---------- anılar ----------


@router.get("/memories")
def memories(person_id: str | None = None) -> list[Memory]:
    return store.list_memories(person_id)


@router.post("/memories")
def create_memory(body: MemoryCreate) -> Memory:
    if store.get_person(body.person_id) is None:
        raise HTTPException(404, "Kişi bulunamadı")
    return store.save_memory(
        Memory(
            id=store.new_id(), person_id=body.person_id, title=body.title, created_at=store.now()
        )
    )


@router.get("/memories/{mid}")
def get_memory(mid: str) -> Memory:
    return _memory(mid)


@router.post("/memories/{mid}/inputs/text")
async def add_text(mid: str, body: TextInput) -> MemoryInput:
    m = _memory(mid)
    return await ingest.add_text(mid, body.text, store.get_person(m.person_id))


@router.post("/memories/{mid}/inputs/file")
async def add_file(
    mid: str,
    kind: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    audio_mode: Annotated[AudioMode, Form()] = "auto",
    speaker: Annotated[Speaker, Form()] = "narrator",
    caption: Annotated[str, Form()] = "",
) -> Memory:
    m = _memory(mid)
    if kind not in ("image", "audio", "video"):
        raise HTTPException(400, "kind: image, audio ya da video")
    person = store.get_person(m.person_id)
    if kind == "audio" and (not person or (audio_mode != "local" and not person.consent.audio)):
        raise HTTPException(403, "Yerel dökümü seçin veya kişi kartında ses gönderimine onay verin")
    if kind == "audio" and audio_mode == "local" and not local_whisper.available():
        raise HTTPException(
            400,
            "Bu sunucuda yerel döküm kurulu değil. Kişi kartında ses gönderimine onay verip bulut dökümünü kullanın.",
        )
    limit = AUDIO_LIMIT if kind == "audio" else get_settings().max_video_mb * 1024 * 1024
    if kind == "image":
        limit = image_input.MAX_IMAGE_BYTES
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"Dosya sınırı {limit // (1024 * 1024)} MB.")
    name = file.filename or "girdi"
    if kind == "image":
        try:
            image_input.validate_image_bytes(data, name)
        except image_input.ImageValidationError as exc:
            raise HTTPException(exc.status_code, str(exc)) from exc
    return await _start(
        mid,
        "girdi",
        lambda: ingest.add_file(mid, kind, name, data, person, audio_mode, speaker, caption),
    )


AUDIO_LIMIT = 128 * 1024 * 1024
CHUNK_SIZE = 2 * 1024 * 1024


def _upload_path(mid: str, upload: UUID) -> Path:
    _memory(mid)
    directory = get_settings().data_dir / "audio-uploads" / mid
    directory.mkdir(parents=True, exist_ok=True)
    return directory / upload.hex


@router.get("/memories/{mid}/uploads/{upload}")
def upload_offset(mid: str, upload: UUID) -> int:
    existing = next((i for i in _memory(mid).inputs if i.id == upload.hex), None)
    if existing and existing.file:
        existing_path = store.media_path(existing.file)
        return existing_path.stat().st_size if existing_path.exists() else 0
    path = _upload_path(mid, upload)
    return path.stat().st_size if path.exists() else 0


@router.post("/memories/{mid}/uploads/{upload}")
async def upload_chunk(
    mid: str, upload: UUID, offset: int, file: Annotated[UploadFile, File()]
) -> int:
    path = _upload_path(mid, upload)
    data = await file.read(CHUNK_SIZE + 1)
    if not data or len(data) > CHUNK_SIZE or offset + len(data) > AUDIO_LIMIT:
        raise HTTPException(413, "Parça sınırı 2 MB, kayıt sınırı 128 MB.")
    # Tek süreçli yerel API: boyut kontrolü ile yazma arasında await yok.
    with path.open("ab") as stream:
        if stream.tell() != offset:
            raise HTTPException(409, "Yükleme konumu değişti. Tekrar deneyin.")
        stream.write(data)
        return stream.tell()


@router.post("/memories/{mid}/uploads/{upload}/finish")
async def finish_upload(
    mid: str, upload: UUID, digest: str, speaker: Speaker, audio_mode: AudioMode
) -> Memory:
    m = _memory(mid)
    if any(item.id == upload.hex for item in m.inputs):
        return m
    person = store.get_person(m.person_id)
    if not person or (audio_mode != "local" and not person.consent.audio):
        raise HTTPException(403, "Ses gönderimi için onay gerekli.")
    path = _upload_path(mid, upload)
    if not path.is_file():
        raise HTTPException(404, "Yüklenen kayıt bulunamadı.")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise HTTPException(409, "Dosya özeti uyuşmuyor.")
    if audio_mode == "local" and not local_whisper.available():
        raise HTTPException(
            400,
            "Bu sunucuda yerel döküm kurulu değil. Kişi kartında ses gönderimine onay verip bulut dökümünü kullanın.",
        )

    async def process() -> None:
        await ingest.add_file(
            mid, "audio", "kayit.audio", data, person, audio_mode, speaker, input_id=upload.hex
        )
        path.unlink(missing_ok=True)

    return await _start(mid, "girdi", process)


@router.post("/memories/{mid}/inputs/images")
async def add_images(
    mid: str,
    files: Annotated[list[UploadFile], File()],
    captions: Annotated[list[str] | None, Form()] = None,
    caption: Annotated[str, Form()] = "",
    image_role: Annotated[ImageRole, Form()] = "atmosphere",
) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    payloads = [
        (f.filename or f"foto_{idx + 1}.jpg", await f.read(image_input.MAX_IMAGE_BYTES + 1))
        for idx, f in enumerate(files)
    ]
    if len(files) > image_input.MAX_IMAGE_BATCH * 2:  # doğrulama zaten sınırlar; okumadan kes
        raise HTTPException(413, "Çok fazla dosya.")
    try:
        resolved_captions = image_input.resolve_batch_captions(payloads, captions, caption)
        image_input.validate_image_batch(payloads, resolved_captions)
    except image_input.ImageValidationError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    return await _start(
        mid,
        "girdi",
        lambda: image_input.ingest_images(
            mid, payloads, person, captions=resolved_captions, image_role=image_role
        ),
    )


@router.delete("/memories/{mid}/inputs/{input_id}")
async def delete_input(mid: str, input_id: str) -> Memory:
    _memory(mid)
    try:
        return await image_input.delete_input(mid, input_id)
    except KeyError as exc:
        raise HTTPException(404, "Girdi bulunamadı") from exc


@router.post("/memories/{mid}/card")
async def build_card(mid: str) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)

    async def run() -> None:
        await memory.build_card(mid, person)
        try:
            await memory.research(mid, person)
        except Exception:
            pass

    return await _start(mid, "kart", run)


@router.get("/memories/{mid}/prompt-strength", response_model=PromptStrengthResponse)
def get_prompt_strength(mid: str) -> PromptStrengthResponse:
    m = _memory(mid)
    if m.card is None:
        raise HTTPException(409, "Önce anı kartını oluşturun")
    return prompt_strength.evaluate(m, store.get_person(m.person_id))


@router.post("/memories/{mid}/prompt-strength/answer", response_model=PromptStrengthResponse)
async def answer_prompt_strength(mid: str, body: PromptAnswerRequest) -> PromptStrengthResponse:
    m = _memory(mid)
    if m.card is None:
        raise HTTPException(409, "Önce anı kartını oluşturun")
    try:
        return await prompt_strength.apply_answer(
            mid, body.question_key, body.option_id, store.get_person(m.person_id)
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/memories/{mid}/drafts")
async def drafts(mid: str, body: DraftRequest) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    return await _start(
        mid,
        "taslak",
        lambda: visuals.drafts(
            mid,
            body.moment,
            body.style,
            body.count,
            person,
            blur_level=body.blur_level,
            ref_input_ids=body.ref_input_ids,
            auto_research=True,
        ),
    )


@router.get("/memories/{mid}/tree")
def get_memory_tree(
    mid: str,
    moment: Annotated[int | None, Query(ge=0)] = None,
) -> MemoryTreeResponse:
    return tree.build_memory_tree(_memory(mid), moment=moment)


@router.post("/memories/{mid}/refine")
async def refine(mid: str, body: RefineRequest) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    try:
        target = tree.resolve_target_image(m, body.image_id, body.moment)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return await _start(
        mid,
        "duzeltme",
        lambda: visuals.refine(
            mid,
            target.id,
            body.feedback,
            person,
            blur_level=body.blur_level,
            mode=body.mode,
            count=body.count,
            ref_input_ids=body.ref_input_ids,
            moment=body.moment,
        ),
    )


@router.post("/memories/{mid}/select/{moment}")
async def select(mid: str, moment: int, body: SelectRequest) -> Memory:
    if moment < 0:
        raise HTTPException(422, "An indeksi negatif olamaz")
    try:
        async with store.mutate(mid) as m:
            tree.validate_selection(m, moment, body.image_id)
            m.selected[moment] = body.image_id
    except KeyError as exc:
        raise HTTPException(404, "Anı veya görsel bulunamadı") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return _memory(mid)


@router.post("/memories/{mid}/animate")
async def animate(mid: str, body: AnimateRequest) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    try:
        target = tree.resolve_target_image(m, body.image_id, body.moment)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return await _start(
        mid,
        "video",
        lambda: video.animate_from_tree(
            mid,
            target.id,
            person,
            moment=body.moment,
            motion_hint=body.motion_hint,
            blur_level=body.blur_level,
            with_ambient=body.with_ambient,
            duration_mode="short",
        ),
    )


@router.post("/memories/{mid}/videos/direct")
async def generate_direct_video(mid: str, body: DirectVideoRequest) -> Memory:
    m = _memory(mid)
    if m.card is None and not m.inputs:
        raise HTTPException(400, "Önce en az bir girdi ekleyin")
    person = store.get_person(m.person_id)
    return await _start(
        mid,
        "video",
        lambda: video.generate_direct_video(
            mid,
            person,
            moment=body.moment,
            style=body.style,
            blur_level=body.blur_level,
            motion_hint=body.motion_hint,
            ref_input_ids=body.ref_input_ids,
            with_ambient=body.with_ambient,
            duration_mode="short",
        ),
    )


@router.post("/memories/{mid}/film")
async def make_film(mid: str, music: bool = True) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    return await _start(mid, "film", lambda: film.make_film(mid, person, music))


@router.post("/memories/{mid}/speech")
async def card_speech(
    mid: str, question_index: Annotated[int | None, Query(ge=0)] = None
) -> VoiceClip:
    """Anlatımı veya sıfırdan numaralanan bir takip sorusunu seslendirir."""
    m = _memory(mid)
    if m.card is None:
        raise HTTPException(409, "Önce anı kartını oluşturun")
    person = store.get_person(m.person_id)
    if person is None:
        raise HTTPException(409, "Seslendirme için kişi kartı gerekli")
    text, purpose = m.card.narration, "Anlatıcı sesi"
    if question_index is not None:
        if question_index >= len(m.card.follow_up_questions):
            raise HTTPException(404, "Takip sorusu bulunamadı")
        text, purpose = m.card.follow_up_questions[question_index], "Takip sorusu"
    if not text.strip():
        raise HTTPException(422, "Seslendirilecek metin boş")
    try:
        return await speech.synthesize(mid, text, person, purpose)
    except Exception as exc:
        raise HTTPException(502, "Ses hazırlanamadı. Yeniden deneyin.") from exc


def _stream_s3_body(body: object) -> Iterator[bytes]:
    try:
        iter_fn = getattr(body, "iter_chunks", None)
        if callable(iter_fn):
            yield from iter_fn(64 * 1024)  # type: ignore[misc]
    finally:
        close_fn = getattr(body, "close", None)
        if callable(close_fn):
            close_fn()


@router.get("/r2/{key:path}")
@router.head("/r2/{key:path}", include_in_schema=False)
async def r2_media(key: str, request: Request) -> Response:
    """R2'deki medyayı API alan adı üzerinden sunar (*.r2.dev engellenen ağlar için)."""
    byte_range = request.headers.get("range")
    try:
        body, content_type, length, content_range = await asyncio.to_thread(
            objectstore.open_object, key, byte_range
        )
    except FileNotFoundError as e:
        raise HTTPException(404, "Medya bulunamadı") from e
    headers = {"Cache-Control": "public, max-age=86400", "Accept-Ranges": "bytes"}
    if length is not None:
        headers["Content-Length"] = str(length)
    if content_range:
        headers["Content-Range"] = content_range
    status = 206 if content_range else 200
    if request.method == "HEAD":
        close_fn = getattr(body, "close", None)
        if callable(close_fn):
            close_fn()
        return Response(status_code=status, media_type=content_type, headers=headers)
    return StreamingResponse(
        _stream_s3_body(body),
        status_code=status,
        media_type=content_type,
        headers=headers,
    )


@router.post("/memories/{mid}/ambient")
async def make_ambient(mid: str, body: AmbientRequest) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    return await _start(
        mid,
        "ortam_sesi",
        lambda: ambient.generate_ambient(
            mid, person, narration=body.narration, duration=body.duration, muffled=body.muffled
        ),
    )


async def _read_interview_audio(audio: UploadFile | None) -> tuple[bytes | None, str]:
    if audio is None:
        return None, ""
    audio_bytes = await audio.read(voice_interview.MAX_SHORT_AUDIO_BYTES + 1)
    if len(audio_bytes) > voice_interview.MAX_SHORT_AUDIO_BYTES:
        raise HTTPException(413, "Ses kaydı en fazla 25 MB olabilir.")
    return audio_bytes, audio.filename or ""


@router.post("/memories/{mid}/interview/start")
async def interview_start(
    mid: str,
    text: Annotated[str, Form()] = "",
    audio_mode: Annotated[AudioMode, Form()] = "auto",
    audio: Annotated[UploadFile | None, File()] = None,
) -> InterviewReplyResponse:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    audio_bytes, filename = await _read_interview_audio(audio)
    try:
        return await voice_interview.start_session(
            mid,
            person,
            text=text,
            audio_bytes=audio_bytes,
            filename=filename,
            audio_mode=audio_mode,
        )
    except ingest.ConsentError as exc:
        raise HTTPException(403, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, "Anı bulunamadı") from exc


@router.post("/memories/{mid}/interview/reply")
async def interview_reply(
    mid: str,
    text: Annotated[str, Form()] = "",
    verdict_hint: Annotated[Literal["auto", "yes", "no", "force_retry", "done"], Form()] = "auto",
    audio_mode: Annotated[AudioMode, Form()] = "auto",
    audio: Annotated[UploadFile | None, File()] = None,
) -> InterviewReplyResponse:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    audio_bytes, filename = await _read_interview_audio(audio)
    try:
        return await voice_interview.handle_reply(
            mid,
            person,
            text=text,
            audio_bytes=audio_bytes,
            filename=filename,
            verdict_hint=verdict_hint,
            audio_mode=audio_mode,
        )
    except ingest.ConsentError as exc:
        raise HTTPException(403, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, "Anı bulunamadı") from exc
    except ValueError as exc:
        status = 422 if "sınırına" in str(exc) else 400
        raise HTTPException(status, str(exc)) from exc


@router.post("/memories/{mid}/interview/reset")
async def interview_reset(mid: str) -> Memory:
    _memory(mid)
    try:
        return await voice_interview.reset_session(mid)
    except RuntimeError as exc:
        raise HTTPException(409, str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(404, "Anı bulunamadı") from exc
