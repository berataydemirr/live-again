"""Adaptive prompt-strength scorer and impact-ranked 2-option + 'Emin değilim' clarifying loop."""

from __future__ import annotations

import re

from app.core import store
from app.pipeline import era
from app.pipeline.era_glossary import detect_setting_key
from app.pipeline.prompts import _is_self_role
from app.privacy.text import assert_clean, redact
from app.schemas.models import (
    Memory,
    MemoryCard,
    Moment,
    Person,
    PersonSketch,
    PromptOption,
    PromptQuestion,
    PromptStrengthItem,
    PromptStrengthResponse,
)

PROMPT_STRENGTH_TARGET = 70
MAX_QUESTIONS = 4
UNSURE_ID = "unsure"
UNSURE_LABEL = "Emin değilim"

_ANCHOR_OPTIONS: dict[str, tuple[tuple[str, str], tuple[str, str]]] = {
    "indoor_home": (
        ("Soba ve ince belli çay", "cast-iron stove (soba) and thin-waisted tea glasses"),
        ("Eski radyo ve pencere kenarı", "vintage tabletop radio near a lace-curtained window"),
    ),
    "coastal_pier": (
        ("Yanaşan vapur ve deniz", "white-and-black funnel passenger ferry approaching the pier"),
        ("İskele bankı ve simitçi", "wooden pier bench and traditional simit cart"),
    ),
    "teahouse_cafe": (
        ("Çınar gölgesinde ince belli çay", "thin-waisted tea glasses under plane-tree shade"),
        ("Ahşap masa ve tavla", "small wooden tea-garden table with a backgammon board"),
    ),
    "village_rural": (
        ("Taş avlu ve köy çeşmesi", "whitewashed stone courtyard and village stone fountain"),
        ("Kiremit çatı ve kavak ağaçları", "clay-tiled village roofs and tall poplar trees"),
    ),
    "street_bazaar": (
        (
            "Arnavut kaldırımı ve eski dükkanlar",
            "cobblestone lane with weathered timber shopfronts",
        ),
        ("Meyve kasaları ve bez tenteler", "wooden produce crates under striped canvas awnings"),
    ),
    "school_campus": (
        ("Taş okul bahçesi ve önlükler", "stone schoolyard steps and dark cotton school smocks"),
        ("Ahşap sıra ve deri çanta", "worn wooden bench and vintage leather school satchel"),
    ),
    "park_garden": (
        ("Ağaç gölgesinde ahşap bank", "wooden-slat park bench beneath mature plane trees"),
        ("Çakıl yürüyüş yolu ve ışık", "gravel park path with dappled afternoon sunlight"),
    ),
    "train_station": (
        ("Peronda klasik tren vagonları", "vintage steel passenger carriages along the platform"),
        ("Tahta bank ve deri valiz", "wooden station bench with a vintage leather suitcase"),
    ),
}
_DEFAULT_ANCHORS = (
    ("Günlük dönem eşyaları (çay, masa)", "everyday period table and tea glasses"),
    ("Çevre ve mimari doku", "authentic period architectural facade and street texture"),
)


