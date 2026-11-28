"""Fotoğraf girdisi hattı: doğrulama, gizlilik temizliği, görsel ipuçları ve referans çözümü.

Ham yüklemeler (`girdi_*`) yalnız sunucuda kalır. Dışarıya (nesne deposu, görsel okuma ve
düzenleme uçları) yalnız EXIF'i silinmiş ve benzerlik onayı yoksa yüzleri bulanıklaştırılmış
`temiz_*.jpg` kopyalar gider.
"""

from __future__ import annotations

import asyncio
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from app.core import objectstore, store
from app.integrations.fal import client
from app.pipeline.llm import look
from app.privacy import media
from app.privacy.text import redact
from app.schemas.models import ImageMeta, ImageRole, Memory, MemoryInput, Person

MAX_IMAGE_BYTES = 15 * 1024 * 1024  # 15 MB
MAX_IMAGE_BATCH = 6
MAX_REF_IMAGES = 4
ALLOWED_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP", "GIF", "BMP", "TIFF", "MPO"}

IMAGE_VISION_SYSTEM = (
    "Bir ailenin anı albümüne yardım eden asistansın. Fotoğraflardan sadece dönem ve ortam ipuçlarını çıkarırsın. "
    "Yüzleri tanımlamaya, kişinin kim olduğunu söylemeye çalışmazsın."
)

ROLE_VISION_HINTS: dict[ImageRole, str] = {
    "atmosphere": "Genel dönem, ışık, renk paleti, mevsim ve atmosfer ipuçlarına odaklan.",
    "place": "Mekânın mimarisine, sokak/oda dokusuna, zemine, duvarlara ve çevre detaylarına odaklan.",
    "person": "Kişilerin giyim tarzı, kumaş dokusu, saç modeli ve duruş dönem ipuçlarına odaklan; yüzleri tanımlama.",
    "object": "Fotoğraftaki belirgin eşyaların, mobilyaların veya araçların dönemine, malzemesine ve rengine odaklan.",
}

_ROLE_EN: dict[ImageRole, str] = {
    "atmosphere": "period atmosphere, lighting and color palette",
    "place": "architectural setting, textures and environment",
    "person": "period clothing style, fabrics and posture (keep faces soft)",
    "object": "specific objects, materials and period details",
}


class ImageValidationError(ValueError):
    """HTTP durum kodu taşıyan doğrulama hatası."""

    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def validate_image_bytes(data: bytes, filename: str = "image") -> tuple[int, int, str]:
    """Görsel baytlarını doğrular, `(genişlik, yükseklik, biçim)` döner."""
    if not data:
        raise ImageValidationError(f"Boş dosya yüklenemez ({filename}).", status_code=400)
    if len(data) > MAX_IMAGE_BYTES:
        raise ImageValidationError(
            f"Fotoğraf boyutu 15 MB sınırını aşıyor ({filename}).",
            status_code=413,
        )
    try:
        with Image.open(BytesIO(data)) as img:
            fmt = (img.format or "").upper()
            if fmt not in ALLOWED_IMAGE_FORMATS:
                raise ImageValidationError(
                    f"Desteklenmeyen görsel biçimi ({fmt or 'bilinmiyor'}): {filename}.",
                    status_code=415,
                )
            img.verify()
        with Image.open(BytesIO(data)) as img2:
            transposed = ImageOps.exif_transpose(img2)
            transposed.load()
            width, height = transposed.size
            if width <= 0 or height <= 0:
                raise ImageValidationError(
                    f"Geçersiz görsel boyutları ({filename}).", status_code=400
                )
            return width, height, fmt
    except ImageValidationError:
        raise
    except Exception as exc:  # Pillow bozuk PNG'de SyntaxError da atıyor
        raise ImageValidationError(
            f"Görsel dosyası okunamadı ({filename}).", status_code=400
        ) from exc


def validate_image_caption(caption: str, filename: str = "image") -> str:
    """Görsel girdisi için boş olmayan açıklama verildiğini doğrular."""
    clean = caption.strip()
    if not clean:
        raise ImageValidationError(
            f"Her fotoğraf için kısa bir açıklama gerekli ({filename}), ör. 'Arkadaşım Mehmet'.",
            status_code=400,
        )
    return clean


def resolve_batch_captions(
    files: list[tuple[str, bytes]],
    captions: list[str] | None,
    fallback_caption: str = "",
) -> list[str]:
    """Toplu yüklemede dosya başına açıklamaları çözer ve doğrular."""
    if captions is not None and len(captions) > 0:
        if len(captions) != len(files):
            raise ImageValidationError(
                "Her fotoğraf için bir açıklama girilmelidir.",
                status_code=400,
            )
        return [
            validate_image_caption(cap, name)
            for (name, _), cap in zip(files, captions, strict=True)
        ]
    if fallback_caption.strip():
        return [validate_image_caption(fallback_caption, name) for name, _ in files]
    raise ImageValidationError(
        "Her fotoğraf için kısa bir açıklama gerekli (ör. 'Arkadaşım Mehmet').",
        status_code=400,
    )


