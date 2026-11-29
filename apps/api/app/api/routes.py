import asyncio
import hashlib
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.responses import StreamingResponse

from app.core import objectstore, store
from app.core.auth import CurrentUser, UserDoc
from app.core.config import get_settings
from app.integrations.fal.registry import ALL
from app.pipeline import (
    ambient,
    film,
    image_input,
    ingest,
    jobs,
    memory,
    prompt_strength,
    speech,
    tree,
    video,
    visuals,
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


def _person(pid: str, user: UserDoc) -> Person:
    p = store.get_person(pid)
    if p is None or p.owner_id != str(user.id):
        raise HTTPException(404, "Kişi bulunamadı")
    return p


def _memory(mid: str, user: UserDoc) -> Memory:
    m = store.get_memory(mid)
    if m is None or m.owner_id != str(user.id):
        raise HTTPException(404, "Anı bulunamadı")
    return m


async def _start(mid: str, name: str, fn, user: UserDoc) -> Memory:  # noqa: ANN001
    try:
        await jobs.start(mid, name, fn)
    except RuntimeError as e:
        raise HTTPException(409, str(e)) from e
    return _memory(mid, user)


@router.get("/config")
def config() -> Config:
    return Config(
        styles=STYLE_LABELS,
        blur_levels=BLUR_LABELS,
        models=[ModelInfo(role=m.role, endpoint=m.endpoint, why=m.why, price=m.price) for m in ALL],
    )


# ---------- kişi kasası ----------


@router.get("/persons")
def persons(user: CurrentUser) -> list[Person]:
    return store.list_persons(owner_id=str(user.id))


@router.post("/persons")
def create_person(body: PersonIn, user: CurrentUser) -> Person:
    return store.save_person(Person(id=store.new_id(), owner_id=str(user.id), **body.model_dump()))


@router.put("/persons/{pid}")
def update_person(pid: str, body: PersonIn, user: CurrentUser) -> Person:
    _person(pid, user)
    return store.save_person(Person(id=pid, owner_id=str(user.id), **body.model_dump()))


@router.post("/persons/{pid}/redact-preview")
def redact_preview(pid: str, body: TextInput, user: CurrentUser) -> RedactPreview:
    """Hiçbir şey göndermeden, metnin dışarıya nasıl gideceğini gösterir."""
    r = redact(body.text, _person(pid, user))
    return RedactPreview(
        redacted_text=r.text, local_text=restore(r.text, r.tokens), findings=r.findings
    )


# ---------- anılar ----------


@router.get("/memories")
def memories(user: CurrentUser, person_id: str | None = None) -> list[Memory]:
    return store.list_memories(person_id, owner_id=str(user.id))


@router.post("/memories")
def create_memory(body: MemoryCreate, user: CurrentUser) -> Memory:
    _person(body.person_id, user)
    return store.save_memory(
        Memory(
            id=store.new_id(),
            person_id=body.person_id,
            owner_id=str(user.id),
            title=body.title,
            created_at=store.now(),
        )
    )


@router.get("/memories/{mid}")
def get_memory(mid: str, user: CurrentUser) -> Memory:
    return _memory(mid, user)


@router.post("/memories/{mid}/inputs/text")
async def add_text(mid: str, body: TextInput, user: CurrentUser) -> MemoryInput:
    m = _memory(mid, user)
    return await ingest.add_text(mid, body.text, store.get_person(m.person_id))


@router.post("/memories/{mid}/inputs/file")
async def add_file(
    mid: str,
    kind: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
    user: CurrentUser,
    audio_mode: Annotated[AudioMode, Form()] = "auto",
    speaker: Annotated[Speaker, Form()] = "narrator",
    caption: Annotated[str, Form()] = "",
) -> Memory:
    m = _memory(mid, user)
    if kind not in ("image", "audio", "video"):
        raise HTTPException(400, "kind: image, audio ya da video")
    person = store.get_person(m.person_id)
    if kind == "audio" and (not person or (audio_mode != "local" and not person.consent.audio)):
        raise HTTPException(403, "Yerel dökümü seçin veya kişi kartında ses gönderimine onay verin")
    data = await file.read(AUDIO_LIMIT + 1) if kind == "audio" else await file.read()
    if kind == "audio" and len(data) > AUDIO_LIMIT:
        raise HTTPException(413, "Kayıt sınırı 128 MB.")
    name = file.filename or "girdi"
    if kind == "image":
        try:
            image_input.validate_image_bytes(data, name)
            image_input.validate_image_caption(caption, name)
        except image_input.ImageValidationError as exc:
            raise HTTPException(exc.status_code, str(exc)) from exc
    return await _start(
        mid,
        "girdi",
        lambda: ingest.add_file(mid, kind, name, data, person, audio_mode, speaker, caption),
        user,
    )


AUDIO_LIMIT = 128 * 1024 * 1024
CHUNK_SIZE = 2 * 1024 * 1024


def _upload_path(mid: str, upload: UUID, user: UserDoc) -> Path:
    _memory(mid, user)
    directory = get_settings().data_dir / "audio-uploads" / mid
    directory.mkdir(parents=True, exist_ok=True)
    return directory / upload.hex


@router.get("/memories/{mid}/uploads/{upload}")
def upload_offset(mid: str, upload: UUID, user: CurrentUser) -> int:
    existing = next((i for i in _memory(mid, user).inputs if i.id == upload.hex), None)
    if existing and existing.file:
        existing_path = store.media_path(existing.file)
        return existing_path.stat().st_size if existing_path.exists() else 0
    path = _upload_path(mid, upload, user)
    return path.stat().st_size if path.exists() else 0


@router.post("/memories/{mid}/uploads/{upload}")
async def upload_chunk(
    mid: str, upload: UUID, offset: int, file: Annotated[UploadFile, File()], user: CurrentUser
) -> int:
    path = _upload_path(mid, upload, user)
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
    mid: str,
    upload: UUID,
    digest: str,
    speaker: Speaker,
    audio_mode: AudioMode,
    user: CurrentUser,
) -> Memory:
    m = _memory(mid, user)
    if any(item.id == upload.hex for item in m.inputs):
        return m
    person = store.get_person(m.person_id)
    if not person or (audio_mode != "local" and not person.consent.audio):
        raise HTTPException(403, "Ses gönderimi için onay gerekli.")
    path = _upload_path(mid, upload, user)
    if not path.is_file():
        raise HTTPException(404, "Yüklenen kayıt bulunamadı.")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise HTTPException(409, "Dosya özeti uyuşmuyor.")

    async def process() -> None:
        await ingest.add_file(
            mid, "audio", "kayit.audio", data, person, audio_mode, speaker, input_id=upload.hex
        )
        path.unlink(missing_ok=True)

    return await _start(mid, "girdi", process, user)


