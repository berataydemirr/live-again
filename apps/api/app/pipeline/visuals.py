"""Görsel üretim döngüsü: ana görsel (Nano Banana 2.1) -> seçim -> sözlü düzeltme (Nano Banana 2.1 Edit) -> isteğe bağlı kısa video (H3 Max Image to Video).

Maliyet mantığı: ana görseller Nano Banana 2.1 ile üretilir; düzeltmeler Nano Banana 2.1 Edit ile yapılır;
kısa video yalnızca seçilen ve onaylanan kare için H3 Max Image to Video ile çalıştırılır.
"""

import asyncio
import logging
from typing import Literal

from app.core import objectstore, store
from app.integrations.fal import client
from app.integrations.fal.registry import DRAFT, REFINE, Model, estimate
from app.pipeline import (
    ambient,
    anachronism,
    branching,
    dream,
    image_input,
    memory,
    prompts,
    tree,
    video,
)
from app.privacy.text import redact
from app.schemas.models import BlurLevel, GenImage, Memory, MemoryCard, Person, RefineMode, Style


async def _keep(
    remote: str,
    memory_id: str,
    name: str,
    style: str,
    blur_level: BlurLevel = "medium",
) -> tuple[str, str]:
    """Ham çıktıyı indirir, rüya filtresini uygular. (filtreli, ham) kalıcı adresleri döner."""
    raw = await client.persist(remote, memory_id, f"{name}_ham")
    raw_path = await objectstore.ensure_local(raw)
    out = raw_path.with_name(f"{name}.jpg")
    await asyncio.to_thread(dream.apply, raw_path, out, style, blur_level)
    url = await objectstore.upload(out, memory_id, "Rüya filtresi görseli arşivi")
    return url or store.media_url(out), raw


def _need_card(memory_id: str) -> Memory:
    m = store.get_memory(memory_id)
    if m is None or m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    return m


async def _fix_anachronisms_if_needed(
    memory_id: str,
    src: GenImage,
    card: MemoryCard,
    style: str,
    person: Person | None,
    blur_level: BlurLevel = "medium",
) -> GenImage | None:
    """Görsel modelle dönem ve odak denetimi yapar; gerekirse yeniden filtreler ya da düzeltir."""
    src_url = src.remote_url or await client.upload(await objectstore.ensure_local(src.url))
    report = await anachronism.inspect_image(
        memory_id,
        src_url,
        card,
        person,
        [src.url.rsplit("/", 1)[-1]],
    )
    if (report.blur_more_boxes or report.keep_clearer_boxes) and src.raw_url:
        try:
            raw_path = await objectstore.ensure_local(src.raw_url)
        except FileNotFoundError:
            raw_path = None
        if raw_path is not None and raw_path.exists():
            out_path = store.media_path(src.url)
            await asyncio.to_thread(
                dream.apply,
                raw_path,
                out_path,
                style,
                blur_level,
                report.blur_more_boxes,
                report.keep_clearer_boxes,
            )
            await objectstore.upload(out_path, memory_id, "Rüya filtresi görseli arşivi")

    if not report.has_anachronism or not report.fix_prompt_tr:
        return None

    fix_prompt = prompts.refine_prompt(report.fix_prompt_tr, style, card.era_year, card.place)
    res = await client.call(
        memory_id,
        REFINE,
        {
            "prompt": fix_prompt,
            "image_urls": [src_url],
            "aspect_ratio": "16:9",
            "resolution": "1K",
            "output_format": "jpeg",
        },
        "Dönem uyumu düzeltmesi",
        estimate("refine"),
        person,
    )
    imgs = res.get("images") or []
    if not imgs:
        return None
    img = imgs[0]
    iid = store.new_id()
    local, raw = await _keep(img["url"], memory_id, f"duzeltme_{iid}", style, blur_level)
    return GenImage(
        id=iid,
        kind="refine",
        moment=src.moment,
        parent_id=src.id,
        round_id=store.new_id(),
        branch_label=f"{src.branch_label} (dönem)" if src.branch_label else "Dönem düzeltmesi",
        depth=src.depth + 1,
        feedback=f"Dönem düzeltmesi: {report.fix_prompt_tr}",
        prompt=fix_prompt,
        url=local,
        raw_url=raw,
        remote_url=img["url"],
        model=REFINE.endpoint,
        ambient_id=src.ambient_id,
    )


log = logging.getLogger("live-again")


async def _safe_ambient(
    memory_id: str,
    card: MemoryCard,
    person: Person | None,
    *,
    extra_text: str = "",
) -> str:
    try:
        sound = await ambient.ensure_ambient_for_scene(
            memory_id, card, person, extra_text=extra_text
        )
        return sound.id if sound else ""
    except Exception as exc:
        log.warning("ortam sesi üretilemedi (%s): %s", memory_id, exc)
        return ""


