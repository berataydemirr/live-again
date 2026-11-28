import asyncio
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse

from app.core import objectstore, store
from app.integrations.fal.registry import ALL
from app.pipeline import ambient, film, ingest, jobs, memory, speech, visuals
from app.pipeline.dream import BLUR_LABELS
from app.pipeline.prompts import STYLE_LABELS
from app.privacy.text import redact, restore
from app.schemas.models import (
    AmbientRequest,
    AudioMode,
    Config,
    DraftRequest,
    Memory,
    MemoryCreate,
    MemoryInput,
    ModelInfo,
    Person,
    PersonIn,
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
) -> Memory:
    m = _memory(mid)
    if kind not in ("image", "audio", "video"):
        raise HTTPException(400, "kind: image, audio ya da video")
    person = store.get_person(m.person_id)
    if kind == "audio" and (not person or (audio_mode != "local" and not person.consent.audio)):
        raise HTTPException(403, "Yerel dökümü seçin veya kişi kartında ses gönderimine onay verin")
    data = await file.read()
    name = file.filename or "girdi"
    return await _start(
        mid, "girdi", lambda: ingest.add_file(mid, kind, name, data, person, audio_mode, speaker)
    )


@router.post("/memories/{mid}/card")
async def build_card(mid: str) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)

    async def run() -> None:
        await memory.build_card(mid, person)
        await memory.research(mid, person)

    return await _start(mid, "kart", run)


@router.post("/memories/{mid}/drafts")
async def drafts(mid: str, body: DraftRequest) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    return await _start(
        mid,
        "taslak",
        lambda: visuals.drafts(
            mid, body.moment, body.style, body.count, person, blur_level=body.blur_level
        ),
    )


@router.post("/memories/{mid}/refine")
async def refine(mid: str, body: RefineRequest) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    return await _start(
        mid,
        "duzeltme",
        lambda: visuals.refine(
            mid,
            body.image_id,
            body.feedback,
            person,
            blur_level=body.blur_level,
            mode=body.mode,
            count=body.count,
        ),
    )


@router.post("/memories/{mid}/select/{moment}")
async def select(mid: str, moment: int, body: SelectRequest) -> Memory:
    async with store.mutate(mid) as m:
        m.selected[moment] = body.image_id
    return _memory(mid)


@router.post("/memories/{mid}/animate")
async def animate(mid: str, body: SelectRequest) -> Memory:
    m = _memory(mid)
    person = store.get_person(m.person_id)
    return await _start(mid, "video", lambda: visuals.animate(mid, body.image_id, person))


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


@router.get("/r2/{key:path}")
async def r2_media(key: str) -> StreamingResponse:
    """R2'deki medyayı API alan adı üzerinden sunar (*.r2.dev engellenen ağlar için)."""
    try:
        body, content_type, length = await asyncio.to_thread(objectstore.open_object, key)
    except FileNotFoundError as e:
        raise HTTPException(404, "Medya bulunamadı") from e
    headers = {"Cache-Control": "public, max-age=86400"}
    if length:
        headers["Content-Length"] = str(length)
    return StreamingResponse(body.iter_chunks(64 * 1024), media_type=content_type, headers=headers)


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
