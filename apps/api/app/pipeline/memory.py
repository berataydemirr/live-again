"""Anı kartı ve dönem araştırması.

Görüşmeden gelen parçalar tek bir sahne kartına dönüşür. Kart eksik detayları da söyler:
aile üyesi bir sonraki sohbette bu soruları sorar, cevaplar yeni girdi olur, kart yenilenir.
"""

import asyncio
import tempfile
from pathlib import Path

from app.core import store
from app.integrations.fal import client
from app.integrations.web import period_sources, wikipedia
from app.pipeline import era
from app.pipeline.era_glossary import lookup_era_profile, lookup_setting_pack, nearest_decade
from app.pipeline.llm import ask, look, parse_json
from app.privacy.text import assert_clean, redact
from app.schemas.models import Egress, MemoryCard, Moment, Person, Research, Source

CARD_SYSTEM = (
    "Aile büyüklerinin anlattığı anıları dinleyen sıcak bir anı derleyicisi ve görsel yönetmensin. "
    "Kişinin anlattıklarına sadık kalırsın; anlatılmayan bir olayı eklemezsin. Sadece geçerli JSON döndür."
)

CARD_SCHEMA = """{
 "title": "anının kısa Türkçe adı (kişi adı, soyadı, hitap ve tam tarih içermez)",
 "era_year": yıl (sayı) ya da null,
 "era_label": "ör. 1960'ların sonu",
 "place": "genel yer, ör. 'İstanbul, Kadıköy iskelesi' (açık adres yok)",
 "season": "", "time_of_day": "",
 "scene": "sahnenin 1-2 cümlelik Türkçe özeti",
 "people": [{"role": "sahnedeki diğer kişiler (baba, arkadaş...; [KİŞİ] kadrajda yer almaz)", "age": "o anki yaklaşık yaş", "look": "giysi ve görünüm, İngilizce"}],
 "action": "", "objects": ["önemli eşyalar"],
 "sensory": {"light": "İngilizce", "weather": "İngilizce", "sounds": "Türkçe", "smells": "Türkçe", "colors": "İngilizce"},
 "emotion": "anının duygusu",
 "moments": [{"caption": "Türkçe kısa", "visual_en": "görsel modeli için birinci kişi bakış açısından (kişinin kendi gözünden, kişi kadrajda görünmeden) zengin İngilizce sahne tarifi; diğer kişileri arkadan, yan profilden veya uzaktan tarif et, eller, eşyalar ve çevreye odaklan, yüzleri keskinleştirme; tabela, marka veya bina üzerindeki yazıları birebir harf/kelime olarak yazma (sadece soluk siluet veya okunaksız eski tabela de); İngilizce rol kelimeleriyle yaz (his father, a friend), köşeli parantezli jeton kullanma; kişinin kendi ayaklarını, ayakkabılarını veya bacaklarını aşağı bakarak tarif etme; göz hizasından ileriye bakan gerçekçi bir açı yaz", "motion_en": "6 saniyelik birinci kişi bakış açısıyla yerçekimine ve gerçekçi fiziğe uygun yavaş hareket; uçma/süzülme yok, insanlar doğal adımlarla yürür veya yerinde durur, İngilizce"}],
 "follow_up_questions": ["bir torunun ya da çocuğun aile büyüğüne sorabileceği 3 nazik, açık uçlu soru; yer, kişiler, olaylar ve görsel ayrıntılara yönelik; koku sorma"],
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


def _coerce_card_dict(raw: dict[str, object]) -> dict[str, object]:
    """LLM çıktısındaki None alanları ve metin olarak dönen sayıları temizler."""
    cleaned = {k: v for k, v in raw.items() if v is not None}
    ey = cleaned.get("era_year")
    if isinstance(ey, str):
        digits = ey.strip()
        cleaned["era_year"] = int(digits) if digits.isdigit() else None
    return cleaned


async def build_card(memory_id: str, person: Person | None) -> MemoryCard:
    m = store.get_memory(memory_id)
    if m is None:
        raise ValueError("Anı bulunamadı")
    fragments = "\n".join(
        f"- ({i.kind}) " + ("\n".join(c.summary for c in i.candidates) or i.redacted_text)
        for i in m.inputs
        if i.redacted_text and i.speaker != "facilitator"
    )
    if not fragments:
        raise ValueError("Önce en az bir girdi ekleyin")
    input_word_count = len(fragments.split())
    sparse_directive = ""
    if input_word_count < 25:
        sparse_directive = (
            "\n- KISA GİRDİ ZENGİNLEŞTİRMESİ: Girdi çok kısa olduğu için paylaşılan tarihsel çevreyi "
            "(dönemin mimarisi, zemin/iç mekan dokusu, doğal ışık, mevsimsel renk paleti) sahneye uygun biçimde "
            "zenginleştir; sensory.light, sensory.colors ve sensory.weather alanlarını boş bırakma. "
            "Ancak anlatılmayan kişisel detayları (özel eşya, kıyafet rengi, yeni olay) uydurma; "
            "varsa diğer kişileri arkadan veya yan profilden, döneme uygun nötr giysilerle tarif et. "
            "search_queries alanına yer + dönem içeren 1-3 temiz sorgu yaz."
        )
    prompt = (
        f"{_context(person)}\nGörüşmeden gelen anı parçaları:\n{fragments}\n\n"
        "Bunları tek bir anı sahnesinde birleştir. 1-3 an (moments) çıkar: aynı anının farklı kareleri.\n"
        "- Göreli zaman ifadelerini ('askerden döndükten sonra', 'kızım doğmadan', 'ilkokulda', 'X yaşında') "
        "doğum yılı bağlamıyla mutlak yıla (era_year) çevir.\n"
        "- place alanı yalnızca semt ve şehir düzeyinde olsun; sokak, cadde, apartman veya kapı numarası yazma.\n"
        "- Görsel tarifler (visual_en, motion_en) kesinlikle birinci kişi bakış açısıyla (kişinin kendi gözünden) yazılmalı; [KİŞİ] sahnede dışarıdan görünmemeli; kişinin kendi ayakları, ayakkabıları veya bacakları kadrajda yer almamalı ve tüm hareketler doğal yerçekimine ve gerçekçi insan yürüyüşü fiziğine uymalı.\n"
        "- visual_en içinde tabela, dükkan veya bina üzerindeki hiçbir yazıyı tırnak içinde veya harf harf yazma (ör. 'GAMA', 'KIZILAY' yazma); yalnızca sisli, okunaksız tabela silueti olarak tarif et."
        f"{sparse_directive}\n"
        f"Şema:\n{CARD_SCHEMA}"
    )
    out = await ask(memory_id, prompt, CARD_SYSTEM, "Anı kartı çıkarma", person)
    card = MemoryCard.model_validate(_coerce_card_dict(parse_json(out)))
    card.moments = card.moments[:3]
    if not card.moments:
        card.moments = [
            Moment(
                caption=card.title or "Anı sahnesi",
                visual_en=card.scene or "nostalgic family memory scene",
                motion_en="gentle natural movement",
            )
        ]
    if card.era_year is None:
        inferred_year, inferred_label = era.infer_era_year(
            fragments, person.birth_year if person else None
        )
        if inferred_year is not None:
            card.era_year = inferred_year
            if not card.era_label:
                card.era_label = inferred_label
    safe_hometown = redact(person.hometown, person).text if person and person.hometown else None
    card.place = era.sanitize_place(card.place, safe_hometown)
    if card.title:
        card.title = redact(card.title, person).text
    _check_card(card.model_dump(), person)
    async with store.mutate(memory_id) as mm:
        mm.card = card
        mm.title = card.title or mm.title
        mm.prompt_answers = {}
    return card


RESEARCH_SYSTEM = (
    "Görsel araştırmacısın. Verilen kaynaklardan bir dönemin ve yerin görsel detaylarını çıkarırsın. "
    "Kaynakta olmayanı uydurmazsın. Sadece geçerli JSON döndür."
)

VISION_RESEARCH_SYSTEM = (
    "Tarihsel görsel araştırmacısın. Verilen arşiv fotoğraflarının hedef dönem ve yer ile "
    "uyumlu olup olmadığını kontrol eder, yalnızca somut mimari, sokak/iskele malzemesi, dönem "
    "araçları ve renk paleti detaylarını çıkarırsın. İnsan yüzlerini ve kamera açısını yok say. "
    "Sadece geçerli JSON döndür."
)


async def _search_commons_safe(queries: list[str], target_year: int | None) -> list[Source]:
    try:
        return await period_sources.search_commons_photos(queries, limit=3, target_year=target_year)
    except TypeError:
        return await period_sources.search_commons_photos(queries, limit=3)


async def _inspect_commons_visuals(
    memory_id: str,
    sources: list[Source],
    card: MemoryCard,
    safe_place: str,
    person: Person | None,
) -> str:
    """En fazla 2 Commons arşiv fotoğrafı indirir, modern yanlış eşleşmeleri llm.look ile eler ve görsel bilgileri çıkarır."""
    refs = period_sources.extract_visual_refs(sources, max_refs=2)
    if not refs:
        return ""

    tmp_paths: list[Path] = []
    uploaded_urls: list[str] = []
    titles: list[str] = []
    try:
        downloaded = await asyncio.gather(
            *(period_sources.download_visual_ref(url) for _, url in refs),
            return_exceptions=True,
        )
        for (title, _), item in zip(refs, downloaded, strict=False):
            if isinstance(item, BaseException) or item is None:
                continue
            data, ext = item
            with tempfile.NamedTemporaryFile(suffix=ext, delete=False) as tf:
                tf.write(data)
                p = Path(tf.name)
            tmp_paths.append(p)
            uploaded_urls.append(await client.upload(p))
            titles.append(title[:60])

        if not uploaded_urls:
            return ""

        era_desc = card.era_label or (str(card.era_year) if card.era_year else "belirtilen dönem")
        vision_prompt = (
            f"Hedef yer: {safe_place or 'Türkiye'}. Hedef dönem: {era_desc}.\n"
            "Bu arşiv fotoğraf(lar)ı gerçekten bu döneme (veya en fazla ±12 yıl yakınına) mi ait, "
            "yoksa modern (2000 sonrası) bir fotoğraf mı?\n"
            'Sadece JSON döndür: {"period_match": true/false, '
            '"visual_facts_en": "period_match true ise 1-3 kısa İngilizce cümle ile somut mimari, '
            'zemin/iskele dokusu, dönemin araç/vapur tipleri, tabela tarzı ve renk paleti; false ise boş string", '
            '"rejected_reason": "false ise kısa neden"}'
        )
        out = await asyncio.wait_for(
            look(
                memory_id,
                uploaded_urls,
                vision_prompt,
                VISION_RESEARCH_SYSTEM,
                "Arşiv görseli dönem analizi",
                person,
                titles,
            ),
            timeout=25.0,
        )
        data = parse_json(out)
        pm = data.get("period_match", False)
        matched = pm is True or (isinstance(pm, str) and pm.strip().lower() == "true")
        if not matched:
            return ""
        facts = str(data.get("visual_facts_en") or "").strip()
        return redact(facts, person).text if facts else ""
    except Exception:
        return ""
    finally:
        for p in tmp_paths:
            try:
                p.unlink(missing_ok=True)
            except Exception:
                pass


async def research(memory_id: str, person: Person | None) -> Research:
    m = store.get_memory(memory_id)
    if m is None or m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    card = m.card
    safe_hometown = redact(person.hometown, person).text if person and person.hometown else None
    safe_place = era.sanitize_place(card.place, safe_hometown)
    decade = nearest_decade(card.era_year)
    queries = [
        q.strip() for q in (redact(q, person).text for q in card.search_queries) if q.strip()
    ][:3]
    if not queries and safe_place:
        era_hint = f"{decade}'lar" if decade else card.era_label
        queries = [f"{safe_place} {era_hint}".strip()]

    setting_text = " ".join(x for x in (safe_place, card.scene, card.action, *card.objects) if x)
    setting_pack = lookup_setting_pack(setting_text, card.era_year)
    is_indoor = bool(setting_pack and setting_pack.is_indoor)

    sources: list[Source] = []
    commons_sources: list[Source] = []
    if queries and (person is None or person.consent.research):
        for q in queries:
            assert_clean(q, person)
        commons_queries = period_sources.build_commons_queries(safe_place, card.era_year, queries)
        async with store.mutate(memory_id) as mm:
            mm.egress.append(
                Egress(
                    at=store.now(),
                    endpoint="wikipedia.org + commons.wikimedia.org",
                    purpose="Dönem ve yer araması",
                    preview=" | ".join(queries),
                )
            )
        wiki_sources, commons_sources = await asyncio.gather(
            wikipedia.research(queries),
            _search_commons_safe(commons_queries or queries, card.era_year),
        )
        sources = [*wiki_sources, *commons_sources]

    if safe_place:
        sources.extend(period_sources.archival_references(safe_place, card.era_year))

    profile, extra_en, extra_tr, extra_nyb = lookup_era_profile(safe_place, card.era_year)
    glossary_bits = []
    if setting_pack:
        glossary_bits.append(f"Setting EN: {setting_pack.notes_en}")
        glossary_bits.append(f"Setting TR: {setting_pack.notes_tr}")
    if is_indoor:
        if profile:
            glossary_bits.append(
                f"Era clothing/photo: {profile.clothing}; {profile.colors_and_photo}"
            )
    else:
        if profile:
            glossary_bits.append(f"Glossary EN: {profile.notes_en}")
            glossary_bits.append(f"Glossary TR: {profile.notes_tr}")
            if profile.not_yet_built or extra_nyb:
                glossary_bits.append(
                    "Not yet built: " + ", ".join((*profile.not_yet_built, *extra_nyb))
                )
        if extra_en:
            glossary_bits.append(f"District EN: {extra_en}")
        if extra_tr:
            glossary_bits.append(f"District TR: {extra_tr}")
    glossary_ctx = "\n".join(glossary_bits)

    visual_facts_en = ""
    if commons_sources and not is_indoor and (person is None or person.consent.research):
        visual_facts_en = await _inspect_commons_visuals(
            memory_id, commons_sources, card, safe_place, person
        )

    corpus = "\n\n".join(f"[{s.title}] {s.extract}" for s in sources)[:7000]
    # Kaynakta yakınlarla aynı adı taşıyan biri geçebilir (ör. "Hüsnü"); göndermeden maskele
    corpus = redact(corpus, person).text
    prompt = (
        f"Anı: {card.scene} Yer: {safe_place}. Dönem: {card.era_label or card.era_year}.\n"
        + (f"Dönem sözlüğü:\n{glossary_ctx}\n\n" if glossary_ctx else "")
        + (
            f"Arşiv fotoğrafı görsel gözlemleri (dönem doğrulandı):\n{visual_facts_en}\n\n"
            if visual_facts_en
            else ""
        )
        + f"Kaynaklar:\n{corpus or '(kaynak bulunamadı, dönem sözlüğü ve genel dönem bilgisini kullan)'}\n\n"
        'Şema: {"era_notes_en": "görsel modeli için 2-4 cümle İngilizce dönem detayı: giyim, araçlar, '
        'mimari, eşyalar, renkler", "era_notes_tr": "aynı bilginin 2-3 cümle Türkçe özeti"}'
    )
    fallback_en = (
        setting_pack.notes_en
        if (is_indoor and setting_pack)
        else (
            f"{profile.notes_en if profile else ''} {setting_pack.notes_en if setting_pack else ''}".strip()
        )
    )
    fallback_tr = (
        setting_pack.notes_tr
        if (is_indoor and setting_pack)
        else (
            f"{profile.notes_tr if profile else ''} {setting_pack.notes_tr if setting_pack else ''}".strip()
        )
    )
    try:
        out = await ask(memory_id, prompt, RESEARCH_SYSTEM, "Dönem ve yer araştırması", person, 0.2)
        data = parse_json(out)
        raw_en = data.get("era_notes_en")
        raw_tr = data.get("era_notes_tr")
        notes_en = (raw_en if isinstance(raw_en, str) and raw_en.strip() else "") or fallback_en
        notes_tr = (raw_tr if isinstance(raw_tr, str) and raw_tr.strip() else "") or fallback_tr
    except Exception:
        notes_en = fallback_en
        notes_tr = fallback_tr
    res = Research(
        queries=queries,
        sources=sources[:10],
        # Dönem notunda yakınla aynı adlı bir şey geçebilir (ör. "Murat 124" araba); maskele
        era_notes_en=redact(notes_en, person).text,
        era_notes_tr=redact(notes_tr, person).text,
    )
    async with store.mutate(memory_id) as mm:
        mm.research = res
    return res