def validate_image_batch(
    files: list[tuple[str, bytes]],
    captions: list[str] | None = None,
) -> list[tuple[int, int, str]]:
    """Arka plan işi başlamadan `(dosya adı, bayt)` yüklemelerini doğrular."""
    if not files:
        raise ImageValidationError("En az bir fotoğraf seçin.", status_code=400)
    if len(files) > MAX_IMAGE_BATCH:
        raise ImageValidationError(
            f"Tek seferde en fazla {MAX_IMAGE_BATCH} fotoğraf yüklenebilir.",
            status_code=400,
        )
    dims = [validate_image_bytes(data, name) for name, data in files]
    if captions is not None:
        if len(captions) != len(files):
            raise ImageValidationError(
                "Her fotoğraf için bir açıklama girilmelidir.",
                status_code=400,
            )
        for (name, _), cap in zip(files, captions, strict=True):
            validate_image_caption(cap, name)
    return dims


def build_vision_prompt(role: ImageRole, caption_redacted: str = "") -> str:
    """Görsel rolüne ve maskelenmiş açıklamaya göre Türkçe görsel okuma istemi kurar."""
    hint = ROLE_VISION_HINTS.get(role, ROLE_VISION_HINTS["atmosphere"])
    base = (
        "Bu görüntü bir ailenin eski fotoğrafı. Kısa Türkçe paragrafla yaz: "
        "tahmini dönem (on yıl), mekân türü, mevsim, ışık, renkler, giysiler, saç modelleri, eşyalar, "
        "araçlar, mimari. Yüzler bulanık olabilir, yorum yapma. Yazı ya da isim görürsen yazma. "
        f"{hint}"
    )
    if caption_redacted.strip():
        base += f"\nAilenin fotoğraf notu: {caption_redacted.strip()}"
    return base


def _resolve_blur_flag(person: Person | None) -> bool:
    current = store.get_person(person.id) if person else None
    return not (current and current.consent.likeness)


def _merge_tokens(mem_tokens: dict[str, str], new: dict[str, str]) -> None:
    for k, v in new.items():
        mem_tokens.setdefault(k, v)


async def ingest_image(
    memory_id: str,
    filename: str,
    data: bytes,
    person: Person | None,
    *,
    caption: str = "",
    image_role: ImageRole = "atmosphere",
) -> MemoryInput:
    """Tek görseli doğrular, yerelde temizler, görsel modelle okur, maskeler ve kaydeder."""
    validate_image_bytes(data, filename)
    clean_caption = validate_image_caption(caption, filename)

    d = store.media_dir(memory_id)
    d.mkdir(parents=True, exist_ok=True)
    iid = store.new_id()
    ext = Path(filename).suffix.lower() or ".bin"
    src = d / f"girdi_{iid}{ext}"
    safe = d / f"temiz_{iid}.jpg"
    blur = _resolve_blur_flag(person)

    try:
        src.write_bytes(data)
        faces = await asyncio.to_thread(media.sanitize_image, src, safe, blur_faces=blur)
        with Image.open(safe) as sanitized_img:
            width, height = sanitized_img.size

        safe_url = await objectstore.upload(
            safe, memory_id, "Temizlenmiş fotoğraf arşivi"
        ) or store.media_url(safe)

        cap_r = redact(clean_caption, person)
        cap_redacted = cap_r.text

        fal_url = await client.upload(safe)
        vision_out = await look(
            memory_id,
            [fal_url],
            build_vision_prompt(image_role, cap_redacted),
            IMAGE_VISION_SYSTEM,
            "Fotoğraftan dönem ipuçları",
            person,
            [safe.name],
        )

        local_combined = f"Aile notu: {clean_caption}\n{vision_out}"

        r = redact(local_combined, person)
        note = f"EXIF silindi, {faces} yüz bulanıklaştırıldı" if blur else "EXIF silindi"

        item = MemoryInput(
            id=iid,
            kind="image",
            redacted_text=r.text,
            local_text=local_combined,
            file=store.media_url(src),
            safe_file=safe_url,
            caption_redacted=cap_redacted,
            caption_local=clean_caption,
            image_role=image_role,
            image_meta=ImageMeta(
                width=width,
                height=height,
                faces_blurred=faces,
                blur_applied=blur,
                exif_stripped=True,
                role=image_role,
            ),
            findings=r.findings,
            note=note,
        )
    except Exception:
        src.unlink(missing_ok=True)
        safe.unlink(missing_ok=True)
        raise

    async with store.mutate(memory_id) as m:
        m.inputs.append(item)
        _merge_tokens(m.tokens, r.tokens)
    return item