@router.post("/memories/{mid}/inputs/images")
async def add_images(
    mid: str,
    files: Annotated[list[UploadFile], File()],
    user: CurrentUser,
    captions: Annotated[list[str] | None, Form()] = None,
    caption: Annotated[str, Form()] = "",
    image_role: Annotated[ImageRole, Form()] = "atmosphere",
) -> Memory:
    m = _memory(mid, user)
    person = store.get_person(m.person_id)
    payloads = [
        (f.filename or f"foto_{idx + 1}.jpg", await f.read()) for idx, f in enumerate(files)
    ]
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
        user,
    )


@router.delete("/memories/{mid}/inputs/{input_id}")
async def delete_input(mid: str, input_id: str, user: CurrentUser) -> Memory:
    _memory(mid, user)
    try:
        return await image_input.delete_input(mid, input_id)
    except KeyError as exc:
        raise HTTPException(404, "Girdi bulunamadı") from exc


@router.post("/memories/{mid}/card")
async def build_card(mid: str, user: CurrentUser) -> Memory:
    m = _memory(mid, user)
    person = store.get_person(m.person_id)

    async def run() -> None:
        await memory.build_card(mid, person)
        try:
            await memory.research(mid, person)
        except Exception:
            pass

    return await _start(mid, "kart", run, user)


@router.get("/memories/{mid}/prompt-strength", response_model=PromptStrengthResponse)
def get_prompt_strength(mid: str, user: CurrentUser) -> PromptStrengthResponse:
    m = _memory(mid, user)
    if m.card is None:
        raise HTTPException(409, "Önce anı kartını oluşturun")
    return prompt_strength.evaluate(m, store.get_person(m.person_id))


@router.post("/memories/{mid}/prompt-strength/answer", response_model=PromptStrengthResponse)
async def answer_prompt_strength(
    mid: str, body: PromptAnswerRequest, user: CurrentUser
) -> PromptStrengthResponse:
    m = _memory(mid, user)
    if m.card is None:
        raise HTTPException(409, "Önce anı kartını oluşturun")
    try:
        return await prompt_strength.apply_answer(
            mid, body.question_key, body.option_id, store.get_person(m.person_id)
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/memories/{mid}/drafts")
async def drafts(mid: str, body: DraftRequest, user: CurrentUser) -> Memory:
    m = _memory(mid, user)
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
        user,
    )


@router.get("/memories/{mid}/tree")
def get_memory_tree(
    mid: str,
    user: CurrentUser,
    moment: Annotated[int | None, Query(ge=0)] = None,
) -> MemoryTreeResponse:
    return tree.build_memory_tree(_memory(mid, user), moment=moment)


@router.post("/memories/{mid}/refine")
async def refine(mid: str, body: RefineRequest, user: CurrentUser) -> Memory:
    m = _memory(mid, user)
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
        user,
    )


@router.post("/memories/{mid}/select/{moment}")
async def select(mid: str, moment: int, body: SelectRequest, user: CurrentUser) -> Memory:
    _memory(mid, user)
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
    return _memory(mid, user)


@router.post("/memories/{mid}/animate")
async def animate(mid: str, body: AnimateRequest, user: CurrentUser) -> Memory:
    m = _memory(mid, user)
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
        user,
    )


@router.post("/memories/{mid}/videos/direct")
async def generate_direct_video(mid: str, body: DirectVideoRequest, user: CurrentUser) -> Memory:
    m = _memory(mid, user)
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
        user,
    )


@router.post("/memories/{mid}/film")
async def make_film(mid: str, user: CurrentUser, music: bool = True) -> Memory:
    m = _memory(mid, user)
    person = store.get_person(m.person_id)
    return await _start(mid, "film", lambda: film.make_film(mid, person, music), user)


@router.post("/memories/{mid}/speech")
async def card_speech(
    mid: str, user: CurrentUser, question_index: Annotated[int | None, Query(ge=0)] = None
) -> VoiceClip:
    """Anlatımı veya sıfırdan numaralanan bir takip sorusunu seslendirir."""
    m = _memory(mid, user)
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
    if not key.startswith("media/") or ".." in key.split("/"):
        raise HTTPException(404, "Medya bulunamadı")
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
async def make_ambient(mid: str, body: AmbientRequest, user: CurrentUser) -> Memory:
    m = _memory(mid, user)
    person = store.get_person(m.person_id)
    return await _start(
        mid,
        "ortam_sesi",
        lambda: ambient.generate_ambient(
            mid, person, narration=body.narration, duration=body.duration, muffled=body.muffled
        ),
        user,
    )
