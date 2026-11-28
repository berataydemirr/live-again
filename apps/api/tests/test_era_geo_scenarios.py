"""Offline end-to-end 1990s era & geography scenarios across 10 Turkish cities."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from app.integrations.fal.registry import DRAFT, REFINE
from app.integrations.web import period_sources
from app.pipeline import anachronism, era, memory, prompts, visuals
from app.pipeline.era_glossary import detect_city_key, lookup_era_profile
from app.privacy.text import assert_clean, redact
from app.schemas.models import (
    Consent,
    Memory,
    MemoryCard,
    MemoryInput,
    Person,
    PersonSketch,
    Source,
)


@dataclass(frozen=True)
class CityScenario:
    key: str
    raw_place: str
    expected_place: str
    time_text: str
    birth_year: int
    expected_year: int
    expected_city_key: str
    expect_istanbul_ansiklopedisi: bool
    anachronism_item: str


SCENARIOS_1990S: dict[str, CityScenario] = {
    "istanbul": CityScenario(
        key="istanbul",
        raw_place="Bahariye Caddesi No: 24, Kadıköy, İstanbul",
        expected_place="Kadıköy, İstanbul",
        time_text="1990'ların başında vapur iskelesindeydik",
        birth_year=1965,
        expected_year=1992,
        expected_city_key="istanbul",
        expect_istanbul_ansiklopedisi=True,
        anachronism_item="Marmaray girişi ve modern metrobus",
    ),
    "ankara": CityScenario(
        key="ankara",
        raw_place="Atatürk Bulvarı No: 88, Kızılay, Ankara",
        expected_place="Kızılay, Ankara",
        time_text="1990'lar, soğuk bir akşam Kızılay meydanındaydım",
        birth_year=1960,
        expected_year=1995,
        expected_city_key="ankara",
        expect_istanbul_ansiklopedisi=False,
        anachronism_item="modern LED reklam panosu ve akıllı telefon",
    ),
    "izmir": CityScenario(
        key="izmir",
        raw_place="Kıbrıs Sokağı No: 11, Kordon, İzmir",
        expected_place="Kordon, İzmir",
        time_text="1990'ların sonunda Kordon boyunda yürüyorduk",
        birth_year=1968,
        expected_year=1998,
        expected_city_key="izmir",
        expect_istanbul_ansiklopedisi=False,
        anachronism_item="modern Konak tramvayı ve elektrikli scooter",
    ),
    "bursa": CityScenario(
        key="bursa",
        raw_place="Altıparmak Caddesi No: 15, Heykel, Bursa",
        expected_place="Heykel, Bursa",
        time_text="askerden döndükten sonra Heykel'de çay içtik",
        birth_year=1972,
        expected_year=1994,
        expected_city_key="anadolu",
        expect_istanbul_ansiklopedisi=False,
        anachronism_item="modern SUV ve dijital billboard",
    ),
    "antalya": CityScenario(
        key="antalya",
        raw_place="Hesapçı Sokağı No: 7, Kaleiçi, Antalya",
        expected_place="Kaleiçi, Antalya",
        time_text="kızım doğmadan önce Kaleiçi limanında oturuyorduk",
        birth_year=1968,
        expected_year=1993,
        expected_city_key="anadolu",
        expect_istanbul_ansiklopedisi=False,
        anachronism_item="modern cam cepheli AVM tabelası",
    ),
    "adana": CityScenario(
        key="adana",
        raw_place="Ziyapaşa Bulvarı No: 42, Seyhan, Adana",
        expected_place="Seyhan, Adana",
        time_text="20 yaşındayken Taşköprü kenarında gezerdik",
        birth_year=1976,
        expected_year=1996,
        expected_city_key="anadolu",
        expect_istanbul_ansiklopedisi=False,
        anachronism_item="modern elektrikli araba",
    ),
    "trabzon": CityScenario(
        key="trabzon",
        raw_place="Kahramanmaraş Caddesi No: 19, Ortahisar, Trabzon",
        expected_place="Ortahisar, Trabzon",
        time_text="1991 yılında yağmurlu bir günde meydandaydık",
        birth_year=1958,
        expected_year=1991,
        expected_city_key="anadolu",
        expect_istanbul_ansiklopedisi=False,
        anachronism_item="LED ekranlı durak panosu",
    ),
    "konya": CityScenario(
        key="konya",
        raw_place="Mevlana Caddesi No: 30, Meram, Konya",
        expected_place="Meram, Konya",
        time_text="doksanlarda Alaeddin etrafında bisiklet sürerdik",
        birth_year=1962,
        expected_year=1995,
        expected_city_key="anadolu",
        expect_istanbul_ansiklopedisi=False,
        anachronism_item="akıllı telefon ve modern tramvay",
    ),
    "gaziantep": CityScenario(
        key="gaziantep",
        raw_place="Karagöz Mahallesi No: 5, Şahinbey, Gaziantep",
        expected_place="Şahinbey, Gaziantep",
        time_text="evlendiğimiz yıl çarşıdan bakır tepsi almıştık",
        birth_year=1973,
        expected_year=1997,
        expected_city_key="anadolu",
        expect_istanbul_ansiklopedisi=False,
        anachronism_item="düz ekran televizyon ve plastik LED tabela",
    ),
    "eskisehir": CityScenario(
        key="eskisehir",
        raw_place="İsmetpaşa Caddesi No: 61, Odunpazarı, Eskişehir",
        expected_place="Odunpazarı, Eskişehir",
        time_text="üniversitedeyken Porsuk kenarında kar yağarken yürüdük",
        birth_year=1974,
        expected_year=1994,
        expected_city_key="anadolu",
        expect_istanbul_ansiklopedisi=False,
        anachronism_item="modern tramvay ve akıllı telefon",
    ),
}

_STREET_TOKENS = ("Caddesi", "Bulvarı", "Sokağı", "Mahallesi", "No:")


async def _verify_1990s_city(
    scenario: CityScenario,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    person = Person(
        id=f"p-{scenario.key}",
        display_name="Ahmet Demir",
        birth_year=scenario.birth_year,
        hometown=scenario.expected_place,
        consent=Consent(research=True),
    )

    # 1. Privacy, relative-time inference, place sanitization, and glossary lookup.
    raw_input = f"Ahmet Demir {scenario.time_text} ({scenario.raw_place})"
    redacted = redact(raw_input, person)
    assert "Ahmet" not in redacted.text and "Demir" not in redacted.text
    assert_clean(redacted.text, person)

    inferred_year, _ = era.infer_era_year(scenario.time_text, scenario.birth_year)
    assert inferred_year is not None
    assert inferred_year == scenario.expected_year
    assert 1990 <= inferred_year <= 1999

    sanitized = era.sanitize_place(scenario.raw_place)
    assert sanitized == scenario.expected_place
    for tok in _STREET_TOKENS:
        assert tok not in sanitized

    assert detect_city_key(scenario.expected_place) == scenario.expected_city_key
    profile, _, _, _ = lookup_era_profile(scenario.expected_place, scenario.expected_year)
    assert profile is not None and profile.decade == 1990

    # 2. Memory card build with era_year=None and unsanitized place to exercise fallbacks.
    mem = Memory(
        id=f"m-{scenario.key}",
        person_id=person.id,
        created_at="2026-11-28T00:00:00Z",
        inputs=[
            MemoryInput(
                id="in1",
                kind="text",
                redacted_text=redacted.text,
                local_text=raw_input,
            )
        ],
    )

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    async def fake_ask(
        _mid: str,
        _prompt: str,
        _system: str,
        purpose: str,
        _person: Person | None,
        _temp: float = 0.4,
    ) -> str:
        if "Anı kartı" in purpose:
            return json.dumps(
                {
                    "title": f"1990'lar {scenario.expected_place}",
                    "era_year": None,
                    "era_label": "",
                    "place": scenario.raw_place,
                    "season": "sonbahar",
                    "time_of_day": "akşamüstü",
                    "scene": f"1990'larda {scenario.expected_place} sokaklarında yürüyüş.",
                    "people": [
                        {"role": "[KİŞİ]", "age": "genç yetişkin", "look": "1990s jacket"},
                        {"role": "arkadaşı", "age": "genç yetişkin", "look": "wool sweater"},
                    ],
                    "action": "walking in the square",
                    "objects": ["payphone", "coat"],
                    "sensory": {
                        "light": "soft overcast daylight",
                        "weather": "cool breeze",
                        "sounds": "distant traffic",
                        "smells": "roasted chestnuts",
                        "colors": "muted ochre and slate",
                    },
                    "emotion": "nostaljik",
                    "moments": [
                        {
                            "caption": "Meydanda yürüyüş",
                            "visual_en": f"first-person view looking across 1990s {scenario.expected_place}",
                            "motion_en": "slow gentle walk forward",
                        }
                    ],
                    "follow_up_questions": ["Yanında kim vardı?"],
                    "search_queries": [f"{scenario.expected_place} 1990s"],
                    "narration": f"1990'larda {scenario.expected_place} sokaklarında yürüyordun.",
                    "music_en": "gentle nostalgic acoustic guitar",
                    "ambient_en": "distant city murmur, light breeze",
                }
            )
        return json.dumps(
            {
                "era_notes_en": (
                    f"1990s {scenario.expected_place} with Tofaş and Renault sedans, payphone booths, "
                    "and 35mm consumer color film grain."
                ),
                "era_notes_tr": (
                    f"1990'lar {scenario.expected_place}: Tofaş ve Renault araçlar, ankesörlü telefonlar, "
                    "35mm renkli fotoğraf dokusu."
                ),
            }
        )

    monkeypatch.setattr(memory.store, "get_memory", lambda _mid: mem)
    monkeypatch.setattr(memory.store, "mutate", fake_mutate)
    monkeypatch.setattr(memory, "ask", fake_ask)

    card = await memory.build_card(mem.id, person)
    assert card.era_year == scenario.expected_year
    assert card.place == scenario.expected_place
    assert card.era_label

    # 3. Period research: Wikipedia + Wikimedia Commons + archival pointers.
    async def fake_wiki(queries: list[str]) -> list[Source]:
        return [
            Source(
                title=f"Wikipedia: {scenario.expected_place}",
                url=f"https://tr.wikipedia.org/wiki/{scenario.key}",
                extract=f"{queries[0]} historical urban context.",
            )
        ]

    async def fake_commons(_queries: list[str], limit: int = 3) -> list[Source]:
        _ = limit
        return [
            Source(
                title=f"{scenario.key}_1990s.jpg",
                url=f"https://commons.wikimedia.org/wiki/File:{scenario.key}_1990s.jpg",
                extract="Wikimedia Commons (CC BY 4.0): 1990s street view",
            )
        ]

    monkeypatch.setattr(memory.wikipedia, "research", fake_wiki)
    monkeypatch.setattr(memory.period_sources, "search_commons_photos", fake_commons)

    research = await memory.research(mem.id, person)
    assert any(e.endpoint == "wikipedia.org + commons.wikimedia.org" for e in mem.egress)
    for e in mem.egress:
        assert_clean(e.preview, person)

    titles = [s.title for s in research.sources]
    assert any("SALT Araştırma" in t for t in titles)
    has_ansiklopedi = any("İstanbul Ansiklopedisi" in t for t in titles)
    assert has_ansiklopedi is scenario.expect_istanbul_ansiklopedisi
    assert research.era_notes_en and research.era_notes_tr

    # 4. Prompt construction & negative exclusions.
    prompt = prompts.image_prompt(card, 0, "ruya", research)
    assert "First-person POV" in prompt
    assert "No third-person view" in prompt
    assert "the main person" not in prompt
    assert "1990s jacket" not in prompt
    assert "wool sweater" in prompt
    assert scenario.expected_place in prompt
    assert "no smartphones" in prompt
    assert "no flat-screen TVs" in prompt
    assert "no modern electric cars" in prompt
    assert "Not photorealistic sharp faces" in prompt
    assert "Ahmet" not in prompt and "Demir" not in prompt
    for tok in _STREET_TOKENS:
        assert tok not in prompt

    neg_str = era.era_negatives(card.era_year, card.place)
    strict_part = neg_str.split("Strict era exclusions:", 1)[1].strip(" .")
    clauses = [c.strip().lower() for c in strict_part.split(",") if c.strip()]
    assert len(clauses) == len(set(clauses))

    # 5. Visual drafts + Vision Anachronism Gate (Pass A clean, Pass B auto-refine).
    calls: list[tuple[str, dict[str, Any]]] = []
    img_counter = 0

    async def fake_call(_mid, model, args, _purpose, _cost, _person=None, _files=None):
        nonlocal img_counter
        img_counter += 1
        calls.append((model.endpoint, args))
        return {"images": [{"url": f"https://fal.media/{scenario.key}_{img_counter}.jpg"}]}

    async def fake_persist(_url: str, _mid: str, name: str) -> str:
        p = tmp_path / f"{name}.jpg"
        p.write_bytes(b"raw")
        return f"/media/{mem.id}/{p.name}"

    async def fake_upload(_path: Path) -> str:
        return f"https://fal.media/uploaded_{scenario.key}.jpg"

    monkeypatch.setattr(visuals.store, "get_memory", lambda _mid: mem)
    monkeypatch.setattr(visuals.store, "mutate", fake_mutate)
    monkeypatch.setattr(visuals.store, "media_path", lambda url: tmp_path / Path(url).name)
    monkeypatch.setattr(visuals.store, "media_url", lambda p: f"/media/{mem.id}/{p.name}")
    monkeypatch.setattr(visuals.dream, "apply", lambda _src, out, *_args: out.write_bytes(b"dream"))
    monkeypatch.setattr(visuals.client, "call", fake_call)
    monkeypatch.setattr(visuals.client, "persist", fake_persist)
    monkeypatch.setattr(visuals.client, "upload", fake_upload)

    # Pass A: Clean image -> 1 DRAFT call, 0 REFINE calls.
    async def fake_look_clean(*_args, **_kwargs) -> str:
        return json.dumps({"has_anachronism": False, "issues": [], "fix_prompt_tr": ""})

    monkeypatch.setattr(anachronism.llm, "look", fake_look_clean)
    await visuals.drafts(mem.id, 0, "ruya", 1, person, check_anachronisms=True, with_ambient=False)
    assert [ep for ep, _ in calls] == [DRAFT.endpoint]
    assert len(mem.images) == 1
    assert mem.images[0].kind == "draft"

    # Pass B: Anachronism detected -> 1 DRAFT call + 1 REFINE call.
    calls.clear()
    mem.images.clear()

    async def fake_look_anachronism(*_args, **_kwargs) -> str:
        return json.dumps(
            {
                "has_anachronism": True,
                "issues": [scenario.anachronism_item],
                "fix_prompt_tr": (
                    f"{scenario.anachronism_item} kaldır, 1990'lar {scenario.expected_place} dokusunu koru"
                ),
            }
        )

    monkeypatch.setattr(anachronism.llm, "look", fake_look_anachronism)
    await visuals.drafts(mem.id, 0, "ruya", 1, person, check_anachronisms=True, with_ambient=False)
    assert [ep for ep, _ in calls] == [DRAFT.endpoint, REFINE.endpoint]
    assert "no smartphones" in calls[1][1]["prompt"]
    assert len(mem.images) == 2
    assert mem.images[0].kind == "draft"
    assert mem.images[1].kind == "refine"
    assert mem.images[1].parent_id == mem.images[0].id


async def test_1990s_istanbul(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    await _verify_1990s_city(SCENARIOS_1990S["istanbul"], monkeypatch, tmp_path)


async def test_1990s_ankara(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    await _verify_1990s_city(SCENARIOS_1990S["ankara"], monkeypatch, tmp_path)


async def test_1990s_izmir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    await _verify_1990s_city(SCENARIOS_1990S["izmir"], monkeypatch, tmp_path)


async def test_1990s_bursa(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    await _verify_1990s_city(SCENARIOS_1990S["bursa"], monkeypatch, tmp_path)


async def test_1990s_antalya(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    await _verify_1990s_city(SCENARIOS_1990S["antalya"], monkeypatch, tmp_path)


async def test_1990s_adana(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    await _verify_1990s_city(SCENARIOS_1990S["adana"], monkeypatch, tmp_path)


async def test_1990s_trabzon(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    await _verify_1990s_city(SCENARIOS_1990S["trabzon"], monkeypatch, tmp_path)


async def test_1990s_konya(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    await _verify_1990s_city(SCENARIOS_1990S["konya"], monkeypatch, tmp_path)


async def test_1990s_gaziantep(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    await _verify_1990s_city(SCENARIOS_1990S["gaziantep"], monkeypatch, tmp_path)


async def test_1990s_eskisehir(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    await _verify_1990s_city(SCENARIOS_1990S["eskisehir"], monkeypatch, tmp_path)


def test_era_negatives_deduplicates_no_prefix() -> None:
    for place in ("İstanbul", "Ankara", "İzmir", "Bursa"):
        neg = era.era_negatives(1995, place)
        assert neg.lower().count("no smartphones") == 1


def test_decade_short_and_age_disambiguation() -> None:
    assert era.infer_era_year("50 yaşındayken", 1944)[0] == 1994
    assert era.infer_era_year("1990'ların başı", None)[0] == 1992
    assert era.infer_era_year("1990'ların sonu", None)[0] == 1998
    assert era.infer_era_year("1990 yılında", None)[0] == 1990


def test_commons_open_license_filtering(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_commons_get(_params: dict[str, Any]) -> dict[str, Any]:
        return {
            "query": {
                "pages": {
                    "1": {
                        "title": "File:Open_1990s_Street.jpg",
                        "imageinfo": [
                            {
                                "mime": "image/jpeg",
                                "url": "https://upload.wikimedia.org/open.jpg",
                                "thumburl": "https://upload.wikimedia.org/open_thumb.jpg",
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Open_1990s_Street.jpg",
                                "extmetadata": {
                                    "LicenseShortName": {"value": "CC BY-SA 4.0"},
                                    "ImageDescription": {"value": "1990s street"},
                                },
                            }
                        ],
                    },
                    "2": {
                        "title": "File:Restricted_Photo.jpg",
                        "imageinfo": [
                            {
                                "mime": "image/jpeg",
                                "url": "https://upload.wikimedia.org/closed.jpg",
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Restricted_Photo.jpg",
                                "extmetadata": {
                                    "LicenseShortName": {"value": "All rights reserved"},
                                    "ImageDescription": {"value": "Restricted"},
                                },
                            }
                        ],
                    },
                }
            }
        }

    monkeypatch.setattr(period_sources, "_commons_get", fake_commons_get)
    sources = period_sources._search_commons(["Kadıköy 1990s"], limit=5)
    assert len(sources) == 1
    assert sources[0].title == "Open_1990s_Street.jpg"


def test_first_person_pov_excludes_self() -> None:
    card = MemoryCard(
        title="1990s Walk",
        era_year=1995,
        place="Kızılay, Ankara",
        people=[
            PersonSketch(role="[KİŞİ]", look="brown coat"),
            PersonSketch(role="ben", look="red scarf"),
            PersonSketch(role="babası", look="wool cap"),
        ],
    )
    img_p = prompts.image_prompt(card, 0, "ruya", None)
    assert "First-person POV" in img_p
    assert "wool cap" in img_p
    assert "no selfie" in img_p
    assert "brown coat" not in img_p
    assert "red scarf" not in img_p
    assert "the main person" not in img_p

    ref_p = prompts.refine_prompt("otobüsü kırmızı yap", "ruya", 1995, "Kızılay, Ankara")
    assert "first-person POV" in ref_p
    assert "no selfie" in ref_p

    mot_p = prompts.motion_prompt(card, 0)
    assert "First-person POV" in mot_p
    assert "never turns to reveal the viewer" in mot_p
