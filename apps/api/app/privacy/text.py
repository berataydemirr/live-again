"""Metin maskeleme. Dışarı giden her metin buradan geçer.

Kural: şüphede maskele. Fazla maskelemek az maskelemekten iyidir.
Kişi kasasındaki isimler geri açılabilir jetonlara çevrilir; arayüz yerelde gerçek isimleri gösterir.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

from app.schemas.models import Finding, Person

TR_UPPER = "A-ZÇĞİÖŞÜ"
TR_LOWER = "a-zçğıöşü"
WORD = f"[{TR_UPPER}{TR_LOWER}]+"
SUFFIX = f"(?:['’][{TR_LOWER}]+)?"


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
            r"(?<!\d)(?:\+90[\s-]?|0)?\(?[2-5]\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}(?!\d)"
        ),
        "[TELEFON]",
    ),
    ("pasaport/belge no", re.compile(r"(?<![A-Za-z0-9])[A-Z]{1,2}\d{7,8}(?!\d)"), "[BELGE]"),
    ("kimlik/numara", re.compile(r"(?<!\d)\d{11}(?!\d)"), "[NUMARA]"),
    ("plaka", re.compile(r"\b(?:0[1-9]|[1-7]\d|8[01])\s?[A-Z]{1,3}\s?\d{2,4}\b"), "[PLAKA]"),
    (
        "adres",
        re.compile(
            rf"\b{WORD}\s+(?:Mahallesi|Mah\.|Sokağı|Sokak|Sok\.|Sk\.|Caddesi|Cad\.|Bulvarı|"
            rf"Apartmanı|Apt\.|Sitesi)",
        ),
        "[ADRES]",
    ),
    ("adres", re.compile(r"\b(?:No|Daire|D)\s*[:.]?\s*\d+(?:/\d+)?\b"), "[ADRES]"),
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

DATE = re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-](\d{4})\b")
HONORIFIC = re.compile(
    rf"\b([{TR_UPPER}][{TR_LOWER}]+)\s+(Bey|Hanım|Efendi|Abla|Abi|Ağabey|Teyze|Amca|Dayı|Hala|"
    rf"Enişte|Yenge|Hoca|Usta)\b"
)


@dataclass
class Redaction:
    text: str
    tokens: dict[str, str] = field(default_factory=dict)  # jeton -> gerçek değer
    counts: Counter[str] = field(default_factory=Counter)

    @property
    def findings(self) -> list[Finding]:
        return [Finding(type=k, count=v) for k, v in self.counts.items()]


def tr_upper(s: str) -> str:
    return s.replace("i", "İ").replace("ı", "I").upper()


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
    for r in person.relatives:
        token = "[" + tr_upper(r.role.strip()).replace(" ", "_") + "]"
        for v in _name_variants(r.name):
            pairs.append((v, token))
    for t in person.sensitive_terms:
        if t.strip():
            pairs.append((t.strip(), "[GİZLİ]"))
    return sorted(pairs, key=lambda p: len(p[0]), reverse=True)


def redact(text: str, person: Person | None = None) -> Redaction:
    r = Redaction(text=text)
    s = text

    # 1) Kasadaki isimler -> geri açılabilir jetonlar
    for real, token in person_tokens(person):
        # Jeton içini ([KİŞİ], [BABASI]) isim sanma: köşeli parantez sınırı da kelime sınırıdır
        pat = re.compile(
            rf"(?<![{TR_LOWER}{TR_UPPER}\[_]){re.escape(real)}(?![{TR_LOWER}{TR_UPPER}\]_])", re.I
        )
        s, n = pat.subn(token, s)
        if n:
            r.tokens.setdefault(token, real)
            r.counts["isim (kasa)"] += n

    # 2) Kalıplı kişisel veriler
    for kind, pat, rep in PATTERNS:

        def _sub(m: re.Match[str], kind: str = kind, rep: str = rep) -> str:
            k = kind
            if kind == "kimlik/numara":
                k = "TC kimlik" if _tckn_valid(m.group(0)) else "11 haneli numara"
            r.counts[k] += 1
            return rep

        s = pat.sub(_sub, s)

    # 3) Tam tarih -> sadece yıl (doğum tarihi gibi kesin tarihler gitmesin)
    def _date(m: re.Match[str]) -> str:
        r.counts["tam tarih"] += 1
        return f"{m.group(1)} yılı"

    s = DATE.sub(_date, s)

    # 4) Kasada olmayan ama hitapla geçen isimler ("Ayşe Teyze") -> [İSİM-n] + hitap
    seen: dict[str, str] = {}

    def _hon(m: re.Match[str]) -> str:
        name = m.group(1)
        if name not in seen:
            seen[name] = f"[İSİM-{len(seen) + 1}]"
            r.tokens[seen[name]] = name
        r.counts["isim (hitap)"] += 1
        return f"{seen[name]} {m.group(2)}"

    s = HONORIFIC.sub(_hon, s)

    r.text = s
    return r


def restore(text: str, tokens: dict[str, str]) -> str:
    """Jetonları yerelde gerçek değerlere geri çevirir. Sadece arayüz için."""
    for token, real in sorted(tokens.items(), key=lambda t: len(t[0]), reverse=True):
        text = text.replace(token, real)
    return text


def assert_clean(text: str, person: Person | None) -> None:
    """Son kontrol: kasadaki bir isim ya da kalıplı veri hâlâ duruyorsa gönderimi durdurur.

    "adres" bu kontrolde sayılmaz: kullanıcının adresi girişte aynı kalıpla zaten maskelenir;
    burada yakalanan sokak adları kamuya açık kaynaktan (Wikipedia, dönem notları) gelir.
    """
    again = redact(text, person)
    leaked = {k: v for k, v in again.counts.items() if k not in ("tam tarih", "adres")}
    if leaked:
        raise ValueError(f"Maskelenmemiş kişisel veri bulundu, gönderim durduruldu: {leaked}")