async def _safe_research(memory_id: str, person: Person | None) -> None:
    try:
        await asyncio.wait_for(memory.research(memory_id, person), timeout=35.0)
    except Exception:
        pass


async def drafts(
    memory_id: str,
    moment: int,
    style: str,
    count: int,
    person: Person | None,
    check_anachronisms: bool = False,
    blur_level: BlurLevel | None = None,
    with_ambient: bool = True,
    ref_input_ids: list[str] | None = None,
    auto_research: bool = False,
) -> None:
    m = _need_card(memory_id)
    if auto_research and m.research is None and (person is None or person.consent.research):
        await _safe_research(memory_id, person)
        m = _need_card(memory_id)
    if m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    level: BlurLevel = blur_level or m.blur_level
    moment = min(moment, max(0, len(m.card.moments) - 1))
    prompt = prompts.image_prompt(m.card, moment, style, m.research)
    jobs: list = []
    models_used: list[Model] = []

    # If family reference image(s) are selected/present, generate a reference-guided draft.
    refs = image_input.resolve_reference_images(m, ref_input_ids, default_all_images=True)
    ref_urls = (
        [
            await client.upload(await objectstore.ensure_local(r.safe_file))
            for r in refs
            if r.safe_file
        ]
        if refs
        else []
    )

    if count > 1 or not ref_urls:
        jobs.append(
            client.call(
                memory_id,
                DRAFT,
                {
                    "prompt": prompt,
                    "num_images": count,
                    "aspect_ratio": "16:9",
                    "resolution": "1K",
                    "output_format": "jpeg",
                },
                f"{count} taslak (an {moment + 1})",
                estimate("draft", count=count),
                person,
            )
        )
        models_used.append(DRAFT)

    if ref_urls:
        ref_prompt = image_input.build_draft_ref_prompt(refs, prompt)
        jobs.append(
            client.call(
                memory_id,
                REFINE,
                {
                    "prompt": ref_prompt,
                    "image_urls": ref_urls,
                    "aspect_ratio": "16:9",
                    "resolution": "1K",
                    "output_format": "jpeg",
                },
                "Aile fotoğrafı referanslı taslak",
                estimate("refine"),
                person,
                [r.safe_file.rsplit("/", 1)[-1] for r in refs if r.safe_file],
            )
        )
        models_used.append(REFINE)

    ambient_task = (
        asyncio.create_task(_safe_ambient(memory_id, m.card, person)) if with_ambient else None
    )
    results = await asyncio.gather(*jobs)
    ambient_id = await ambient_task if ambient_task is not None else ""

    draft_round_id = store.new_id()
    kept_items: list[tuple[str, dict, Model]] = []
    keep_tasks = []
    for res, model in zip(results, models_used, strict=False):
        for img in res.get("images", []):
            iid = store.new_id()
            kept_items.append((iid, img, model))
            keep_tasks.append(_keep(img["url"], memory_id, f"taslak_{iid}", style, level))

    kept_urls = await asyncio.gather(*keep_tasks)
    new: list[GenImage] = []
    for (iid, img, model), (local, raw) in zip(kept_items, kept_urls, strict=True):
        new.append(
            GenImage(
                id=iid,
                kind="draft",
                moment=moment,
                round_id=draft_round_id,
                depth=0,
                prompt=prompt,
                url=local,
                raw_url=raw,
                remote_url=img["url"],
                model=model.endpoint,
                ambient_id=ambient_id,
            )
        )
    if check_anachronisms and new:
        fixes = await asyncio.gather(
            *[
                _fix_anachronisms_if_needed(memory_id, img, m.card, style, person, level)
                for img in new
            ]
        )
        new.extend(fix for fix in fixes if fix is not None)

    async with store.mutate(memory_id) as mm:
        mm.style = style  # type: ignore[assignment]
        mm.blur_level = level
        mm.images.extend(new)
        if new and (len(new) == 1 or moment not in mm.selected):
            mm.selected[moment] = new[-1].id


