"""Görsel üretim döngüsü: ucuz taslak -> seçim -> sözlü düzeltme -> canlandırma.

Maliyet mantığı: yön bulmak için 4 taslak birkaç sente çıkar (FLUX.2 Flash). Pahalı model
(Nano Banana) sadece seçilen kareyi düzeltmek için çalışır; video sadece onaylanan kareye yapılır.
"""

import asyncio

from app.core import objectstore, store
from app.integrations.fal import client
from app.integrations.fal.registry import AMBIENT, DRAFT, REFINE, VIDEO, VIDEO_SECONDS, estimate
from app.pipeline import dream, prompts
from app.privacy.text import redact
from app.schemas.models import GenImage, GenVideo, Memory, Person


async def _keep(remote: str, memory_id: str, name: str, style: str) -> tuple[str, str]:
    """Ham çıktıyı indirir, rüya filtresini uygular. (filtreli, ham) kalıcı adresleri döner."""
    raw = await client.persist(remote, memory_id, f"{name}_ham")
    raw_path = await objectstore.ensure_local(raw)
    out = raw_path.with_name(f"{name}.jpg")
    await asyncio.to_thread(dream.apply, raw_path, out, style)
    url = await objectstore.upload(out, memory_id, "Rüya filtresi görseli arşivi")
    return url or store.media_url(out), raw


def _need_card(memory_id: str) -> Memory:
    m = store.get_memory(memory_id)
    if m is None or m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    return m


async def drafts(
    memory_id: str, moment: int, style: str, count: int, person: Person | None
) -> None:
    m = _need_card(memory_id)
    assert m.card is not None
    moment = min(moment, max(0, len(m.card.moments) - 1))
    prompt = prompts.image_prompt(m.card, moment, style, m.research)
    jobs = [
        client.call(
            memory_id,
            DRAFT,
            {
                "prompt": prompt,
                "num_images": count,
                "image_size": "landscape_16_9",
                "output_format": "jpeg",
            },
            f"{count} taslak (an {moment + 1})",
            estimate("draft", count=count),
            person,
        )
    ]

    # Aileden temizlenmiş bir fotoğraf varsa: bir taslak da onu dönem/ortam referansı alarak üretilir.
    ref = next((i for i in m.inputs if i.kind in ("image", "video") and i.safe_file), None)
    if ref and ref.safe_file:
        ref_url = await client.upload(await objectstore.ensure_local(ref.safe_file))
        ref_prompt = (
            "Use the reference photo only for period atmosphere: colors, clothing style, textures and "
            f"place. Create a new scene: {prompt}"
        )
        jobs.append(
            client.call(
                memory_id,
                REFINE,
                {
                    "prompt": ref_prompt[:3500],
                    "image_urls": [ref_url],
                    "aspect_ratio": "16:9",
                    "output_format": "jpeg",
                },
                "Aile fotoğrafı referanslı taslak",
                estimate("refine"),
                person,
                [ref.safe_file.rsplit("/", 1)[-1]],
            )
        )

    results = await asyncio.gather(*jobs)
    new: list[GenImage] = []
    for res, model in zip(results, [DRAFT, REFINE], strict=False):
        for img in res.get("images", []):
            iid = store.new_id()
            local, raw = await _keep(img["url"], memory_id, f"taslak_{iid}", style)
            new.append(
                GenImage(
                    id=iid,
                    kind="draft",
                    moment=moment,
                    prompt=prompt,
                    url=local,
                    raw_url=raw,
                    remote_url=img["url"],
                    model=model.endpoint,
                )
            )
    async with store.mutate(memory_id) as mm:
        mm.style = style  # type: ignore[assignment]
        mm.images.extend(new)


async def refine(memory_id: str, image_id: str, feedback: str, person: Person | None) -> None:
    m = _need_card(memory_id)
    src = next((i for i in m.images if i.id == image_id), None)
    if src is None:
        raise ValueError("Görsel bulunamadı")
    r = redact(feedback, person)
    prompt = prompts.refine_prompt(r.text, m.style, m.card.era_year if m.card else None)
    url = src.remote_url or await client.upload(await objectstore.ensure_local(src.url))
    res = await client.call(
        memory_id,
        REFINE,
        {"prompt": prompt, "image_urls": [url], "aspect_ratio": "16:9", "output_format": "jpeg"},
        "Sözlü geri bildirimle düzeltme",
        estimate("refine"),
        person,
    )
    img = res["images"][0]
    iid = store.new_id()
    local, raw = await _keep(img["url"], memory_id, f"duzeltme_{iid}", m.style)
    async with store.mutate(memory_id) as mm:
        mm.images.append(
            GenImage(
                id=iid,
                kind="refine",
                moment=src.moment,
                parent_id=src.id,
                feedback=feedback,
                prompt=prompt,
                url=local,
                raw_url=raw,
                remote_url=img["url"],
                model=REFINE.endpoint,
            )
        )
        mm.selected[src.moment] = iid
        mm.tokens.update({k: v for k, v in r.tokens.items() if k not in mm.tokens})


async def animate(memory_id: str, image_id: str, person: Person | None) -> None:
    m = _need_card(memory_id)
    assert m.card is not None
    src = next((i for i in m.images if i.id == image_id), None)
    if src is None:
        raise ValueError("Görsel bulunamadı")
    # Video filtreli kareden üretilir ki hareket de rüya dokusunda kalsın
    url = await client.upload(await objectstore.ensure_local(src.url))
    res = await client.call(
        memory_id,
        VIDEO,
        {
            "prompt": prompts.motion_prompt(m.card, src.moment),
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

    # Ortam sesi: videoya bakarak senkron ses üretir (dalga, martı, kalabalık...)
    if m.card.ambient_en:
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
        except Exception:  # ses yoksa da video kullanılabilir
            pass

    vid = store.new_id()
    local = await client.persist(video_url, memory_id, f"video_{vid}")
    async with store.mutate(memory_id) as mm:
        mm.videos.append(GenVideo(id=vid, image_id=image_id, url=local, remote_url=video_url))
