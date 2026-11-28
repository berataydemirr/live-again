"""Metin maskeleme. Dışarı giden her metin buradan geçer.

Kural: şüphede maskele. Fazla maskelemek az maskelemekten iyidir.
Kişi kasasındaki isimler geri açılabilir jetonlara çevrilir; arayüz yerelde gerçek isimleri gösterir.
"""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from app.core.config import get_settings
from app.privacy import ner
from app.schemas.models import Finding, Person

TR_UPPER = "A-ZÇĞİÖŞÜ"
TR_LOWER = "a-zçğıöşü"
WORD = f"[{TR_UPPER}{TR_LOWER}]+"
PROPER = rf"[{TR_UPPER}][{TR_LOWER}]+"
PROPER_PHRASE = rf"(?:{PROPER} ){{1,3}}"
CASE_ENDING = (
    r"(?:l[ae]r(?:[ıiuü]n|[ıiuü]n[ıiuü]|[ıiuü]nd[ae]n?|[ıiuü]y?l[ae]|d[ae]n?|[ae]|[ıiuü])?"
    r"|n[ıiuü]n|[ıiuü]n|[dt][ae]n?|y[aeıiuü]|[ıiuü]|[ae]|[iyı]l[ae])"
)
ROLE_LABELS = frozenset(
    "ANNE ANNESİ BABA BABASI EŞ EŞİ KIZI OĞLU ÇOCUĞU KARDEŞİ AĞABEYİ ABİSİ ABLASI "
    "DEDESİ NİNESİ ANNEANNESİ BABAANNESİ BÜYÜKANNESİ BÜYÜKBABASI TEYZESİ HALASI "
    "AMCASI DAYISI YEĞENİ KUZENİ TORUNU ARKADAŞI KOMŞUSU ÖĞRETMENİ İŞ_ARKADAŞI".split()
)


def _tckn_valid(n: str) -> bool:
    d = [int(c) for c in n]
    if d[0] == 0:
        return False
    d10 = ((sum(d[0:9:2]) * 7) - sum(d[1:8:2])) % 10
    return d10 == d[9] and sum(d[:10]) % 10 == d[10]


# (tür, desen, yerine). Sıra önemli: uzun ve özel desenler önce.
PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("e-posta", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[E-POSTA]"),
    ("IBAN", re.compile(r"\bTR\d{2}(?:\s?\d{4}){5}\s?\d{2}\b", re.I), "[IBAN]"),
    (
        "telefon",
        re.compile(
            r"(?<![\d+])(?:(?:0090|\+?90|0)[ .-]*)?(?:\([2-5]\d{2}\)|[2-5]\d{2})[ .-]*\d{3}[ .-]*\d{2}[ .-]*\d{2}(?!\d)"
        ),
        "[TELEFON]",
    ),
    ("pasaport/belge no", re.compile(r"(?<![A-Za-z0-9])[A-Z]{1,2}\d{7,8}(?!\d)"), "[BELGE]"),
    ("kimlik/numara", re.compile(r"(?<!\d)\d{11}(?!\d)"), "[NUMARA]"),
    ("kimlik/numara", re.compile(r"(?<!\d)(?:\d[ .-]{0,2}){10}\d(?!\d)"), "[NUMARA]"),
    ("plaka", re.compile(r"\b(?:0[1-9]|[1-7]\d|8[01])\s?[A-Z]{1,3}\s?\d{2,4}\b"), "[PLAKA]"),
    (
        "adres",
        re.compile(
            rf"\b{WORD}\s+(?:Mahallesi|Mah\.|Sokağı|Sokak|Sok\.|Sk\.|Caddesi|Cad\.|Bulvarı|"
            rf"Apartmanı|Apt\.|Sitesi)",
            re.I,  # "ATATÜRK CADDESİ", "atatürk caddesi"
        ),
        "[ADRES]",
    ),
    (
        "adres",
        re.compile(rf"\b{PROPER_PHRASE}(?:Mahallesi|Sokağı|Caddesi|Bulvarı|Apartmanı|Sitesi)\b"),
        "[ADRES]",
    ),
    (
        "kurum",
        re.compile(
            rf"\b{PROPER_PHRASE}(?:İlkokulu|Ortaokulu|Lisesi|Okulu|Fabrikası|Atölyesi|Şirketi)\b"
        ),
        "[KURUM]",
    ),
    ("köy", re.compile(rf"\b{PROPER_PHRASE}Köyü\b"), "[KÖY]"),
    ("lakap", re.compile(rf"\b(?:Topal|Kara|Sarı|Uzun|Küçük) {PROPER}\b"), "[LAKAP]"),
    ("adres", re.compile(r"\b(?:No|Daire|D)\s*[:.]?\s*\d+(?:/\d+)?\b", re.I), "[ADRES]"),
    # Uygulama sağlık bilgisi istemez; kullanıcı yazarsa dışarı gitmesin (özel nitelikli veri)
    (
        "sağlık bilgisi",
        re.compile(
            rf"\b(?:alzheimer|demans|bunama|parkinson|kanser|tümör|felç|epilepsi|"
            rf"şizofreni|depresyon|diyabet|şeker hastalığı|kemoterapi|diyaliz|"
            rf"tanı(?:sı)? (?:kondu|aldı)|teşhis(?:i)? (?:kondu|aldı))[{TR_LOWER}]*",
            re.I,
        ),
        "[SAĞLIK]",
    ),
]