def _clamp_decade(year: int) -> int:
    d = (year // 10) * 10
    return max(1950, min(1990, d))


def _era_options(person: Person | None) -> list[PromptOption]:
    if person and person.birth_year:
        d1 = _clamp_decade(person.birth_year + 15)
        d2 = _clamp_decade(person.birth_year + 25)
        if d1 == d2:
            d2 = d1 + 10 if d1 < 1990 else d1 - 10
        return [
            PromptOption(id=f"era_{d1}", label=f"{d1}'ler"),
            PromptOption(id=f"era_{d2}", label=f"{d2}'ler"),
        ]
    return [
        PromptOption(id="era_1970", label="1970'ler"),
        PromptOption(id="era_1980", label="1980'ler"),
    ]


def _combined_text(card: MemoryCard) -> str:
    return " ".join(
        x
        for x in (
            card.place,
            card.scene,
            card.action,
            *card.objects,
            *(m.visual_en for m in card.moments),
        )
        if x
    )


def _question_for(key: str, card: MemoryCard, person: Person | None) -> PromptQuestion:
    if key == "era":
        return PromptQuestion(
            key="era",
            label_tr="Dönem / Yıl",
            question_tr="Bu anı daha çok hangi yıllara yakın geçiyordu?",
            impact=25,
            options=_era_options(person),
            unsure_id=UNSURE_ID,
            unsure_label=UNSURE_LABEL,
        )
    if key == "setting":
        return PromptQuestion(
            key="setting",
            label_tr="Mekan / Ortam",
            question_tr="Bu anı daha çok kapalı bir mekanda mı yoksa açık havada mı geçiyordu?",
            impact=25,
            options=[
                PromptOption(id="setting_indoor", label="İç mekan (ev, oda içi)"),
                PromptOption(id="setting_outdoor", label="Açık hava (sokak, bahçe, sahil)"),
            ],
            unsure_id=UNSURE_ID,
            unsure_label=UNSURE_LABEL,
        )
    if key == "time_of_day":
        return PromptQuestion(
            key="time_of_day",
            label_tr="Günün Vakti ve Işık",
            question_tr="O an günün hangi vaktindeydi?",
            impact=15,
            options=[
                PromptOption(id="time_day", label="Sabah / Gündüz ışığı"),
                PromptOption(id="time_evening", label="Akşamüstü / Akşam ışığı"),
            ],
            unsure_id=UNSURE_ID,
            unsure_label=UNSURE_LABEL,
        )
    if key == "season":
        return PromptQuestion(
            key="season",
            label_tr="Mevsim ve Hava",
            question_tr="Hava daha çok nasıl hissediliyordu?",
            impact=15,
            options=[
                PromptOption(id="season_warm", label="Sıcak / Güneşli (Yaz–İlkbahar)"),
                PromptOption(id="season_cool", label="Serin / Yağışlı (Sonbahar–Kış)"),
            ],
            unsure_id=UNSURE_ID,
            unsure_label=UNSURE_LABEL,
        )
    if key == "companions":
        return PromptQuestion(
            key="companions",
            label_tr="Yanındaki Kişiler",
            question_tr="O sırada yanında biri var mıydı?",
            impact=10,
            options=[
                PromptOption(id="comp_alone", label="Yalnızdım"),
                PromptOption(id="comp_with_someone", label="Yanımda biri vardı (aile / arkadaş)"),
            ],
            unsure_id=UNSURE_ID,
            unsure_label=UNSURE_LABEL,
        )
    setting_key = detect_setting_key(_combined_text(card)) or ""
    a1, a2 = _ANCHOR_OPTIONS.get(setting_key, _DEFAULT_ANCHORS)
    return PromptQuestion(
        key="anchor",
        label_tr="Öne Çıkan Detay",
        question_tr="Sahneyi en iyi hangi detay hatırlatır?",
        impact=10,
        options=[
            PromptOption(id="anchor_1", label=a1[0]),
            PromptOption(id="anchor_2", label=a2[0]),
        ],
        unsure_id=UNSURE_ID,
        unsure_label=UNSURE_LABEL,
    )


_DIMENSIONS: tuple[tuple[str, str, int], ...] = (
    ("era", "Dönem / Yıl", 25),
    ("setting", "Mekan / Ortam", 25),
    ("time_of_day", "Günün Vakti ve Işık", 15),
    ("season", "Mevsim ve Hava", 15),
    ("companions", "Yanındaki Kişiler", 10),
    ("anchor", "Öne Çıkan Detay", 10),
)


def _is_present(key: str, card: MemoryCard) -> bool:
    if key == "era":
        return card.era_year is not None or bool(card.era_label.strip())
    if key == "setting":
        combined = _combined_text(card)
        return bool(card.place.strip()) and (
            detect_setting_key(combined) is not None or len(card.scene.split()) >= 12
        )
    if key == "time_of_day":
        return bool(card.time_of_day.strip() or card.sensory.light.strip())
    if key == "season":
        return bool(card.season.strip() or card.sensory.weather.strip())
    if key == "companions":
        return any(not _is_self_role(p.role) for p in card.people)
    if key == "anchor":
        return len(card.objects) >= 2
    return False


def evaluate(m: Memory, person: Person | None) -> PromptStrengthResponse:
    """Score prompt strength (0..100) and return impact-ranked 2-option + 'Emin değilim' questions."""
    if m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    card = m.card
    breakdown: list[PromptStrengthItem] = []
    remaining: list[PromptQuestion] = []

    for key, label_tr, max_score in _DIMENSIONS:
        if key in m.prompt_answers:
            ans = m.prompt_answers[key]
            if ans == UNSURE_ID and not _is_present(key, card):
                breakdown.append(
                    PromptStrengthItem(
                        key=key, label_tr=label_tr, score=0, max_score=max_score, status="unsure"
                    )
                )
            elif ans == UNSURE_ID:
                breakdown.append(
                    PromptStrengthItem(
                        key=key,
                        label_tr=label_tr,
                        score=max_score,
                        max_score=max_score,
                        status="present",
                    )
                )
            else:
                breakdown.append(
                    PromptStrengthItem(
                        key=key,
                        label_tr=label_tr,
                        score=max_score,
                        max_score=max_score,
                        status="answered",
                    )
                )
        elif _is_present(key, card):
            breakdown.append(
                PromptStrengthItem(
                    key=key,
                    label_tr=label_tr,
                    score=max_score,
                    max_score=max_score,
                    status="present",
                )
            )
        else:
            breakdown.append(
                PromptStrengthItem(
                    key=key, label_tr=label_tr, score=0, max_score=max_score, status="missing"
                )
            )
            remaining.append(_question_for(key, card, person))

    remaining.sort(key=lambda q: q.impact, reverse=True)
    score = sum(item.score for item in breakdown)
    answered_count = len(m.prompt_answers)
    ready = score >= PROMPT_STRENGTH_TARGET or not remaining or answered_count >= MAX_QUESTIONS
    return PromptStrengthResponse(
        memory_id=m.id,
        score=score,
        target_score=PROMPT_STRENGTH_TARGET,
        ready=ready,
        answered_count=answered_count,
        max_questions=MAX_QUESTIONS,
        breakdown=breakdown,
        next_question=None if ready else remaining[0],
        remaining_questions=remaining,
    )


def _append_visual_en(card: MemoryCard, clause: str) -> None:
    if not clause:
        return
    if not card.moments:
        card.moments = [
            Moment(
                caption=card.title or "Anı sahnesi",
                visual_en=clause,
                motion_en="gentle natural movement",
            )
        ]
        return
    first = card.moments[0]
    if clause.lower() not in first.visual_en.lower():
        first.visual_en = f"{first.visual_en.rstrip('. ')}, {clause}."


def _apply_option_to_card(
    card: MemoryCard, key: str, option_id: str, person: Person | None
) -> None:
    if key == "era" and option_id.startswith("era_"):
        decade = int(option_id.split("_", 1)[1])
        card.era_year = decade + 5
        card.era_label = f"{decade}'lar"
    elif key == "setting":
        if not card.place.strip():
            safe_hometown = (
                era.sanitize_place(redact(person.hometown, person).text)
                if person and person.hometown
                else ""
            )
            card.place = safe_hometown or "Türkiye"
        if option_id == "setting_indoor":
            if not re.search(r"\b(?:ev\w*|oda\w*)\b", card.scene.lower()):
                card.scene = f"{card.scene.rstrip('. ')}; ev içinde, oda ortamında.".strip("; ")
            _append_visual_en(card, "inside a warm period Turkish home interior")
        elif option_id == "setting_outdoor":
            if "açık hava" not in card.scene.lower():
                card.scene = f"{card.scene.rstrip('. ')}; açık havada.".strip("; ")
            _append_visual_en(card, "outdoors in natural Turkish period surroundings")
    elif key == "time_of_day":
        indoor = detect_setting_key(_combined_text(card)) == "indoor_home"
        if option_id == "time_day":
            card.time_of_day = "gündüz"
            card.sensory.light = "soft natural morning daylight"
            _append_visual_en(card, "soft natural morning daylight")
        elif option_id == "time_evening":
            card.time_of_day = "akşamüstü"
            card.sensory.light = (
                "warm tungsten indoor lamp light" if indoor else "warm golden late-afternoon light"
            )
            _append_visual_en(card, card.sensory.light)
    elif key == "season":
        if option_id == "season_warm":
            card.season = "yaz"
            card.sensory.weather = "warm sunny gentle breeze"
            _append_visual_en(card, "warm sunny summer atmosphere")
        elif option_id == "season_cool":
            card.season = "kış"
            card.sensory.weather = "cool overcast autumn-winter air"
            _append_visual_en(card, "cool overcast autumn-winter atmosphere")
    elif key == "companions":
        if option_id == "comp_with_someone" and not any(
            not _is_self_role(p.role) for p in card.people
        ):
            card.people.append(
                PersonSketch(
                    role="yakını",
                    look="neutral period attire, seen from behind or side profile",
                )
            )
    elif key == "anchor":
        setting_key = detect_setting_key(_combined_text(card)) or ""
        a1, a2 = _ANCHOR_OPTIONS.get(setting_key, _DEFAULT_ANCHORS)
        chosen = a1 if option_id == "anchor_1" else a2
        if chosen[0] not in card.objects:
            card.objects.append(chosen[0])
        _append_visual_en(card, chosen[1])


async def apply_answer(
    memory_id: str, question_key: str, option_id: str, person: Person | None
) -> PromptStrengthResponse:
    """Kullanıcının cevabını (ya da 'emin değilim') doğrular, karta uygular ve yeniden puanlar."""
    m = store.get_memory(memory_id)
    if m is None or m.card is None:
        raise ValueError("Önce anı kartını oluşturun")
    known_keys = {k for k, _, _ in _DIMENSIONS}
    if question_key not in known_keys:
        raise ValueError("Geçersiz soru anahtarı")

    q = _question_for(question_key, m.card, person)
    valid_ids = {opt.id for opt in q.options} | {UNSURE_ID}
    if option_id not in valid_ids:
        raise ValueError("Geçersiz seçenek")

    async with store.mutate(memory_id) as mm:
        if mm.card is None:
            raise ValueError("Önce anı kartını oluşturun")
        mm.prompt_answers[question_key] = option_id
        if option_id != UNSURE_ID:
            _apply_option_to_card(mm.card, question_key, option_id, person)
            assert_clean(mm.card.model_dump_json(), person)
            if question_key in ("era", "setting"):
                mm.research = None

    updated = store.get_memory(memory_id)
    if updated is None:
        raise ValueError("Anı bulunamadı")
    return evaluate(updated, person)
