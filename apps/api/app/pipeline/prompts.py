"""Görsel dili. Hedef fotoğraf gerçekliği değil, yarı hatırlanan bir anın hissi.

Neden rüyamsı: keskin ve kesin bir görsel kişinin kendi hatırasıyla çelişebilir ve onun yerine
geçebilir. Yumuşak, puslu, yüzleri belirsiz bir görsel hatırayı tetikler ama dayatmaz; boşlukları
kişi kendisi doldurur. Bu yüzden yüzler bilinçli olarak net çizilmez.
"""

import re

from app.pipeline import era
from app.pipeline.era_glossary import lookup_era_profile, lookup_setting_pack
from app.schemas.models import MemoryCard, Moment, Research

STYLES: dict[str, str] = {
    "ruya": (
        "warm nostalgic 35mm cinema memory, natural crisp textures on objects and architecture, "
        "golden-hour gentle bloom and halation, subtly faded warm film palette, fine organic film grain, "
        "gentle background depth of field, faces soft and indistinct, quiet and nostalgic, "
        "like a cherished remembered moment"
    ),
    "analog": (
        "authentic amateur photograph from the period, {stock}, soft optical focus, slight motion "
        "blur, visible grain, faded print, subtle light leak, imperfect framing, people seen from "
        "behind or in distant soft side profile, faces never sharp or recognizable"
    ),
    "suluboya": (
        "loose watercolor and gouache illustration of a memory, soft bleeding edges, visible paper "
        "texture, muted warm palette, figures seen from behind or at a distance with faces "
        "suggested only by a few soft washes, gentle and tender"
    ),
}

STYLE_LABELS = {
    "ruya": "Rüyamsı: puslu ışık, yumuşak odak, belirsiz yüzler",
    "analog": "Dönem fotoğrafı: yılına uygun film dokusu",
    "suluboya": "Suluboya: yumuşak, illüstratif",
}

NEGATIVE = (
    "No text, no letters, no signs, no captions, no watermark. No modern objects: no smartphones, "
    "no modern cars, no plastic bottles. Not photorealistic sharp faces."
)


def detoken(s: str) -> str:
    """Maske jetonları görsel modelinde yazı olarak çıkmasın diye nötr kelimelere çevrilir."""
    s = re.sub(r",\s*\[[^\]]+\]\s*,", "", s)  # "the boy, [KİŞİ], is" -> "the boy is"
    s = re.sub(r"\[[^\]]+\]\s+(Teyze|Hala|Yenge|Abla|Hanım)", "an older woman", s)
    s = re.sub(
        r"\[[^\]]+\]\s+(Amca|Dayı|Enişte|Abi|Ağabey|Bey|Efendi|Usta|Hoca)", "an older man", s
    )
    s = s.replace("[KİŞİ]", "the main person")
    return re.sub(r"\[[^\]]+\]", "a companion", s)


def film_stock(year: int | None) -> str:
    if not year:
        return "faded color print"
    if year < 1950:
        return "black and white silver gelatin print with soft tonality"
    if year < 1960:
        return "early color slide with soft hand-tinted look"
    if year < 1970:
        return "Kodachrome-like slide film with warm saturated reds"
    if year < 1980:
        return "faded Kodacolor print with an orange cast"
    if year < 1990:
        return "35mm point-and-shoot print with on-camera flash"
    return "disposable camera print"


def style_text(style: str, year: int | None) -> str:
    return STYLES.get(style, STYLES["ruya"]).replace("{stock}", film_stock(year))


POV_DIRECTIVE = (
    "First-person POV seen through the viewer's own eyes, grounded standing or seated eye-level "
    "perspective looking forward; the viewer is never visible in the frame (never show the "
    "viewer's face, body, back, legs, feet, shoes, or boots). Frame any other people from "
    "behind, in soft side profile, or as distant figures standing or walking naturally with "
    "feet firmly on the ground; emphasize hands, everyday objects, architecture, and atmospheric "
    "light rather than sharp faces; unreadable weathered or smudged blank signage with no "
    "legible letters"
)

_SELF_ROLES = {
    "[kişi]",
    "kişi",
    "ben",
    "kendisi",
    "kendim",
    "the main person",
    "protagonist",
    "viewer",
    "self",
}


def _is_self_role(role: str) -> bool:
    norm = role.replace("İ", "i").replace("I", "ı").strip().lower()
    return norm in _SELF_ROLES


def _pick_moment(card: MemoryCard, moment: int) -> Moment | None:
    if not card.moments:
        return None
    if 0 <= moment < len(card.moments):
        return card.moments[moment]
    return card.moments[-1]