DATE = re.compile(
    r"\b\d{1,2}(?:[./-]\d{1,2}[./-]|\s+(?:ocak|şubat|mart|nisan|mayıs|haziran|temmuz|ağustos|eylül|ekim|kasım|aralık)\s+)(\d{4})\b",
    re.I,
)
HONORIFIC = re.compile(
    rf"\b([{TR_UPPER}][{TR_LOWER}]+)\s+(Bey|Hanım|Efendi|Abla|Abi|Ağabey|Teyze|Amca|Dayı|Hala|"
    rf"Enişte|Yenge|Hoca|Usta)\b"
)
PLACEHOLDERS = {rep for _, _, rep in PATTERNS} | {
    "[KİŞİ]",
    "[GİZLİ]",
    "[İSİM]",
    *(f"[{role}]" for role in ROLE_LABELS),
}


def _protect_token(m: re.Match[str]) -> str:
    if m[0] in PLACEHOLDERS or re.fullmatch(r"\[(?:İSİM|YAKIN)-[1-9]\d{0,5}\]", m[0]):
        return "·" * len(m[0])
    return m[0]


@dataclass
class Mask:
    start: int
    end: int
    kind: str
    token: str
    local: str = ""


@dataclass
class Redaction:
    text: str
    tokens: dict[str, str] = field(default_factory=dict)  # jeton -> gerçek değer
    counts: Counter[str] = field(default_factory=Counter)
    spans: list[Mask] = field(default_factory=list)

    @property
    def findings(self) -> list[Finding]:
        return [Finding(type=k, count=v) for k, v in self.counts.items()]


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


def tr_lower(s: str) -> str:
    return s.replace("İ", "i").replace("I", "ı").lower()


def _tr_ci_pattern(text: str) -> str:
    """Türkçe İ/i ve I/ı eşleşmesini eksiksiz sağlayan regex deseni üretir."""
    out: list[str] = []
    for ch in text:
        if ch in ("i", "İ"):
            out.append("[iİ]")
        elif ch in ("ı", "I"):
            out.append("[ıI]")
        elif ch.isalpha():
            lo = tr_lower(ch)
            up = tr_upper(ch)
            out.append(f"[{re.escape(lo)}{re.escape(up)}]" if lo != up else re.escape(ch))
        else:
            out.append(re.escape(ch))
    return "".join(out)


