"""Anı kartı ve dönem araştırması.

Görüşmeden gelen parçalar tek bir sahne kartına dönüşür. Kart eksik detayları da söyler:
aile üyesi bir sonraki sohbette bu soruları sorar, cevaplar yeni girdi olur, kart yenilenir.
"""

from app.core import store
from app.integrations.web import wikipedia
from app.pipeline.llm import ask, parse_json
from app.privacy.text import assert_clean, redact
from app.schemas.models import Egress, MemoryCard, Person, Research

CARD_SYSTEM = (
    "Aile büyüklerinin anlattığı anıları dinleyen sıcak bir anı derleyicisi ve görsel yönetmensin. "
    "Kişinin anlattıklarına sadık kalırsın; anlatılmayan bir olayı eklemezsin. Sadece geçerli JSON döndür."
)

CARD_SCHEMA = """{
 "title": "anının kısa Türkçe adı",
 "era_year": yıl (sayı) ya da null,
 "era_label": "ör. 1960'ların sonu",
 "place": "genel yer, ör. 'İstanbul, Kadıköy iskelesi' (açık adres yok)",
 "season": "", "time_of_day": "",
 "scene": "sahnenin 1-2 cümlelik Türkçe özeti",
 "people": [{"role": "[KİŞİ] ya da rol (baba, arkadaş...)", "age": "o anki yaklaşık yaş", "look": "giysi ve görünüm, İngilizce"}],
 "action": "", "objects": ["önemli eşyalar"],
 "sensory": {"light": "İngilizce", "weather": "İngilizce", "sounds": "Türkçe", "smells": "Türkçe", "colors": "İngilizce"},
 "emotion": "anının duygusu",
 "moments": [{"caption": "Türkçe kısa", "visual_en": "görsel modeli için zengin İngilizce sahne tarifi; kişileri İngilizce rol kelimeleriyle yaz (the boy, his father), köşeli parantezli jeton kullanma", "motion_en": "6 saniyelik yavaş hareket, İngilizce"}],
 "follow_up_questions": ["bir torunun ya da çocuğun aile büyüğüne sorabileceği 3 nazik, açık uçlu soru; duyusal detaya yönelik"],
 "search_queries": ["yer + dönem araştırma sorguları, isim içermez, en fazla 3"],
 "narration": "kişiye ikinci tekil şahısla seslenen, en fazla 35 kelimelik sıcak Türkçe anlatım. İsim ve jeton kullanma, rollerle konuş (baban, annen...)",
 "music_en": "döneme ve yere uygun enstrümantal müzik tarifi, İngilizce",
 "ambient_en": "sahnenin ortam sesleri, İngilizce, ör. 'seagulls, ferry horn, gentle waves'"
}"""


def _context(person: Person | None) -> str:
    if not person:
        return ""
    bits = []
    if person.birth_year:
        bits.append(f"[KİŞİ] yaklaşık {person.birth_year // 5 * 5} civarında doğdu")
    if person.hometown:
        bits.append(f"memleketi {redact(person.hometown, person).text}")
    return ("Bağlam: " + ", ".join(bits) + ".") if bits else ""


def _check_card(value: object, person: Person | None, path: str = "kart") -> None:
    """Model çıkışındaki tüm metinleri kalıcı kayıttan ve sonraki dış çağrıdan önce tara."""
    if isinstance(value, str):
        try:
            assert_clean(value, person)
        except ValueError as exc:
            raise ValueError(
                f"Anı kartında maskelenmemiş bilgi bulundu ({path}). Kartı yeniden oluşturun."
            ) from exc
    elif isinstance(value, dict):
        for key, child in value.items():
            _check_card(child, person, f"{path}.{key}")
    elif isinstance(value, list):
        for i, child in enumerate(value):
            _check_card(child, person, f"{path}[{i}]")


async def build_card(memory_id: str, person: Person | None) -> MemoryCard:
    m = store.get_memory(memory_id)
    assert m is not None
    fragments = "\n".join(
        f"- ({i.kind}) {i.redacted_text}"
        for i in m.inputs
        if i.redacted_text and i.speaker != "facilitator"
    )
    if not fragments:
        raise ValueError("Önce en az bir girdi ekleyin")
    prompt = (
        f"{_context(person)}\nGörüşmeden gelen anı parçaları:\n{fragments}\n\n"
        "Bunları tek bir anı sahnesinde birleştir. 1-3 an (moments) çıkar: aynı anının farklı kareleri. "
        f"Şema:\n{CARD_SCHEMA}"
    )
    out = await ask(memory_id, prompt, CARD_SYSTEM, "Anı kartı çıkarma", person)
    card = MemoryCard.model_validate(parse_json(out))
    card.moments = card.moments[:3]
    _check_card(card.model_dump(), person)
    async with store.mutate(memory_id) as mm:
        mm.card = card
        mm.title = card.title or mm.title
    return card


RESEARCH_SYSTEM = (
    "Görsel araştırmacısın. Verilen kaynaklardan bir dönemin ve yerin görsel detaylarını çıkarırsın. "
    "Kaynakta olmayanı uydurmazsın. Sadece geçerli JSON döndür."
)


async def research(memory_id: str, person: Person | None) -> Research:
    m = store.get_memory(memory_id)
    assert m is not None and m.card is not None
    card = m.card
    queries = [redact(q, person).text for q in card.search_queries][:3]
    if not queries and card.place:
        queries = [f"{card.place} {card.era_label}"]
    sources = []
    if queries and (person is None or person.consent.research):
        for q in queries:
            assert_clean(q, person)
        async with store.mutate(memory_id) as mm:
            mm.egress.append(
                Egress(
                    at=store.now(),
                    endpoint="wikipedia.org (tr, en)",
                    purpose="Dönem ve yer araması",
                    preview=" | ".join(queries),
                )
            )
        sources = await wikipedia.research(queries)
    corpus = "\n\n".join(f"[{s.title}] {s.extract}" for s in sources)[:7000]
    # Kaynakta yakınlarla aynı adı taşıyan biri geçebilir (ör. "Hüsnü"); göndermeden maskele
    corpus = redact(corpus, person).text
    prompt = (
        f"Anı: {card.scene} Yer: {card.place}. Dönem: {card.era_label or card.era_year}.\n"
        f"Kaynaklar:\n{corpus or '(kaynak bulunamadı, genel dönem bilgisini kullan ve bunu belirt)'}\n\n"
        'Şema: {"era_notes_en": "görsel modeli için 2-4 cümle İngilizce dönem detayı: giyim, araçlar, '
        'mimari, eşyalar, renkler", "era_notes_tr": "aynı bilginin 2-3 cümle Türkçe özeti"}'
    )
    out = await ask(memory_id, prompt, RESEARCH_SYSTEM, "Dönem ve yer araştırması", person, 0.2)
    data = parse_json(out)
    res = Research(
        queries=queries,
        sources=sources,
        # Dönem notunda yakınla aynı adlı bir şey geçebilir (ör. "Murat 124" araba); maskele
        era_notes_en=redact(data.get("era_notes_en", ""), person).text,
        era_notes_tr=redact(data.get("era_notes_tr", ""), person).text,
    )
    async with store.mutate(memory_id) as mm:
        mm.research = res
    return res
