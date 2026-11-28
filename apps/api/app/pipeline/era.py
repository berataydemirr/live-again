"""Relative time inference, district-level place sanitization, and per-era negative prompts."""

from __future__ import annotations

import re

from app.pipeline.era_glossary import lookup_era_profile

BASE_NEGATIVE = (
    "No text, no letters, no signs, no captions, no watermark. Not photorealistic sharp faces. "
    "No third-person view of the viewer/protagonist, no selfie, no mirror reflection of the viewer."
)

_EXPLICIT_YEAR = re.compile(r"\b(19[2-9]\d|20[0-2]\d)\b")
_DECADE_SHORT = re.compile(
    r"\b(?:19)?([4-9]0)\s*['’]?(?:l[ae]r[ıi]n\s+(?:ba[sş][ıi]\w*|ortas[ıi]\w*|sonu\w*)|l[ae]r\w*)\b",
    re.I,
)
_AGE_EXPR = re.compile(r"\b(\d{1,2})\s+ya[sş](?:[ıi]ndayken|[ıi]nda|[ıi]mdayken|[ıi]m)?\b", re.I)

_DECADE_WORDS: dict[str, int] = {
    "elliler": 1955,
    "altmışlar": 1965,
    "yetmişler": 1975,
    "seksenler": 1985,
    "doksanlar": 1995,
}

_MILESTONE_OFFSETS: list[tuple[re.Pattern[str], int, str]] = [
    (re.compile(r"askere\s+gitmeden", re.I), 19, "askere gitmeden önce"),
    (re.compile(r"askerden\s+(?:dön|sonra|gel)", re.I), 22, "askerden döndükten sonra"),
    (re.compile(r"\b(?:askerlik|askerde)\b", re.I), 21, "askerlik dönemi"),
    (
        re.compile(r"(?:k[ıi]z[ıi]m|o[gğ]lum|[çc]ocu[gğ]um)\s+do[gğ]madan", re.I),
        25,
        "çocuk doğmadan önce",
    ),
    (
        re.compile(r"(?:k[ıi]z[ıi]m|o[gğ]lum|[çc]ocu[gğ]um)\s+do[gğ]", re.I),
        27,
        "çocuk doğduktan sonra",
    ),
    (re.compile(r"\b(?:evlen|d[üu][gğ][üu]n)\w*", re.I), 24, "evlilik dönemi"),
    (re.compile(r"\b(?:ilkokul|[çc]ocukken|[çc]ocuklu[gğ]um)\w*", re.I), 8, "çocukluk dönemi"),
    (re.compile(r"\bortaokul\w*", re.I), 13, "ortaokul dönemi"),
    (re.compile(r"\blise\w*", re.I), 16, "lise dönemi"),
    (re.compile(r"\b[üu]niversite\w*", re.I), 20, "üniversite dönemi"),
    (re.compile(r"\bemekli\w*", re.I), 58, "emeklilik dönemi"),
]

_STREET_RE = re.compile(
    r"\b[A-Za-zÇĞİÖŞÜçğıöşü0-9'-]+\s+"
    r"(?:Mahallesi|Mah\.|Sokağı|Sokaği|Sokak|Sok\.|Sk\.|Caddesi|Cadde|Cad\.|Bulvarı|Bulvari|Blv\.|"
    r"Apartmanı|Apartmani|Apt\.|Sitesi)(?=$|[\s,;:.!?)\]])",
    re.I,
)
_DOOR_RE = re.compile(r"\b(?:No|Daire|Kat|Blok|D)\s*[:.]?\s*\d+(?:/\d+)?\b", re.I)
_POSTAL_RE = re.compile(r"\b\d{5}\b")
_ADDR_TOKEN_RE = re.compile(r"\[ADRES\]")


def _norm_tr(text: str) -> str:
    return text.replace("İ", "i").replace("I", "ı").lower()