async def ingest_images(
    memory_id: str,
    files: list[tuple[str, bytes]],
    person: Person | None,
    *,
    captions: list[str] | None = None,
    caption: str = "",
    image_role: ImageRole = "atmosphere",
) -> list[MemoryInput]:
    """Görsel grubunu açıklamalarıyla doğrular ve sırayla işler."""
    resolved_captions = resolve_batch_captions(files, captions, caption)
    validate_image_batch(files, resolved_captions)
    items: list[MemoryInput] = []
    for (filename, data), cap in zip(files, resolved_captions, strict=True):
        item = await ingest_image(
            memory_id,
            filename,
            data,
            person,
            caption=cap,
            image_role=image_role,
        )
        items.append(item)
    return items


def resolve_reference_images(
    m: Memory,
    ref_input_ids: list[str] | None,
    *,
    default_all_images: bool,
    max_refs: int = MAX_REF_IMAGES,
) -> list[MemoryInput]:
    """Görsel üretim/düzeltme uçlarına verilecek referans `MemoryInput` kayıtlarını çözer."""
    by_id = {i.id: i for i in m.inputs if i.safe_file}
    if ref_input_ids is not None:
        if not ref_input_ids:
            return []
        seen: set[str] = set()
        selected: list[MemoryInput] = []
        for iid in ref_input_ids:
            if iid in by_id and iid not in seen:
                seen.add(iid)
                selected.append(by_id[iid])
                if len(selected) >= max_refs:
                    break
        return selected

    if not default_all_images:
        return []

    images = [i for i in m.inputs if i.kind == "image" and i.safe_file][:max_refs]
    if images:
        return images
    video_ref = next((i for i in m.inputs if i.kind == "video" and i.safe_file), None)
    return [video_ref] if video_ref else []


def _ref_summary(refs: list[MemoryInput]) -> str:
    notes = []
    for idx, r in enumerate(refs, start=1):
        role = r.image_role or "atmosphere"
        cap = r.caption_redacted.strip()
        if cap:
            notes.append(f"Ref {idx} ({role}: {cap})")
        else:
            notes.append(f"Ref {idx} ({role})")
    return "; ".join(notes)


def build_draft_ref_prompt(refs: list[MemoryInput], base_prompt: str) -> str:
    """Referanslı taslak üretimi için role duyarlı istem kurar."""
    roles = [_ROLE_EN.get(r.image_role or "atmosphere", _ROLE_EN["atmosphere"]) for r in refs]
    unique_roles = list(dict.fromkeys(roles))
    any_blurred = any(r.image_meta is None or r.image_meta.blur_applied for r in refs)
    face_note = " Keep faces soft and non-photorealistic." if any_blurred else ""
    focus = "; ".join(unique_roles)
    summary = _ref_summary(refs)
    desc_part = f" Reference labels: {summary}." if summary else ""
    return (
        f"Use the reference photo(s) only for {focus}.{desc_part}{face_note} "
        f"Create a new scene: {base_prompt}"
    )[:3500]


def build_refine_ref_suffix(refs: list[MemoryInput]) -> str:
    """Düzeltme modeline referans fotoğrafların nasıl kullanılacağını söyleyen kısa ek kurar."""
    roles = [_ROLE_EN.get(r.image_role or "atmosphere", _ROLE_EN["atmosphere"]) for r in refs]
    unique_roles = list(dict.fromkeys(roles))
    focus = "; ".join(unique_roles)
    summary = _ref_summary(refs)
    desc_part = f" ({summary})" if summary else ""
    return (
        f" Image 1 is the current scene to edit; Images 2..{len(refs) + 1} are family reference "
        f"photo(s) for {focus}{desc_part}. Apply only the requested change while keeping unaffected parts of Image 1 intact."
    )


def _safe_local_media_path(memory_id: str, url: str | None) -> Path | None:
    if not url:
        return None
    base = store.media_dir(memory_id).resolve()
    candidate = store.media_path(url).resolve()
    if candidate == base or base not in candidate.parents:
        return None
    return candidate


async def delete_input(memory_id: str, input_id: str) -> Memory:
    """Girdiyi anıdan çıkarır, yerel ham ve temizlenmiş medya dosyalarını siler."""
    removed: MemoryInput | None = None
    async with store.mutate(memory_id) as m:
        kept: list[MemoryInput] = []
        for item in m.inputs:
            if item.id == input_id and removed is None:
                removed = item
            else:
                kept.append(item)
        if removed is None:
            raise KeyError(input_id)
        m.inputs = kept
        updated = m

    for url in (removed.file, removed.safe_file):
        path = _safe_local_media_path(memory_id, url)
        if path and path.exists():
            path.unlink(missing_ok=True)
    return updated
