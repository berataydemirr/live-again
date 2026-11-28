"""Üretilen görsellerde görsel modelle dönem hatası denetimi ve anlamlı odak kutuları."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

from app.pipeline import llm
from app.pipeline.era_glossary import lookup_era_profile
from app.schemas.models import MemoryCard, Person

ANACHRONISM_SYSTEM = (
    "Tarihsel görsel denetçisisin. Verilen görseli belirtilen dönem ve şehir açısından incelersin; "
    "ayrıca yüz/tabela bölgeleri ile anı tetikleyici ana nesnelerin kutu koordinatlarını çıkarırsın. "
    "Sadece geçerli JSON döndür."
)


@dataclass
class AnachronismReport:
    has_anachronism: bool
    issues: list[str]
    fix_prompt_tr: str
    blur_more_boxes: list[tuple[int, int, int, int]] = field(default_factory=list)
    keep_clearer_boxes: list[tuple[int, int, int, int]] = field(default_factory=list)


def _parse_norm_boxes(raw: object) -> list[tuple[int, int, int, int]]:
    """0..1000 normalize koordinatlı [ymin, xmin, ymax, xmax] tamsayı kutularını doğrular."""
    if not isinstance(raw, list):
        return []
    boxes: list[tuple[int, int, int, int]] = []
    for item in raw:
        if not isinstance(item, (list, tuple)) or len(item) != 4:
            continue
        try:
            ymin, xmin, ymax, xmax = (max(0, min(1000, int(v))) for v in item)
        except (TypeError, ValueError):
            continue
        if ymax > ymin and xmax > xmin:
            boxes.append((ymin, xmin, ymax, xmax))
        if len(boxes) >= 20:
            break
    return boxes


async def inspect_image(
    memory_id: str,
    image_url: str,
    card: MemoryCard,
    person: Person | None,
    files: list[str],
) -> AnachronismReport:
    """Üretilen görseli llm.look ile dönem hatası ve bulanıklaştırılacak/korunacak bölgeler için inceler."""
    era_desc = card.era_label or (str(card.era_year) if card.era_year else "belirtilen dönem")
    place_desc = card.place or "Türkiye"
    profile, extra_en, _, extra_nyb = lookup_era_profile(place_desc, card.era_year)

    hints = []
    if profile:
        hints.append(f"Expected era vehicles/architecture: {profile.notes_en}")
        if profile.not_yet_built or extra_nyb:
            hints.append("Not yet built: " + ", ".join((*profile.not_yet_built, *extra_nyb)))
    if extra_en:
        hints.append(extra_en)
    anchors = ", ".join(card.objects[:6]) if card.objects else "taxis, buses, carts, tables, boats"

    prompt = (
        f"Hedef dönem: {era_desc}. Hedef yer: {place_desc}.\n"
        + ("\n".join(hints) + "\n" if hints else "")
        + "1) Bu sahnede o döneme ve yere ait olmayan ne var? (Örn. modern araba, plastik tabela, "
        "LED ekran, modern kıyafet, henüz yapılmamış bina.)\n"
        "2) Görseldeki tüm insan yüzleri, tabelalar, mağaza/bina yazıları ve plakalar için 0..1000 "
        "ölçeğinde [ymin, xmin, ymax, xmax] kutuları ver (`blur_more`).\n"
        f"3) Anıyı tetikleyen ana nesneler için ({anchors}) 0..1000 ölçeğinde [ymin, xmin, ymax, xmax] "
        "kutuları ver (`keep_clearer`).\n"
        'Sadece JSON döndür: {"has_anachronism": true/false, "issues": ["kısa madde"], '
        '"fix_prompt_tr": "varsa tek cümlelik Türkçe düzeltme talimatı, yoksa boş string", '
        '"blur_more": [[ymin, xmin, ymax, xmax]], "keep_clearer": [[ymin, xmin, ymax, xmax]]}'
    )
    try:
        out = await asyncio.wait_for(
            llm.look(
                memory_id,
                [image_url],
                prompt,
                ANACHRONISM_SYSTEM,
                "Anakronizm ve odak bölgesi denetimi",
                person,
                files,
            ),
            timeout=30.0,
        )
        data = llm.parse_json(out)
        raw_issues = data.get("issues")
        issues = (
            [str(x) for x in raw_issues if x is not None and str(x).strip()]
            if isinstance(raw_issues, list)
            else []
        )
        fix_tr = str(data.get("fix_prompt_tr") or "").strip()
        has_issue = bool(data.get("has_anachronism", False)) and bool(fix_tr or issues)
        return AnachronismReport(
            has_anachronism=has_issue,
            issues=issues,
            fix_prompt_tr=fix_tr,
            blur_more_boxes=_parse_norm_boxes(data.get("blur_more")),
            keep_clearer_boxes=_parse_norm_boxes(data.get("keep_clearer")),
        )
    except Exception:
        return AnachronismReport(has_anachronism=False, issues=[], fix_prompt_tr="")
