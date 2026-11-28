"""Görsel dili. Hedef fotoğraf gerçekliği değil, yarı hatırlanan bir anın hissi.

Neden rüyamsı: keskin ve kesin bir görsel kişinin kendi hatırasıyla çelişebilir ve onun yerine
geçebilir. Yumuşak, puslu, yüzleri belirsiz bir görsel hatırayı tetikler ama dayatmaz; boşlukları
kişi kendisi doldurur. Bu yüzden yüzler bilinçli olarak net çizilmez.
"""

import re

from app.schemas.models import MemoryCard, Research

STYLES: dict[str, str] = {
    "ruya": (
        "dreamlike synthetic memory, soft focus, hazy glowing light with gentle bloom and halation, "
        "faded warm colors, fine film grain, edges dissolving into soft mist, shallow depth of field, "
        "faces soft and indistinct, impressionistic details, quiet and nostalgic, "
        "like a half-remembered moment"
    ),
    "analog": (
        "authentic amateur photograph from the period, {stock}, slight motion blur, visible grain, "
        "faded print, subtle light leak, imperfect framing, faces small and not sharply defined"
    ),
    "suluboya": (
        "loose watercolor and gouache illustration of a memory, soft bleeding edges, visible paper "
        "texture, muted warm palette, faces suggested with a few soft strokes, gentle and tender"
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


def image_prompt(card: MemoryCard, moment: int, style: str, research: Research | None) -> str:
    m = card.moments[moment] if card.moments else None
    people = "; ".join(
        f"{p.role}{', ' + p.age if p.age else ''}{', ' + p.look if p.look else ''}"
        for p in card.people
    )
    # Stil başta: modeller prompt'un başına daha çok ağırlık veriyor
    parts = [
        f"{style_text(style, card.era_year)}.",
        "Scene: " + (m.visual_en if m else card.scene),
        f"Place: {card.place}." if card.place else "",
        f"Time: {card.era_label or card.era_year}, {card.season} {card.time_of_day}.".strip(),
        f"People (fictional look, not real portraits): {people}." if people else "",
        f"Light: {card.sensory.light}. Weather: {card.sensory.weather}. Colors: {card.sensory.colors}.",
        f"Period details: {research.era_notes_en}" if research and research.era_notes_en else "",
        NEGATIVE,
    ]
    return detoken(" ".join(p for p in parts if p and p.strip(". :")))[:3500]


def detoken_tr(s: str) -> str:
    """Türkçe geri bildirimde jetonlar çıkarılır: "babam [BABASI] ile" -> "babam ile"."""
    s = s.replace("[KİŞİ]", "ben")
    return re.sub(r"\s*\[[^\]]+\]", "", s).strip()


def refine_prompt(feedback: str, style: str, year: int | None) -> str:
    feedback = detoken_tr(feedback)
    return (
        f"Edit this memory image according to the family's note (in Turkish): «{feedback}». "
        "Change only what the note asks. Keep the same composition, camera angle, people and place. "
        f"Keep the style: {style_text(style, year)}. {NEGATIVE}"
    )


def motion_prompt(card: MemoryCard, moment: int) -> str:
    m = card.moments[moment] if card.moments else None
    base = m.motion_en if m and m.motion_en else "gentle natural movement in the scene"
    return detoken(
        f"{base}. Very slow dreamlike motion, the camera drifts softly forward, light shimmers and "
        "breathes, soft haze, the image stays soft-focused and nostalgic like a fading memory. "
        "No sudden movement, no new people, no text."
    )