def infer_era_year(text: str, birth_year: int | None) -> tuple[int | None, str]:
    """Infer an approximate year and era label from explicit or relative Turkish expressions."""
    if not text:
        return None, ""

    low = _norm_tr(text)

    m_dec = _DECADE_SHORT.search(low)
    if m_dec:
        base = 1900 + int(m_dec.group(1))
        span = m_dec.group(0)
        if "baş" in span:
            return base + 2, f"{base}'lerin başı"
        if "son" in span:
            return base + 8, f"{base}'lerin sonu"
        return base + 5, f"{base}'lar"

    m_year = _EXPLICIT_YEAR.search(text)
    if m_year:
        y = int(m_year.group(1))
        return y, f"{y}"

    for word, mid_year in _DECADE_WORDS.items():
        if word in low:
            decade = (mid_year // 10) * 10
            return mid_year, f"{decade}'lar"

    if birth_year is not None:
        m_age = _AGE_EXPR.search(low)
        if m_age:
            age = int(m_age.group(1))
            if 3 <= age <= 95:
                y = birth_year + age
                return y, f"{(y // 10) * 10}'lar ({y} civarı)"

        for pat, offset, label in _MILESTONE_OFFSETS:
            if pat.search(low):
                y = birth_year + offset
                return y, f"{(y // 10) * 10}'lar ({label}, ~{y})"

    return None, ""


def sanitize_place(place: str, hometown: str | None = None) -> str:
    """Keep place strictly at district/city level; strip street, building, and door details."""
    cleaned = place or ""
    cleaned = _ADDR_TOKEN_RE.sub("", cleaned)
    cleaned = _STREET_RE.sub("", cleaned)
    cleaned = _DOOR_RE.sub("", cleaned)
    cleaned = _POSTAL_RE.sub("", cleaned)
    parts = [p.strip(" ,.;:-") for p in cleaned.split(",")]
    parts = [p for p in parts if p]
    result = ", ".join(parts)
    if not result and hometown:
        return sanitize_place(hometown, None)
    return result


def era_negatives(
    year: int | None,
    place: str = "",
    is_indoor: bool = False,
    extra_negatives: tuple[str, ...] = (),
) -> str:
    """Build era- and place-aware negative prompt constraints to prevent anachronisms."""
    items: list[str] = []
    if is_indoor:
        if year is None or year < 1990:
            items.extend(
                [
                    "no smartphones",
                    "no flat-screen TVs",
                    "no LED strip lights",
                    "no modern plastic gadgets",
                    "no split AC units",
                    "no modern LED bulbs",
                ]
            )
        else:
            items.extend(
                [
                    "no smartphones",
                    "no flat-screen TVs",
                    "no LED strip lights",
                    "no modern plastic gadgets",
                ]
            )
    else:
        if year is None:
            items.extend(["no smartphones", "no modern plastic signs", "no modern cars"])
        elif year < 1970:
            items.extend(
                [
                    "no modern buses",
                    "no plastic backlit signs",
                    "no LED screens",
                    "no smartphones",
                    "no modern cars or SUVs",
                    "no split AC units",
                    "no plastic monoblock chairs",
                ]
            )
        elif year < 1990:
            items.extend(
                [
                    "no smartphones",
                    "no LED billboards",
                    "no modern SUVs or electric cars",
                    "no split AC units",
                    "no plastic monoblock chairs",
                ]
            )
        else:
            items.extend(["no smartphones", "no flat-screen TVs", "no modern electric cars"])

        profile, _, _, extra_nyb = lookup_era_profile(place, year)
        items = [*extra_negatives, *extra_nyb, *items]
        if profile:
            items.extend(profile.negative_items)
            items.extend(profile.not_yet_built)

    if is_indoor and extra_negatives:
        items = [*extra_negatives, *items]

    deduped: list[str] = []
    seen: set[str] = set()
    for item in items:
        clean = item.strip()
        bare = clean[3:].strip() if clean.lower().startswith("no ") else clean
        norm = bare.lower()
        if norm and norm not in seen:
            seen.add(norm)
            deduped.append(f"no {bare}")

    ban_text = ", ".join(deduped[:12])
    return f"{BASE_NEGATIVE} Strict era exclusions: {ban_text}."