def _name_variants(full: str) -> list[str]:
    parts = [p for p in full.split() if len(p) > 1 and p.isalpha()]  # "19" gibi sayılar isim değil
    out = [full.strip()] if full.strip() else []
    out += [p for p in parts if p not in out]
    return sorted(out, key=len, reverse=True)


def person_tokens(person: Person | None) -> list[tuple[str, str]]:
    """(gerçek isim, jeton) çiftleri. En uzun isim önce eşleşsin."""
    if not person:
        return []
    pairs: list[tuple[str, str]] = []
    for v in _name_variants(person.display_name):
        pairs.append((v, "[KİŞİ]"))
    for index, r in enumerate(person.relatives, 1):
        role = tr_upper(r.role.strip()).replace(" ", "_")
        # Serbest rol alanına bir isim veya numara yazılmışsa onu jetona taşımayalım.
        token = f"[{role}]" if role in ROLE_LABELS else f"[YAKIN-{index}]"
        for v in _name_variants(r.name):
            pairs.append((v, token))
    for t in person.sensitive_terms:
        if t.strip():
            pairs.append((t.strip(), "[GİZLİ]"))
    return sorted(pairs, key=lambda p: len(p[0]), reverse=True)


def _fold(name: str) -> str:
    letters = unicodedata.normalize("NFD", name.casefold().replace("ı", "i"))
    return "".join(c for c in letters if not unicodedata.combining(c))


def _near_name(word: str, name: str) -> bool:
    """Kasa adında tek yazım farkı. Kısa adlara ve farklı baş harflere uygulanmaz."""
    if word == name:
        return True
    if word[:1] != name[:1] or abs(len(word) - len(name)) > 1:
        return False
    if len(word) == len(name):
        diff = [i for i, (a, b) in enumerate(zip(word, name, strict=True)) if a != b]
        if len(diff) == 1:
            return True
        # Yan yana iki harfin yer değiştirmesi: "Hüesyin"
        i = diff[0] if len(diff) == 2 else -1
        return diff == [i, i + 1] and word[i] == name[i + 1] and word[i + 1] == name[i]
    short, long = sorted((word, name), key=len)
    offset = next(
        (i for i, (a, b) in enumerate(zip(short, long, strict=False)) if a != b), len(short)
    )
    return short[offset:] == long[offset + 1 :]


# Görünmez karakterler ("Hü​seyin") ve yön işaretleri desenleri bölmesin
_INVISIBLE = re.compile("[­​-‏‪-‮⁠-⁤﻿]")


def normalize(text: str) -> str:
    """NFC'ye çevirir ("u" + birleşen nokta -> "ü") ve görünmez karakterleri atar."""
    return _INVISIBLE.sub("", unicodedata.normalize("NFC", text))