def image_prompt(card: MemoryCard, moment: int, style: str, research: Research | None) -> str:
    m = _pick_moment(card, moment)
    people = "; ".join(
        f"{p.role}{', ' + p.age if p.age else ''}{', ' + p.look if p.look else ''}"
        for p in card.people
        if not _is_self_role(p.role)
    )
    safe_place = era.sanitize_place(card.place)
    setting_text = " ".join(
        x
        for x in (
            safe_place,
            card.scene,
            card.action,
            *card.objects,
            m.visual_en if m else "",
        )
        if x
    )
    profile, extra_en, _, _ = lookup_era_profile(safe_place, card.era_year)
    setting_pack = lookup_setting_pack(setting_text, card.era_year)
    is_indoor = bool(setting_pack and setting_pack.is_indoor)

    if is_indoor and setting_pack is not None:
        indoor_bits = [setting_pack.notes_en]
        if research and research.era_notes_en:
            indoor_bits.append(research.era_notes_en)
        elif profile:
            indoor_bits.append(f"{profile.clothing}; {profile.colors_and_photo}")
        period_notes = " ".join(b.strip() for b in indoor_bits if b.strip())
    else:
        period_notes = research.era_notes_en if research and research.era_notes_en else ""
        if not period_notes and profile:
            period_notes = f"{profile.notes_en} {extra_en}".strip()
        if setting_pack and setting_pack.notes_en and setting_pack.notes_en not in period_notes:
            period_notes = f"{period_notes} {setting_pack.notes_en}".strip()

    time_bits = [
        x.strip()
        for x in (
            str(card.era_label or card.era_year or ""),
            card.season,
            card.time_of_day,
        )
        if x and x.strip()
    ]
    time_line = f"Time: {', '.join(time_bits)}." if time_bits else ""

    light_val = (card.sensory.light or "").strip() or (
        setting_pack.lighting_hint if setting_pack else ""
    )
    sensory_bits = []
    if light_val:
        sensory_bits.append(f"Light: {light_val}.")
    if (card.sensory.weather or "").strip():
        sensory_bits.append(f"Weather: {card.sensory.weather.strip()}.")
    if (card.sensory.colors or "").strip():
        sensory_bits.append(f"Colors: {card.sensory.colors.strip()}.")
    sensory_line = " ".join(sensory_bits)

    # Stil ve birinci kişi bakış açısı başta: modeller prompt'un başına daha çok ağırlık veriyor
    parts = [
        f"{style_text(style, card.era_year)}.",
        f"{POV_DIRECTIVE}.",
        "Scene: " + (m.visual_en if m else card.scene),
        f"Place: {safe_place}." if safe_place else "",
        time_line,
        f"Other people in the scene (fictional look, not real portraits): {people}."
        if people
        else "",
        sensory_line,
        f"Period details: {period_notes}" if period_notes else "",
        era.era_negatives(
            card.era_year,
            safe_place,
            is_indoor=is_indoor,
            extra_negatives=setting_pack.negative_items if setting_pack else (),
        ),
    ]
    return detoken(" ".join(p for p in parts if p and p.strip(". :")))[:3500]


def detoken_tr(s: str) -> str:
    """Türkçe geri bildirimde jetonlar çıkarılır: "babam [BABASI] ile" -> "babam ile"."""
    s = s.replace("[KİŞİ]", "ben")
    return re.sub(r"\s*\[[^\]]+\]", "", s).strip()


def refine_prompt(feedback: str, style: str, year: int | None, place: str = "") -> str:
    feedback = detoken_tr(feedback)
    return (
        f"Edit this memory image according to the family's note (in Turkish): «{feedback}». "
        "Change only what the note asks. Keep the same composition, camera angle, people and place. "
        "Keep first-person POV through the viewer's own eyes (viewer never appears in frame). "
        f"Keep the style: {style_text(style, year)}. {era.era_negatives(year, place)}"
    )


def motion_prompt(
    card: MemoryCard,
    moment: int,
    *,
    lineage_context: str = "",
    motion_hint: str = "",
    shot_override: str | None = None,
) -> str:
    m = _pick_moment(card, moment)
    if shot_override and shot_override.strip():
        base = shot_override.strip()
    else:
        base = m.motion_en if m and m.motion_en else "gentle natural movement in the scene"
    extra: list[str] = []
    if lineage_context.strip():
        extra.append(f"Branch context: {lineage_context.strip()}.")
    if motion_hint.strip():
        extra.append(f"Motion direction: {motion_hint.strip()}.")
    suffix = (" " + " ".join(extra)) if extra else ""
    return detoken(
        f"First-person POV through the viewer's own eyes: {base}. Continuous slow fluid nostalgic "
        "35mm cinema motion with a grounded eye-level camera and strictly realistic real-world "
        "physics and natural gravity: people keep their feet firmly planted on the ground and walk "
        "with natural steps or stand still naturally (never floating, never levitating, never "
        "hovering, never sliding or gliding across the ground), vehicles roll naturally on their "
        "wheels, smoke and steam rise gently upward, warm golden light shimmers naturally, crisp "
        "period textures on objects and architecture with gentle background depth of field, subtle "
        "natural flow in water, foliage and fabric. Faces remain soft and indistinct throughout "
        "without harsh distortion. No sudden cuts, camera never turns to reveal the viewer, never "
        f"show the viewer's feet or shoes, no new people, no text.{suffix}"
    )[:2000]