async def refine(
    memory_id: str,
    image_id: str | None,
    feedback: str,
    person: Person | None,
    check_anachronisms: bool = False,
    blur_level: BlurLevel | None = None,
    mode: RefineMode = "auto",
    count: int | None = None,
    with_ambient: bool = True,
    ref_input_ids: list[str] | None = None,
    moment: int = 0,
) -> None:
    m = _need_card(memory_id)
    if m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    level: BlurLevel = blur_level or m.blur_level
    src = tree.resolve_target_image(m, image_id, moment)
    r = redact(feedback, person)
    lineage_ctx = tree.branch_context(m, src.id, person)
    plans = await branching.plan_branches(
        memory_id,
        r.text,
        m.card,
        person,
        mode=mode,
        count=count,
        lineage_context=lineage_ctx,
    )
    url = src.remote_url or await client.upload(await objectstore.ensure_local(src.url))
    refs = image_input.resolve_reference_images(m, ref_input_ids, default_all_images=False)
    ref_urls = [
        await client.upload(await objectstore.ensure_local(ref.safe_file))
        for ref in refs
        if ref.safe_file
    ]
    ref_files = [ref.safe_file.rsplit("/", 1)[-1] for ref in refs if ref.safe_file]
    ref_suffix = image_input.build_refine_ref_suffix(refs) if ref_urls else ""
    image_urls = [url, *ref_urls]
    round_id = store.new_id()
    depth = src.depth + 1

    unique_edits = {p.edit_tr for p in plans}
    if len(unique_edits) == 1:
        prompt = (
            prompts.refine_prompt(plans[0].edit_tr, m.style, m.card.era_year, m.card.place)
            + ref_suffix
        )[:3500]
        res = await client.call(
            memory_id,
            REFINE,
            {
                "prompt": prompt,
                "image_urls": image_urls,
                "num_images": len(plans),
                "aspect_ratio": "16:9",
                "resolution": "1K",
                "output_format": "jpeg",
            },
            "Sözlü geri bildirimle düzeltme",
            estimate("refine", count=len(plans)),
            person,
            ref_files or None,
        )
        raw_outputs = [
            (img, plan, prompt) for img, plan in zip(res.get("images", []), plans, strict=False)
        ]
    else:
        call_prompts = [
            (prompts.refine_prompt(p.edit_tr, m.style, m.card.era_year, m.card.place) + ref_suffix)[
                :3500
            ]
            for p in plans
        ]
        results = await asyncio.gather(
            *[
                client.call(
                    memory_id,
                    REFINE,
                    {
                        "prompt": p_txt,
                        "image_urls": image_urls,
                        "num_images": 1,
                        "aspect_ratio": "16:9",
                        "resolution": "1K",
                        "output_format": "jpeg",
                    },
                    f"Zihin akışı dalı: {plan.label}",
                    estimate("refine"),
                    person,
                    ref_files or None,
                )
                for plan, p_txt in zip(plans, call_prompts, strict=False)
            ]
        )
        raw_outputs = [
            (res["images"][0], plan, p_txt)
            for res, plan, p_txt in zip(results, plans, call_prompts, strict=False)
            if res.get("images")
        ]

    # Resolve per-branch ambient_id using the acoustic-delta gate + signature cache.
    plan_ambient_ids: dict[str, str] = {}
    sig_cache: dict[str, str] = {}
    for plan in plans:
        if not with_ambient:
            plan_ambient_ids[plan.edit_tr] = src.ambient_id
        elif src.ambient_id and not ambient.audio_changed(plan.edit_tr):
            plan_ambient_ids[plan.edit_tr] = src.ambient_id
        else:
            sig = ambient.compute_sound_signature(m.card, plan.edit_tr)
            if sig in sig_cache:
                plan_ambient_ids[plan.edit_tr] = sig_cache[sig]
            else:
                try:
                    sound = await ambient.ensure_ambient_for_scene(
                        memory_id, m.card, person, extra_text=plan.edit_tr
                    )
                    resolved = sound.id if sound else src.ambient_id
                except Exception:
                    resolved = src.ambient_id
                sig_cache[sig] = resolved
                plan_ambient_ids[plan.edit_tr] = resolved

    siblings: list[GenImage] = []
    for img, plan, used_prompt in raw_outputs:
        iid = store.new_id()
        local, raw = await _keep(img["url"], memory_id, f"duzeltme_{iid}", m.style, level)
        siblings.append(
            GenImage(
                id=iid,
                kind="refine",
                moment=src.moment,
                parent_id=src.id,
                round_id=round_id,
                branch_label=plan.label,
                depth=depth,
                feedback=feedback,
                prompt=used_prompt,
                url=local,
                raw_url=raw,
                remote_url=img["url"],
                model=REFINE.endpoint,
                ambient_id=plan_ambient_ids.get(plan.edit_tr, src.ambient_id),
            )
        )

    extra_fixes: list[GenImage | None] = []
    if check_anachronisms and siblings:
        extra_fixes = list(
            await asyncio.gather(
                *[
                    _fix_anachronisms_if_needed(memory_id, sib, m.card, m.style, person, level)
                    for sib in siblings
                ]
            )
        )

    async with store.mutate(memory_id) as mm:
        mm.blur_level = level
        mm.images.extend(siblings)
        valid_fixes = [f for f in extra_fixes if f is not None]
        mm.images.extend(valid_fixes)
        if len(siblings) == 1:
            mm.selected[src.moment] = valid_fixes[0].id if valid_fixes else siblings[0].id
        mm.tokens.update({k: v for k, v in r.tokens.items() if k not in mm.tokens})