def redact(text: str, person: Person | None = None) -> Redaction:
    # Her bulgu özgün metnin konumunu taşır. Sonraki kurallar jetonların içine yazmaz.
    text = normalize(text)
    r = Redaction(text=text)
    pairs = person_tokens(person)
    source = re.sub(r"\[[^\[\]\n]+\]", _protect_token, text)
    candidates: list[Mask] = []
    for real, token in pairs:
        # Dökümde özel adla ek arasındaki kesme işareti düşebilir; Türkçe İ/i ve I/ı korunur.
        pat = re.compile(
            rf"(?<![{TR_LOWER}{TR_UPPER}]){_tr_ci_pattern(real)}(?={CASE_ENDING}?(?![{TR_LOWER}{TR_UPPER}]))",
        )
        candidates.extend(Mask(*m.span(), "isim (kasa)", token, real) for m in pat.finditer(source))

    for kind, pat, rep in PATTERNS:
        for m in pat.finditer(source):
            category = kind
            if kind == "kimlik/numara":
                digits = re.sub(r"\D", "", m[0])
                category = "TC kimlik" if _tckn_valid(digits) else "11 haneli numara"
            candidates.append(Mask(*m.span(), category, rep))
    for m in DATE.finditer(source):
        candidates.append(Mask(*m.span(), "tam tarih", f"{m[1]} yılı"))

    seen: dict[str, str] = {}
    for m in HONORIFIC.finditer(source):
        name = m[1]
        # Kadıköy Usta gibi yer adları. Kasaya girilmiş bir isim yukarıda yine maskelenir.
        if m[2] == "Usta" and name.lower().endswith("köy"):
            continue
        token = seen.setdefault(name, f"[İSİM-{len(seen) + 1}]")
        candidates.append(Mask(*m.span(1), "isim (hitap)", token, name))

    spoken = [
        (_fold(real), real, token)
        for real, token in pairs
        if real.isalpha() and len(real) >= 5 and token != "[GİZLİ]"
    ]
    for m in re.finditer(WORD, source):
        if len(m[0]) < 4:
            continue
        word = _fold(m[0])
        for folded, real, token in spoken:
            # Sevgi/küçültme eki: "Hüseyinciğim", "Fatmacım"
            suffixed = word.startswith(folded) and len(word) - len(folded) <= 6
            if suffixed or _near_name(word, folded):
                # Ekli halde yalnız isim kısmı maskelenir: "[BABASI]ciğim"
                end = m.start() + len(folded) if suffixed and word != folded else m.end()
                candidates.append(Mask(m.start(), end, "isim (yakın yazım)", token, real))
                break

    directory = get_settings().local_privacy_models
    if directory is not None and re.search(WORD, source):
        for start, end in ner.person_spans(source, directory):
            # Türkçe model, kartın sabit biçim talimatındaki JSON terimini kişi sanabiliyor.
            # Kasa ve diğer desenler bu terim için de uygulanmış durumda.
            if source[start:end] != "JSON":
                candidates.append(Mask(start, end, "isim (yerel NER)", "[İSİM]"))

    # İç içe bulgularda uzun olan, aynı aralıkta kasa eşleşmesi öncelikli.
    # Kısmen kesişen iki bulguda PII olmayan kategori (adres/kurum/köy/lakap) PII'ı yutmasın.
    _non_pii_kinds = {"tam tarih", "adres", "kurum", "köy", "lakap"}
    for mask in sorted(candidates, key=lambda x: (x.start, -x.end)):
        if r.spans and mask.start < r.spans[-1].end:
            prev = r.spans[-1]
            prev.end = max(prev.end, mask.end)
            if prev.kind in _non_pii_kinds and mask.kind not in _non_pii_kinds:
                prev.kind = mask.kind
                prev.token = mask.token
                prev.local = mask.local
        else:
            r.spans.append(mask)
    chunks = []
    last = 0
    for mask in r.spans:
        chunks.extend((text[last : mask.start], mask.token))
        r.counts[mask.kind] += 1
        if mask.local:
            r.tokens.setdefault(mask.token, mask.local)
        last = mask.end
    r.text = "".join([*chunks, text[last:]])
    return r


def restore(text: str, tokens: dict[str, str]) -> str:
    """Jetonları yerelde gerçek değerlere geri çevirir. Sadece arayüz için."""
    for token, real in sorted(tokens.items(), key=lambda t: len(t[0]), reverse=True):
        text = text.replace(token, real)
    return text


def assert_clean(text: str, person: Person | None) -> None:
    """Son kontrol: kasadaki bir isim ya da kalıplı veri hâlâ duruyorsa gönderimi durdurur.

    "adres", "kurum", "köy" ve "lakap" bu kontrolde sayılmaz: kullanıcı girdisi girişte aynı
    kalıplarla zaten maskelenir; burada yakalananlar kamuya açık kaynaktan (Wikipedia, dönem
    notları) gelen "İstiklal Caddesi", "Galatasaray Lisesi" gibi adlardır.
    """
    again = redact(text, person)
    leaked = {
        k: v
        for k, v in again.counts.items()
        if k not in ("tam tarih", "adres", "kurum", "köy", "lakap")
    }
    if leaked:
        raise ValueError(f"Maskelenmemiş kişisel veri bulundu, gönderim durduruldu: {leaked}")
