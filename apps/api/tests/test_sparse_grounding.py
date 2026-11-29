"""Tests for sparse-prompt historical grounding: Era x Setting Atlas, Commons vision filter, auto-research, and prompt cleanup."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from app.integrations.web import period_sources
from app.pipeline import era, memory, prompts, visuals
from app.pipeline.era_glossary import detect_setting_key, lookup_setting_pack
from app.schemas.models import (
    Consent,
    Memory,
    MemoryCard,
    MemoryInput,
    Moment,
    Person,
    Research,
    Sensory,
    Source,
)


def test_setting_classifier_and_atlas_coverage() -> None:
    assert detect_setting_key("1974 kışında köy evinde soba başında oturuyorduk") == "indoor_home"
    assert (
        detect_setting_key("1968'de babamla Kadıköy iskelesinde vapur bekliyorduk")
        == "coastal_pier"
    )
    assert detect_setting_key("çay bahçesinde oturuyorduk") == "teahouse_cafe"
    assert detect_setting_key("köy meydanında çeşme başında") == "village_rural"
    assert detect_setting_key("ilkokul bahçesinde sıradaydık") == "school_campus"
    assert detect_setting_key("çarşıda bakkal önünde") == "street_bazaar"
    assert detect_setting_key("parkta çimlerde oturuyorduk") == "park_garden"
    assert detect_setting_key("tren garında peronda bekliyorduk") == "train_station"

    for setting_key, sample in (
        ("indoor_home", "soba başında oturuyorduk"),
        ("coastal_pier", "vapur iskelesi"),
        ("teahouse_cafe", "çay bahçesi"),
        ("village_rural", "köy avlusu"),
        ("school_campus", "okul bahçesi"),
        ("street_bazaar", "çarşı sokağı"),
        ("park_garden", "parkta çimlerde"),
        ("train_station", "tren garı"),
    ):
        for year in (1955, 1965, 1975, 1985, 1995):
            pack = lookup_setting_pack(sample, year)
            assert pack is not None
            assert pack.setting_key == setting_key
            assert pack.notes_en and pack.notes_tr


def test_indoor_prompt_suppresses_street_vehicles_and_empty_sensory_slots() -> None:
    card = MemoryCard(
        title="Köy Evinde Kış",
        era_year=1974,
        era_label="1974",
        place="Kayseri",
        scene="Köy evinde soba başında oturuyorduk.",
        sensory=Sensory(light="", weather="", colors=""),
        moments=[Moment(caption="Soba", visual_en="warm stove in living room", motion_en="steam")],
    )
    prompt = prompts.image_prompt(card, 0, "ruya", None)
    assert "soba" in prompt.lower() or "stove" in prompt.lower()
    assert "Magirus" not in prompt
    assert "tractors" not in prompt
    assert "Light: ." not in prompt
    assert "Weather: ." not in prompt
    assert "Colors: ." not in prompt
    assert "Light:" in prompt  # falls back to setting_pack.lighting_hint
    assert "no flat-screen TVs" in prompt


def test_era_negatives_indoor_excludes_outdoor_vehicles() -> None:
    neg = era.era_negatives(1974, "Kayseri", is_indoor=True, extra_negatives=("modern LED bulbs",))
    assert "no flat-screen TVs" in neg
    assert "no modern buses" not in neg
    assert "no modern LED bulbs" in neg


def test_commons_queries_year_filter_and_visual_refs(monkeypatch: pytest.MonkeyPatch) -> None:
    queries = period_sources.build_commons_queries("Kadıköy, İstanbul", 1968, ["Kadıköy 1968"])
    assert queries == ["Kadıköy 1968", "Kadıköy 1960s", "Kadıköy historic"]

    def fake_commons_get(_params: dict) -> dict:
        return {
            "query": {
                "pages": {
                    "1": {
                        "title": "File:Kadikoy_2021_modern.jpg",
                        "imageinfo": [
                            {
                                "mime": "image/jpeg",
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Kadikoy_2021_modern.jpg",
                                "thumburl": "https://upload.wikimedia.org/2021.jpg",
                                "extmetadata": {
                                    "LicenseShortName": {"value": "CC BY 4.0"},
                                    "DateTimeOriginal": {"value": "2021-06-15"},
                                    "ImageDescription": {"value": "Modern pier"},
                                },
                            }
                        ],
                    },
                    "2": {
                        "title": "File:Kadikoy_ferry_1969.jpg",
                        "imageinfo": [
                            {
                                "mime": "image/jpeg",
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Kadikoy_ferry_1969.jpg",
                                "thumburl": "https://upload.wikimedia.org/1969.jpg",
                                "extmetadata": {
                                    "LicenseShortName": {"value": "Public domain"},
                                    "DateTimeOriginal": {"value": "1969"},
                                    "ImageDescription": {"value": "Steam ferry at Kadikoy"},
                                },
                            }
                        ],
                    },
                }
            }
        }

    monkeypatch.setattr(period_sources, "_commons_get", fake_commons_get)
    sources = period_sources._search_commons(["Kadıköy 1968"], limit=3, target_year=1968)
    assert len(sources) == 1
    assert sources[0].title == "Kadikoy_ferry_1969.jpg"
    refs = period_sources.extract_visual_refs(sources)
    assert refs == [("Kadikoy_ferry_1969.jpg", "https://upload.wikimedia.org/1969.jpg")]


async def test_inspect_commons_visuals_accepts_period_match_and_drops_modern(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    card = MemoryCard(title="Kadıköy", era_year=1968, place="Kadıköy, İstanbul")
    sources = [
        Source(
            title="Kadikoy_1969.jpg",
            url="https://commons.wikimedia.org/wiki/File:Kadikoy_1969.jpg",
            extract="Wikimedia Commons (PD): Pier | VisualRef: https://upload.wikimedia.org/1969.jpg",
        )
    ]
    monkeypatch.setattr(
        period_sources, "download_visual_ref", AsyncMock(return_value=(b"jpeg-bytes", ".jpg"))
    )
    monkeypatch.setattr(
        memory.client, "upload", AsyncMock(return_value="https://fal.invalid/ref.jpg")
    )

    monkeypatch.setattr(
        memory,
        "look",
        AsyncMock(
            return_value=json.dumps(
                {
                    "period_match": True,
                    "visual_facts_en": "Tiled Ottoman-revival pier facade and white steam ferry.",
                    "rejected_reason": "",
                }
            )
        ),
    )
    facts = await memory._inspect_commons_visuals("m1", sources, card, "Kadıköy, İstanbul", None)
    # Yerel NER kuruluysa "Ottoman" isim sanılıp maskelenebilir; görsel bilgi yine aktarılır
    assert "pier facade" in facts and "steam ferry" in facts

    monkeypatch.setattr(
        memory,
        "look",
        AsyncMock(
            return_value=json.dumps(
                {
                    "period_match": False,
                    "visual_facts_en": "Modern glass terminal",
                    "rejected_reason": "2020s photo",
                }
            )
        ),
    )
    rejected = await memory._inspect_commons_visuals("m1", sources, card, "Kadıköy, İstanbul", None)
    assert rejected == ""


async def test_drafts_auto_research_runs_once_and_respects_consent(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    mem = Memory(
        id="m-auto",
        person_id="p-auto",
        created_at="2026-11-29T00:00:00Z",
        card=MemoryCard(
            title="Kadıköy",
            era_year=1968,
            place="Kadıköy, İstanbul",
            moments=[Moment(caption="İskele", visual_en="waiting at pier", motion_en="waves")],
        ),
    )

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    research_calls = 0

    async def fake_research(_mid: str, _person: Person | None) -> Research:
        nonlocal research_calls
        research_calls += 1
        res = Research(era_notes_en="1960s Kadıköy steam ferry pier.")
        mem.research = res
        return res

    async def fake_call(_mid, _model, _args, _purpose, _cost, _person=None, _files=None):
        return {"images": [{"url": "https://fal.invalid/draft.jpg"}]}

    async def fake_keep(_url, mid, name, _style, _blur="medium"):
        return f"/media/{mid}/{name}.jpg", f"/media/{mid}/{name}_ham.jpg"

    monkeypatch.setattr(visuals.store, "get_memory", lambda _mid: mem)
    monkeypatch.setattr(visuals.store, "mutate", fake_mutate)
    monkeypatch.setattr(visuals.memory, "research", fake_research)
    monkeypatch.setattr(visuals.client, "call", fake_call)
    monkeypatch.setattr(visuals, "_keep", fake_keep)
    monkeypatch.setattr(visuals, "objectstore", visuals.objectstore)

    # Consent disabled -> skips auto_research
    no_consent = Person(id="p-auto", display_name="Ali", consent=Consent(research=False))
    await visuals.drafts("m-auto", 0, "ruya", 1, no_consent, with_ambient=False, auto_research=True)
    assert research_calls == 0

    # Consent enabled -> runs auto_research once
    yes_consent = Person(id="p-auto", display_name="Ali", consent=Consent(research=True))
    await visuals.drafts(
        "m-auto", 0, "ruya", 1, yes_consent, with_ambient=False, auto_research=True
    )
    assert research_calls == 1
    assert mem.research is not None


async def test_build_card_injects_sparse_directive_only_under_25_words(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen_prompts: list[str] = []
    mem = Memory(
        id="m-sparse",
        person_id="p1",
        created_at="2026-11-29T00:00:00Z",
        inputs=[
            MemoryInput(
                id="i1",
                kind="text",
                redacted_text="1968'de babamla Kadıköy iskelesinde vapur bekliyorduk",
            )
        ],
    )

    @asynccontextmanager
    async def fake_mutate(_mid: str):
        yield mem

    async def fake_ask(_mid, prompt, _system, _purpose, _person, _temp=0.4) -> str:
        seen_prompts.append(prompt)
        return json.dumps(
            {
                "title": "Kadıköy İskelesi",
                "era_year": 1968,
                "place": "Kadıköy, İstanbul",
                "scene": "1968 yılında Kadıköy iskelesinde vapur bekleniyor.",
                "moments": [
                    {"caption": "İskele", "visual_en": "waiting at pier", "motion_en": "waves"}
                ],
                "search_queries": ["Kadıköy iskelesi 1960s"],
            }
        )

    monkeypatch.setattr(memory.store, "get_memory", lambda _mid: mem)
    monkeypatch.setattr(memory.store, "mutate", fake_mutate)
    monkeypatch.setattr(memory, "ask", fake_ask)

    await memory.build_card("m-sparse", None)
    assert "KISA GİRDİ ZENGİNLEŞTİRMESİ" in seen_prompts[-1]

    mem.inputs[0].redacted_text = " ".join(["kelime"] * 30)
    await memory.build_card("m-sparse", None)
    assert "KISA GİRDİ ZENGİNLEŞTİRMESİ" not in seen_prompts[-1]