async def generate_interview_frame(
    memory_id: str,
    m: Memory,
    person: Person | None,
    *,
    strategy: Literal["draft", "edit"],
    prompt_text: str,
    anchor_remote_url: str = "",
    style: Style | None = None,
    blur_level: BlurLevel | None = None,
    with_ambient: bool = True,
) -> dict[str, str]:
    """Generate or refine a single interview frame without mutating memory images."""
    if m.card is None:
        m = _need_card(memory_id)
    card = m.card
    if card is None:
        raise ValueError("Önce anı kartını oluşturun")

    use_style: Style = style or m.style
    level: BlurLevel = blur_level or m.blur_level
    safe_prompt_text = redact(prompt_text, person).text.strip()

    refs = image_input.resolve_reference_images(m, None, default_all_images=True)
    ref_urls = (
        [
            await client.upload(await objectstore.ensure_local(r.safe_file))
            for r in refs
            if r.safe_file
        ]
        if refs
        else []
    )
    ref_files = [r.safe_file.rsplit("/", 1)[-1] for r in refs if r.safe_file]

    if strategy == "edit":
        if not anchor_remote_url:
            raise ValueError("Düzenlenecek görsel bulunamadı")
        ref_suffix = image_input.build_refine_ref_suffix(refs) if ref_urls else ""
        full_prompt = (
            prompts.refine_prompt(safe_prompt_text, use_style, card.era_year, card.place)
            + ref_suffix
        )[:3500]
        used_model = REFINE
        res = await client.call(
            memory_id,
            REFINE,
            {
                "prompt": full_prompt,
                "image_urls": [anchor_remote_url, *ref_urls],
                "num_images": 1,
                "output_format": "jpeg",
            },
            "Röportaj görseli düzeltme",
            estimate("refine", count=1),
            person,
            ref_files or None,
        )
    else:
        base_prompt = prompts.image_prompt(card, 0, use_style, m.research)
        if safe_prompt_text:
            base_prompt = f"{base_prompt}\nEk yönlendirme: {prompts.detoken(safe_prompt_text)}"
        if ref_urls:
            full_prompt = image_input.build_draft_ref_prompt(refs, base_prompt)
            used_model = REFINE
            res = await client.call(
                memory_id,
                REFINE,
                {
                    "prompt": full_prompt,
                    "image_urls": ref_urls,
                    "num_images": 1,
                    "output_format": "jpeg",
                },
                "Röportaj görseli taslağı",
                estimate("refine", count=1),
                person,
                ref_files or None,
            )
        else:
            full_prompt = base_prompt[:3500]
            used_model = DRAFT
            res = await client.call(
                memory_id,
                DRAFT,
                {
                    "prompt": full_prompt,
                    "num_images": 1,
                    "aspect_ratio": "4:3",
                    "output_format": "jpeg",
                },
                "Röportaj görseli taslağı",
                estimate("draft", count=1),
                person,
            )

    imgs = res.get("images") or []
    if not imgs:
        raise ValueError("Görsel üretilemedi")
    remote = str(imgs[0]["url"])
    url, raw_url = await _keep(remote, memory_id, f"roportaj_{store.new_id()}", use_style, level)
    ambient_id = (
        await _safe_ambient(memory_id, card, person, extra_text=safe_prompt_text)
        if with_ambient
        else ""
    )
    return {
        "url": url,
        "raw_url": raw_url,
        "remote_url": remote,
        "prompt": full_prompt,
        "model": used_model.endpoint,
        "ambient_id": ambient_id,
    }


async def animate(
    memory_id: str,
    image_id: str | None,
    person: Person | None,
    *,
    moment: int = 0,
    motion_hint: str = "",
    blur_level: BlurLevel | None = None,
    with_ambient: bool = True,
    duration_mode: str = "short",
) -> None:
    await video.animate_from_tree(
        memory_id,
        image_id,
        person,
        moment=moment,
        motion_hint=motion_hint,
        blur_level=blur_level,
        with_ambient=with_ambient,
        duration_mode=duration_mode,  # type: ignore[arg-type]
    )
