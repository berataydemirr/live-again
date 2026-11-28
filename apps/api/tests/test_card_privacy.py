import json
from pathlib import Path

import pytest

from app.core import store
from app.core.config import get_settings
from app.integrations.fal import client
from app.pipeline import memory
from app.privacy.text import assert_clean, redact
from app.schemas.models import Memory, MemoryCard, MemoryInput, Person, Relative


def test_freeform_role_cannot_put_private_data_in_a_token() -> None:
    person = Person(
        id="p", display_name="Ece", relatives=[Relative(name="Murat", role="Murat 0532 000 00 01")]
    )
    result = redact("Murat geldi.", person)
    assert result.text == "[YAKIN-1] geldi."
    assert result.tokens == {"[YAKIN-1]": "Murat"}
    assert_clean(result.text, person)


@pytest.mark.parametrize(
    "safe",
    [
        "Kadıköy Usta",
        "Karaköy Usta tabelası",
        "İstanbul vapuru",
        "Eski radyo hâlâ çalışıyor.",
        "[KİŞİ] ve [İSİM-1] iskelede.",
    ],
)
def test_guard_preserves_public_places_and_tokens(safe: str) -> None:
    assert_clean(safe, None)
    assert redact(safe).text == safe


@pytest.mark.parametrize(
    "secret",
    [
        "[MEHMET]",
        "[İSİM-10000000146]",
        "Mehmed",
        "Memet",
        # Tam tarih son kontrolde sayılmaz: girdide zaten yıla indirilir (assert_clean belgesi).
        "100 000 001 46",
        "0 (312) 000 00 01",
    ],
)
def test_guard_blocks_unredacted_content(secret: str) -> None:
    person = Person(id="fixture", display_name="Mehmet")
    with pytest.raises(ValueError, match="gönderim durduruldu"):
        assert_clean(secret, person)
    assert_clean(redact(secret, person).text, person)


def test_ner_checks_names_past_the_first_window() -> None:
    if get_settings().local_privacy_models is None:
        pytest.skip("Yerel NER kurulumu gerekli")
    text = ("İp kopunca simitleri sepete koyduk. " * 115) + "Selim geldi."
    with pytest.raises(ValueError, match="gönderim durduruldu"):
        assert_clean(text, None)
    assert "Selim" not in redact(text).text
    assert "Selim" not in redact("Birisi 'Selim geldi' dedi.").text


@pytest.mark.parametrize("invented", [False, True], ids=["safe-card", "invented-name"])
async def test_generated_card_checked_before_storage(
    invented: bool, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if invented and get_settings().local_privacy_models is None:
        pytest.skip("Kasada olmayan isim için yerel NER kurulumu gerekli")
    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    person = Person(id="p", display_name="Meral")
    previous = MemoryCard(title="Eski anı")
    item = MemoryInput(id="i", kind="text", redacted_text="[KİŞİ] martıları izledi.")
    m = store.save_memory(
        Memory(id="m", person_id=person.id, created_at=store.now(), card=previous, inputs=[item])
    )
    card = {
        "title": "Vapur",
        "narration": "Martıların sesini duydun.",
        "moments": [{"caption": "İskele", "visual_en": "soft light"}],
        "follow_up_questions": ["Selim yanında mıydı?" if invented else "Hangi sesleri duydun?"],
    }

    async def answer(endpoint, arguments):
        assert "Meral" not in arguments["prompt"]
        return {"output": json.dumps(card, ensure_ascii=False)}

    monkeypatch.setattr(client.fal_client, "subscribe_async", answer)
    if invented:
        with pytest.raises(ValueError, match=r"kart\.follow_up_questions\[0\]") as error:
            await memory.build_card(m.id, person)
        assert "Selim" not in str(error.value)
    else:
        assert (await memory.build_card(m.id, person)).title == "Vapur"
    current = store.get_memory(m.id)
    assert current and current.card
    assert current.card.title == ("Eski anı" if invented else "Vapur")
    assert len(current.egress) == 1


def test_configured_missing_ner_blocks_sending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(get_settings(), "privacy_model_dir", tmp_path)
    with pytest.raises(RuntimeError, match="Yerel NER dosyaları eksik"):
        assert_clean("Bir anıyı anlattım.", None)


async def test_public_research_extract_is_masked_before_llm(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.schemas.models import Source

    monkeypatch.setattr(get_settings(), "data_dir", tmp_path)
    person = Person(id="p", display_name="Nermin")
    card = MemoryCard(title="Vapur", scene="Martılar vardı.", search_queries=["vapur tarihi"])
    m = store.save_memory(Memory(id="m", person_id="p", created_at=store.now(), card=card))

    async def wiki(queries):
        return [
            Source(
                title="Vapur",
                url="https://example.invalid",
                extract="Nermin, Gül Sokağı üzerinde beklerdi.",
            )
        ]

    async def answer(endpoint, arguments):
        assert "Nermin" not in arguments["prompt"] and "Gül Sokağı" not in arguments["prompt"]
        assert "[ADRES]" in arguments["prompt"]
        return {"output": '{"era_notes_tr": "Vapur vardı."}'}

    monkeypatch.setattr(memory.wikipedia, "research", wiki)
    monkeypatch.setattr(client.fal_client, "subscribe_async", answer)
    assert (await memory.research(m.id, person)).era_notes_tr == "Vapur vardı."
    # Sokak adı son kontrolde engellenmez (kamuya açık kaynak adları üretimi durdurmasın);
    # koruma, yukarıda doğrulandığı gibi kaynak metnin gönderilmeden maskelenmesidir.
    assert_clean("Gül Sokağı", person)
